"""诊断：带 Exif 前缀写回 JPEG。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PIL import Image
from nef2jpg import exif as exif_mod

SRC = Path(r"C:\Users\yo\Desktop\新建文件夹 (2)\100NCD90")
nef = SRC / "DSC_0022.NEF"
tmp = Path(__file__).resolve().parents[1] / "_probe_out.jpg"

blob = exif_mod.extract_exif(nef)
img = Image.open(SRC / "DSC_0022.JPG").convert("RGB")
img.save(str(tmp), format="JPEG", quality=100, subsampling=0, exif=b"Exif\x00\x00" + blob)
data = tmp.read_bytes()
print("marker found:", b"Exif\x00\x00" in data)
out = Image.open(tmp)
print("info keys:", list(out.info.keys()))
ex = out.getexif()
print("tags:", len(ex))
from PIL.ExifTags import TAGS, GPSTAGS
for tag in (254, 256, 257, 271, 272, 274, 305, 306, 34665, 34853):
    if tag in ex:
        print("  ", tag, TAGS.get(tag, "?"), "=", ex.get(tag))
ifd = ex.get_ifd(34665)
print("exif_ifd entries:", len(ifd))
for tag in (36867, 36868, 33434, 33437, 34850, 34855, 37377, 37378, 37386, 42035, 42036, 40965):
    if tag in ifd:
        print("   ", tag, TAGS.get(tag, "?"), "=", ifd[tag])
gps = ex.get_ifd(34853)
print("gps entries:", len(gps), {GPSTAGS.get(k, k): v for k, v in gps.items()})
print("file KB:", tmp.stat().st_size // 1024)
