"""EXIF 提取与写出工具（纯 Python，无第三方依赖）。

NEF 是基于 TIFF 的容器，EXIF 分布在 IFD0 / ExifIFD / InteropIFD / GPSIFD 中。
本模块提供两条提取路径:

1. ``rawpy.embedded_exif()``  -- 优先使用 LibRaw 解析出的原始 EXIF 块（最完整）。
2. 自带的 TIFF 解析器       -- 作为兜底，重建一个偏移量正确的 TIFF/Exif 字节流，
   保证导出的 JPEG 依然带有相机、镜头、光圈、快门、ISO、拍摄时间等信息。
"""

from __future__ import annotations

import struct
from pathlib import Path
from typing import Dict, List, Optional, Tuple

# TIFF 字段类型对应的字节数
TYPE_SIZES: Dict[int, int] = {
    1: 1,    # BYTE
    2: 1,    # ASCII
    3: 2,    # SHORT
    4: 4,    # LONG
    5: 8,    # RATIONAL
    6: 1,    # SBYTE
    7: 1,    # UNDEFINED
    8: 2,    # SSHORT
    9: 4,    # SLONG
    10: 8,   # SRATIONAL
    11: 4,   # FLOAT
    12: 8,   # DOUBLE
    13: 4,   # IFD
}

TAG_EXIF_IFD = 34665
TAG_GPS_IFD = 34853
TAG_INTEROP_IFD = 40965
TAG_SUB_IFDS = 330

# JPEG 的 APP1 段最多 65533 字节，这里需要剔除体积大且无用的字段
MAX_EXIF_BYTES = 65533 - 6
# 需要直接丢弃的标签（XMP、内嵌预览图、色彩描述等大块数据）
SKIP_TAGS = {
    700,    # XMP
    513,    # JPEGInterchangeFormat（内嵌预览图偏移）
    514,    # JPEGInterchangeFormatLength
    301,    # TransferFunction
    302,    # SubIFDs（偏移已重映射，必须丢弃）
    529,    # YCbCrCoefficients
    530,    # YCbCrSubSampling
    532,    # ReferenceBlackWhite
    33432,  # Copyright（可能含大量无用数据）
}
# 单个字段允许的最大字节数
MAX_ENTRY_BYTES = 2048

# 常用标签名（用于日志展示）
TAG_NAMES: Dict[int, str] = {
    256: "ImageWidth", 257: "ImageLength", 258: "BitsPerSample",
    262: "PhotometricInterpretation", 271: "Make", 272: "Model",
    274: "Orientation", 282: "XResolution", 283: "YResolution",
    296: "ResolutionUnit", 305: "Software", 306: "DateTime",
    315: "Artist", 33432: "Copyright",
    34665: "ExifIFDPointer", 34853: "GPSInfoIFDPointer",
    36864: "ExifVersion", 36867: "DateTimeOriginal", 36868: "DateTimeDigitized",
    36880: "OffsetTime", 36881: "OffsetTimeOriginal",
    37121: "ComponentsConfiguration", 37122: "CompressedBitsPerPixel",
    37377: "ShutterSpeedValue", 37378: "ApertureValue", 37379: "BrightnessValue",
    37380: "ExposureBiasValue", 37381: "MaxApertureValue", 37382: "SubjectDistance",
    37383: "MeteringMode", 37384: "LightSource", 37385: "Flash",
    37386: "FocalLength", 37396: "SubjectArea", 37500: "MakerNote",
    37510: "UserComment", 37520: "SubSecTime", 37521: "SubSecTimeOriginal",
    37522: "SubSecTimeDigitized", 40960: "FlashpixVersion", 40961: "ColorSpace",
    40962: "PixelXDimension", 40963: "PixelYDimension", 41483: "FlashEnergy",
    41486: "FocalPlaneXResolution", 41487: "FocalPlaneYResolution",
    41488: "FocalPlaneResolutionUnit", 41728: "FileSource", 41729: "SceneType",
    41985: "CustomRendered", 41986: "ExposureMode", 41987: "WhiteBalance",
    41988: "DigitalZoomRatio", 41989: "FocalLengthIn35mmFilm",
    41990: "SceneCaptureType", 41991: "GainControl", 41992: "Contrast",
    41993: "Saturation", 41994: "Sharpness", 41995: "DeviceSettingDescription",
    41996: "SubjectDistanceRange", 42016: "ImageUniqueID",
    42032: "CameraOwnerName", 42033: "BodySerialNumber", 42034: "LensSpecification",
    42035: "LensMake", 42036: "LensModel", 42037: "LensSerialNumber",
}


class TiffError(Exception):
    """TIFF 解析失败。"""


class _TiffReader:
    """最小可用的 TIFF/EXIF 读取器。"""

    def __init__(self, data: bytes):
        self.data = data
        if len(data) < 8:
            raise TiffError("文件太小，不是有效的 TIFF/NEF")
        if data[:2] == b"II":
            self.endian = "<"
        elif data[:2] == b"MM":
            self.endian = ">"
        else:
            raise TiffError("不是 TIFF 容器（NEF 头标识异常）")
        magic = self.u16(2)
        if magic != 42:
            raise TiffError("TIFF magic 异常: %d" % magic)
        self.ifd0_offset = self.u32(4)

    # -- 基础读取 ---------------------------------------------------------
    def u16(self, off: int) -> int:
        return struct.unpack_from(self.endian + "H", self.data, off)[0]

    def u32(self, off: int) -> int:
        return struct.unpack_from(self.endian + "I", self.data, off)[0]

    def read_ifd(self, offset: int) -> Tuple[List[dict], int]:
        """读取一个 IFD，返回 (条目列表, 下一个 IFD 的偏移)。"""
        if offset <= 0 or offset + 2 > len(self.data):
            raise TiffError("IFD 偏移越界: %d" % offset)
        count = self.u16(offset)
        entries: List[dict] = []
        pos = offset + 2
        for _ in range(count):
            if pos + 12 > len(self.data):
                break
            tag = self.u16(pos)
            typ = self.u16(pos + 2)
            cnt = self.u32(pos + 4)
            unit = TYPE_SIZES.get(typ, 1)
            size = unit * cnt
            if size <= 4:
                payload = self.data[pos + 8: pos + 8 + size]
            else:
                voff = self.u32(pos + 8)
                if voff + size > len(self.data):
                    payload = b""
                else:
                    payload = self.data[voff: voff + size]
            entries.append({"tag": tag, "type": typ, "count": cnt, "payload": payload})
            pos += 12
        next_off = self.u32(pos) if pos + 4 <= len(self.data) else 0
        return entries, next_off


def _find_tag(entries: List[dict], tag: int) -> Optional[dict]:
    for e in entries:
        if e["tag"] == tag:
            return e
    return None


def _filter_entries(entries: List[dict]) -> List[dict]:
    """丢弃体积过大或无用的字段，保证 EXIF 能塞进 JPEG 的 APP1 段。"""
    kept: List[dict] = []
    for e in entries:
        if e["tag"] in SKIP_TAGS:
            continue
        if len(e["payload"]) > MAX_ENTRY_BYTES:
            continue
        kept.append(e)
    return kept


def _tag_long(reader: _TiffReader, entry: dict) -> int:
    payload = entry["payload"]
    if len(payload) < 4:
        return 0
    return struct.unpack_from(reader.endian + "I", payload, 0)[0]


def _emit_ifd(entries: List[dict], endian: str, extra_base: int,
              patched: Optional[Dict[int, int]] = None) -> Tuple[bytes, bytes]:
    """序列化一个 IFD。

    返回 (IFD 主体字节, 需要追加到外部数据区的字节)。
    patched 中的标签会用新的 LONG 值覆盖（用于修正子 IFD 指针）。
    """
    patched = patched or {}
    head = bytearray()
    head += struct.pack(endian + "H", len(entries))
    extra = bytearray()
    extra_pos = extra_base
    for e in entries:
        tag = e["tag"]
        payload = e["payload"]
        typ = e["type"]
        cnt = e["count"]
        if tag in patched:
            typ = 4
            cnt = 1
            payload = struct.pack(endian + "I", patched[tag])
        size = len(payload)
        if size == 0:
            payload = b"\x00" * min(TYPE_SIZES.get(typ, 1) * max(cnt, 1), 4)
            size = len(payload)
        head += struct.pack(endian + "H", tag)
        head += struct.pack(endian + "H", typ)
        head += struct.pack(endian + "I", cnt)
        if size <= 4:
            head += payload + b"\x00" * (4 - size)
        else:
            head += struct.pack(endian + "I", extra_pos)
            extra += payload
            extra_pos += size
    head += struct.pack(endian + "I", 0)  # 无下一个 IFD
    return bytes(head), bytes(extra)


def _build_tiff(endian: str, ifd0: List[dict], exif_entries: List[dict],
                interop_entries: List[dict], gps_entries: List[dict]) -> bytes:
    """按新的偏移关系重建 TIFF/Exif 字节流。"""

    def block_size(entries: List[dict]) -> int:
        extra = sum(len(e["payload"]) for e in entries if len(e["payload"]) > 4)
        return 2 + 12 * len(entries) + 4 + extra

    off_ifd0 = 8
    base0 = off_ifd0 + 2 + 12 * len(ifd0) + 4
    off_exif = base0 + block_size(ifd0)
    base_exif = off_exif + 2 + 12 * len(exif_entries) + 4
    off_interop = base_exif + block_size(exif_entries)
    base_interop = off_interop + 2 + 12 * len(interop_entries) + 4
    off_gps = base_interop + block_size(interop_entries)
    base_gps = off_gps + 2 + 12 * len(gps_entries) + 4
    total = base_gps + block_size(gps_entries)

    buf = bytearray(total)
    buf[0:2] = b"II" if endian == "<" else b"MM"
    struct.pack_into(endian + "H", buf, 2, 42)
    struct.pack_into(endian + "I", buf, 4, off_ifd0)

    patched0: Dict[int, int] = {}
    if exif_entries:
        patched0[TAG_EXIF_IFD] = off_exif
    if gps_entries:
        patched0[TAG_GPS_IFD] = off_gps
    patched_exif: Dict[int, int] = {}
    if interop_entries:
        patched_exif[TAG_INTEROP_IFD] = off_interop

    def write_block(entries: List[dict], offset: int, base: int,
                    patched: Optional[Dict[int, int]] = None) -> None:
        head, extra = _emit_ifd(entries, endian, base, patched)
        buf[offset: offset + len(head)] = head
        if extra:
            buf[base: base + len(extra)] = extra

    write_block(ifd0, off_ifd0, base0, patched0)
    if exif_entries:
        write_block(exif_entries, off_exif, base_exif, patched_exif)
    if interop_entries:
        write_block(interop_entries, off_interop, base_interop)
    if gps_entries:
        write_block(gps_entries, off_gps, base_gps)
    return bytes(buf)


def rebuild_exif_from_tiff(path: Path) -> Optional[bytes]:
    """从 TIFF/NEF 文件重建 EXIF 字节流（兜底方案）。"""
    try:
        data = path.read_bytes()
        reader = _TiffReader(data)
        ifd0, _ = reader.read_ifd(reader.ifd0_offset)

        # 某些 NEF 把 Exif/GPS 指针放在 SubIFD(330) 里面
        containers: List[List[dict]] = [ifd0]
        sub = _find_tag(ifd0, TAG_SUB_IFDS)
        if sub and len(sub["payload"]) >= 4:
            count = sub["count"]
            for i in range(min(count, 16)):
                off = struct.unpack_from(reader.endian + "I", sub["payload"], i * 4)[0]
                try:
                    entries, _ = reader.read_ifd(off)
                    containers.append(entries)
                except TiffError:
                    break

        exif_entries: List[dict] = []
        interop_entries: List[dict] = []
        gps_entries: List[dict] = []
        for entries in containers:
            if not exif_entries:
                ptr = _find_tag(entries, TAG_EXIF_IFD)
                if ptr:
                    try:
                        exif_entries, _ = reader.read_ifd(_tag_long(reader, ptr))
                    except TiffError:
                        exif_entries = []
            if not gps_entries:
                ptr = _find_tag(entries, TAG_GPS_IFD)
                if ptr:
                    try:
                        gps_entries, _ = reader.read_ifd(_tag_long(reader, ptr))
                    except TiffError:
                        gps_entries = []
            for e in entries:
                if e["tag"] == TAG_INTEROP_IFD and not interop_entries:
                    try:
                        interop_entries, _ = reader.read_ifd(_tag_long(reader, e))
                    except TiffError:
                        interop_entries = []
        if not exif_entries and not gps_entries:
            return None
        blob = _build_tiff(
            reader.endian,
            _filter_entries(ifd0),
            _filter_entries(exif_entries),
            _filter_entries(interop_entries),
            _filter_entries(gps_entries),
        )
        if len(blob) > MAX_EXIF_BYTES:
            # 仍然过大：再丢弃 MakerNote 后重试
            lean = lambda es: [e for e in _filter_entries(es) if e["tag"] != 37500]
            blob = _build_tiff(reader.endian, lean(ifd0), lean(exif_entries),
                               lean(interop_entries), lean(gps_entries))
        return blob
    except (TiffError, struct.error, OSError, IndexError):
        return None


def extract_exif(path: Path) -> Optional[bytes]:
    """提取 NEF 文件中的 EXIF 字节流。优先使用 LibRaw 的解析结果。"""
    try:
        import rawpy  # type: ignore

        with rawpy.imread(str(path)) as raw:
            getter = getattr(raw, "embedded_exif", None)
            if getter is not None:
                data = getter()
                if data and len(data) <= MAX_EXIF_BYTES:
                    return bytes(data)
    except Exception:
        pass
    return rebuild_exif_from_tiff(Path(path))


def summarize_exif(path: Path) -> str:
    """读取少量关键 EXIF 字段用于日志（失败时返回空串）。"""
    blob = extract_exif(Path(path))
    if not blob:
        return ""
    try:
        if blob[:6] == b"Exif\x00\x00":
            blob = blob[6:]
        reader = _TiffReader(blob)
        ifd0, _ = reader.read_ifd(reader.ifd0_offset)
        parts: List[str] = []

        def _ascii(entry: Optional[dict]) -> str:
            if not entry:
                return ""
            raw = entry["payload"]
            if raw and raw[-1:] == b"\x00":
                raw = raw[:-1]
            return raw.decode("utf-8", "ignore").strip()

        make = _ascii(_find_tag(ifd0, 271))
        model = _ascii(_find_tag(ifd0, 272))
        if make or model:
            parts.append(" ".join(x for x in (make, model) if x))
        ptr = _find_tag(ifd0, TAG_EXIF_IFD)
        if ptr:
            exif_entries, _ = reader.read_ifd(_tag_long(reader, ptr))
            dt = _ascii(_find_tag(exif_entries, 36867))
            if dt:
                parts.append(dt)
        return " | ".join(p for p in parts if p)
    except Exception:
        return ""
