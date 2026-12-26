"""Aperture —— 相机原始格式批量转 JPG 的转换核心引擎。

设计要点:
    * 解码使用 LibRaw (rawpy)，支持尼康 NEF / NRW、索尼 ARW、佳能 CR2/CR3、
      富士 RAF、奥林巴斯 ORF、松下 RW2、宾得 PEF、DNG 等全部 RAW 容器；
    * 另外提供 "内嵌原片直取" 模式：RAW 内部本身保存了机身生成的 JPEG，
      可零损失、秒级提取（与相机直出 JPEG 完全一致）；
    * 编码使用 Pillow，默认 quality=100 + 4:4:4（不做色度抽样），
      最大限度保留画质；
    * EXIF（相机/镜头/光圈/快门/ISO/GPS 等）完整保留；
    * 纯 Python 调用，GUI 与 CLI 共用同一套核心逻辑。
"""

from __future__ import annotations

import io
import os
import re
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Tuple

from . import exif as exif_mod

# 支持的原始格式扩展名
RAW_EXTENSIONS: Tuple[str, ...] = (
    ".nef", ".nrw", ".dng", ".arw", ".cr2", ".cr3", ".raf", ".orf", ".rw2",
    ".pef", ".srw", ".x3f", ".3fr", ".fff", ".iiq", ".mrw", ".raw",
)

MODE_DECODE = "decode"      # LibRaw 完整解码（可重新处理）
MODE_EMBEDDED = "embedded"  # 直接提取 NEF 内嵌的机身 JPEG

# 进度回调: (当前文件名, 已完成数, 总数, 状态文本)
ProgressCallback = Callable[[str, int, int, str], None]
# 日志回调: (级别, 文本)   级别: info / warn / error
LogCallback = Callable[[str, str], None]


@dataclass
class ConvertOptions:
    """转换参数。"""

    mode: str = MODE_DECODE
    quality: int = 100           # JPEG 质量 1-100
    subsampling: int = 0         # 0 = 4:4:4（无色度抽样，画质最高）
    white_balance: str = "camera"   # camera | auto | daylight
    output_color: str = "sRGB"       # sRGB | AdobeRGB
    preserve_exif: bool = True
    match_camera_size: bool = True   # 裁剪到与机身原片相同的取景尺寸
    auto_bright: bool = True          # 自动提亮（暗部补偿）
    overwrite: bool = True
    recursive: bool = False
    keep_structure: bool = False     # 保留子目录结构
    output_extension: str = ".jpg"
    optimize: bool = False           # JPEG optimize（会二次压缩，默认关闭）

    def describe(self) -> str:
        mode = "完整解码" if self.mode == MODE_DECODE else "内嵌原片直取"
        wb = {"camera": "相机白平衡", "auto": "自动白平衡",
              "daylight": "日光白平衡"}.get(self.white_balance, self.white_balance)
        sub = "4:4:4" if self.subsampling == 0 else f"4:2:{self.subsampling}"
        return (f"模式={mode} 质量={self.quality} 采样={sub} {wb} "
                f"提亮={'开' if self.auto_bright else '关'} "
                f"EXIF={'保留' if self.preserve_exif else '不保留'} "
                f"同尺寸={'是' if self.match_camera_size else '否'}")


@dataclass
class FileResult:
    """单个文件的转换结果。"""

    source: Path
    target: Optional[Path] = None
    ok: bool = False
    message: str = ""
    width: int = 0
    height: int = 0
    elapsed: float = 0.0
    bytes_out: int = 0
    skipped: bool = False

    @property
    def status(self) -> str:
        if self.skipped:
            return "跳过"
        return "完成" if self.ok else "失败"


class ConversionError(Exception):
    """转换过程中的可预期错误。"""


# ---------------------------------------------------------------------------
# 文件扫描
# ---------------------------------------------------------------------------
def is_raw_file(path: Path) -> bool:
    return path.suffix.lower() in RAW_EXTENSIONS


def natural_sort(paths: Iterable[Path]) -> List[Path]:
    """自然排序：DSC_2.NEF 排在 DSC_10.NEF 之前。"""

    def key(p: Path):
        return [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", p.name.lower())]

    return sorted(paths, key=key)


def scan_raw_files(folder: Path, recursive: bool = False) -> List[Path]:
    """扫描目录下的原始格式文件（自然排序）。"""
    folder = Path(folder)
    if not folder.exists():
        raise ConversionError(f"输入目录不存在: {folder}")
    if not folder.is_dir():
        raise ConversionError(f"输入路径不是文件夹: {folder}")
    files: List[Path] = []
    if recursive:
        for p in folder.rglob("*"):
            if p.is_file() and is_raw_file(p):
                files.append(p)
    else:
        for p in folder.iterdir():
            if p.is_file() and is_raw_file(p):
                files.append(p)
    return natural_sort(files)


def target_path_for(source: Path, output_dir: Path, options: ConvertOptions,
                    source_root: Optional[Path] = None) -> Path:
    """计算输出文件路径。"""
    name = source.stem + options.output_extension.lower()
    if options.keep_structure and source_root is not None:
        try:
            rel = source.parent.relative_to(source_root)
            return Path(output_dir) / rel / name
        except ValueError:
            pass
    return Path(output_dir) / name


# ---------------------------------------------------------------------------
# RAW 解码
# ---------------------------------------------------------------------------
def _require_rawpy():
    try:
        import rawpy  # type: ignore
    except ImportError as exc:  # pragma: no cover
        raise ConversionError(
            "缺少 rawpy 组件，无法解码 NEF。请使用打包好的 exe，"
            "或在命令行执行: pip install rawpy"
        ) from exc
    return rawpy


def _postprocess_array(raw, options: ConvertOptions):
    """调用 rawpy.postprocess，兼容不同版本返回值形态。"""
    rawpy = _require_rawpy()
    use_camera_wb = options.white_balance == "camera"
    use_auto_wb = options.white_balance == "auto"

    kwargs: Dict[str, object] = {
        "use_camera_wb": use_camera_wb,
        "use_auto_wb": use_auto_wb,
        "no_auto_bright": not options.auto_bright,
        "output_bps": 16,
        # 0 = 不旋转像素，方向信息保留在 EXIF 的 Orientation 标签中
        "user_flip": 0,
    }
    if options.white_balance == "daylight":
        wb = getattr(raw, "daylight_whitebalance", None)
        if wb:
            kwargs["user_wb"] = list(wb)
        kwargs["use_camera_wb"] = False
        kwargs["use_auto_wb"] = False
        kwargs["output_color"] = rawpy.ColorSpace.sRGB
    elif use_camera_wb:
        if options.output_color == "AdobeRGB":
            kwargs["output_color"] = rawpy.ColorSpace.Adobe
        else:
            kwargs["output_color"] = rawpy.ColorSpace.sRGB
    else:
        kwargs["output_color"] = rawpy.ColorSpace.raw

    result = raw.postprocess(**kwargs)
    return getattr(result, "output_color", result)


def _embedded_preview_size(raw) -> Optional[Tuple[int, int]]:
    """读取 NEF 内嵌机身 JPEG 的尺寸（用于匹配取景范围）。"""
    try:
        thumb = raw.extract_thumb()
        data = getattr(thumb, "data", b"")
        if not data:
            return None
        from PIL import Image

        with Image.open(io.BytesIO(data)) as im:
            return im.size
    except Exception:
        return None


def _to_pil_image(arr):
    """把 rawpy 输出的 numpy 数组转成 PIL RGB 图像。"""
    try:
        import numpy as np
        from PIL import Image

        if arr.dtype != np.uint8:
            arr = (arr.astype("float32") / 257.0).clip(0, 255).astype("uint8")
        return Image.fromarray(arr, "RGB")
    except Exception as exc:
        raise ConversionError(f"图像转换失败: {exc}") from exc


def _center_crop(image, size: Tuple[int, int]):
    """居中裁剪到指定尺寸。"""
    w, h = image.size
    tw, th = size
    if tw >= w or th >= h or tw <= 0 or th <= 0:
        return image
    left = (w - tw) // 2
    top = (h - th) // 2
    return image.crop((left, top, left + tw, top + th))


def decode_raw(source: Path, options: ConvertOptions):
    """把原始文件解码成 PIL RGB 图像。"""
    rawpy = _require_rawpy()
    try:
        with rawpy.imread(str(source)) as raw:
            preview_size = _embedded_preview_size(raw) if options.match_camera_size else None
            arr = _postprocess_array(raw, options)
    except ConversionError:
        raise
    except Exception as exc:
        raise ConversionError(f"解码失败: {exc}") from exc

    image = _to_pil_image(arr)
    if preview_size and preview_size != image.size:
        image = _center_crop(image, preview_size)
    return image


def extract_embedded_jpeg(source: Path):
    """提取 NEF 内嵌的机身 JPEG，返回 (图像, EXIF 字节)。"""
    rawpy = _require_rawpy()
    try:
        with rawpy.imread(str(source)) as raw:
            thumb = raw.extract_thumb()
            data = getattr(thumb, "data", b"")
            if not data:
                raise ConversionError("该文件没有内嵌 JPEG")
    except ConversionError:
        raise
    except Exception as exc:
        raise ConversionError(f"内嵌 JPEG 提取失败: {exc}") from exc

    try:
        from PIL import Image

        with Image.open(io.BytesIO(data)) as im:
            image = im.convert("RGB")
            embedded_exif = im.info.get("exif")
        return image, embedded_exif
    except ConversionError:
        raise
    except Exception as exc:
        raise ConversionError(f"内嵌 JPEG 解析失败: {exc}") from exc


# ---------------------------------------------------------------------------
# 编码保存
# ---------------------------------------------------------------------------
def save_jpeg(image, target: Path, options: ConvertOptions,
              source: Optional[Path] = None,
              embedded_exif: Optional[bytes] = None) -> int:
    """保存为 JPEG，返回文件字节数。"""
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)

    save_kwargs = {
        "format": "JPEG",
        "quality": int(options.quality),
        "subsampling": int(options.subsampling),
        "optimize": bool(options.optimize),
        "progressive": False,
    }

    exif_bytes: Optional[bytes] = None
    if options.preserve_exif:
        if embedded_exif:
            exif_bytes = embedded_exif
        elif source is not None:
            exif_bytes = exif_mod.extract_exif(Path(source))
        if exif_bytes:
            if not exif_bytes.startswith(b"Exif\x00\x00"):
                exif_bytes = b"Exif\x00\x00" + exif_bytes
            if len(exif_bytes) > 65533:
                exif_bytes = None
    if exif_bytes:
        save_kwargs["exif"] = exif_bytes

    try:
        image.save(str(target), **save_kwargs)
    except Exception as exc:
        raise ConversionError(f"保存 JPEG 失败: {exc}") from exc
    return target.stat().st_size


def convert_one(source: Path, target: Path, options: ConvertOptions) -> FileResult:
    """转换单个文件。"""
    source = Path(source)
    target = Path(target)
    result = FileResult(source=source, target=target)
    started = time.time()
    try:
        if target.exists() and not options.overwrite:
            result.ok = True
            result.skipped = True
            result.message = "已跳过（同名文件存在）"
            result.elapsed = time.time() - started
            return result
        if target.exists() and options.overwrite:
            try:
                target.unlink()
            except OSError:
                pass

        embedded_exif = None
        if options.mode == MODE_EMBEDDED:
            image, embedded_exif = extract_embedded_jpeg(source)
        else:
            image = decode_raw(source, options)

        result.width, result.height = image.size
        result.bytes_out = save_jpeg(image, target, options, source, embedded_exif)
        result.elapsed = time.time() - started
        result.ok = True
        result.message = f"{result.width}x{result.height}  {result.bytes_out/1024/1024:.2f} MB  {result.elapsed:.2f}s"
        return result
    except ConversionError as exc:
        result.ok = False
        result.message = str(exc)
        result.elapsed = time.time() - started
        return result
    except Exception as exc:  # pragma: no cover
        result.ok = False
        result.message = f"未预期的错误: {exc}"
        result.elapsed = time.time() - started
        return result


# ---------------------------------------------------------------------------
# 批处理
# ---------------------------------------------------------------------------
@dataclass
class BatchSummary:
    total: int = 0
    succeeded: int = 0
    failed: int = 0
    skipped: int = 0
    elapsed: float = 0.0
    results: List[FileResult] = field(default_factory=list)

    @property
    def total_mb(self) -> float:
        return sum(r.bytes_out for r in self.results) / 1024 / 1024


def convert_batch(files: Sequence[Path], output_dir: Path, options: ConvertOptions,
                  source_root: Optional[Path] = None,
                  on_progress: Optional[ProgressCallback] = None,
                  on_log: Optional[LogCallback] = None,
                  should_stop: Optional[Callable[[], bool]] = None) -> BatchSummary:
    """批量转换。"""
    summary = BatchSummary(total=len(files))
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    started = time.time()

    for idx, src in enumerate(files, start=1):
        if should_stop is not None and should_stop():
            if on_log:
                on_log("warn", "用户中止了转换。")
            break
        name = Path(src).name
        if on_progress:
            on_progress(name, idx - 1, summary.total, "处理中...")
        target = target_path_for(Path(src), output_dir, options, source_root)
        result = convert_one(Path(src), target, options)
        summary.results.append(result)
        if result.skipped:
            summary.skipped += 1
        elif result.ok:
            summary.succeeded += 1
        else:
            summary.failed += 1
        if on_log:
            level = "info" if result.ok else "error"
            on_log(level, f"[{idx}/{summary.total}] {name} -> {result.message}")
        if on_progress:
            on_progress(name, idx, summary.total, result.status)

    summary.elapsed = time.time() - started
    return summary


def open_in_explorer(path: Path) -> bool:
    """在资源管理器中打开目录。"""
    path = Path(path)
    if not path.exists():
        return False
    try:
        if sys.platform.startswith("win"):
            os.startfile(str(path))  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            import subprocess
            subprocess.Popen(["open", str(path)])
        else:
            import subprocess
            subprocess.Popen(["xdg-open", str(path)])
        return True
    except Exception:
        return False
