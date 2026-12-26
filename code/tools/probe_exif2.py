"""诊断：EXIF 块在 Pillow 中的解析情况。"""
import io, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PIL import Image
from nef2jpg import exif as exif_mod

SRC = Path(r"C:\Users\yo\Desktop\新建文件夹 (2)\100NCD90")
nef = SRC / "DSC_0022.NEF"
tmp = Path(__file__).resolve().parents[1] / "_probe_out.jpg"

blob = exif_mod.extract_exif(nef)
print("blob len:", len(blob), blob[:16])

# 1) 直接用 Pillow 解析我们的块
e = Image.Exif()
e.load(blob)
print("direct load tags:", len(e))
try:
    print("direct exif ifd:", len(e.get_ifd(34665)))
except Exception as ex:
    print("direct get_ifd error:", ex)

# 2) 检查块内部结构
import struct
endian = ">" if blob[:2] == b"MM" else "<"
print("count:", struct.unpack_from(endian + "H", blob, 8)[0])
n = struct.unpack_from(endian + "H", blob, 8)[0]
for i in range(n):
    p = 10 + i * 12
    tag, typ, cnt = struct.unpack_from(endian + "HHI", blob, p)
    val = struct.unpack_from(endian + "I", blob, p + 8)[0]
    print(f"  tag={tag} type={typ} count={cnt} val/offset={val}")

# 3) 写入 JPEG 后检查
img = Image.open(SRC / "DSC_0022.JPG").convert("RGB")
img.save(str(tmp), format="JPEG", quality=100, subsampling=0, exif=blob)
data = tmp.read_bytes()
print("file has Exif marker:", b"Exif\x00\x00" in data, "pos:", data.find(b"Exif\x00\x00"))
out = Image.open(tmp)
print("info keys:", list(out.info.keys()))
print("info exif len:", len(out.info.get("exif", b"")))
ex2 = out.getexif()
print("reopened tags:", len(ex2), dict(ex2))
