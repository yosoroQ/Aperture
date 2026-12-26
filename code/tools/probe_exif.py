"""开发期探针 v4：EXIF 链路 + 内嵌预览尺寸 + 黑边检测。"""
import io, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
from PIL import Image
import rawpy

from nef2jpg import exif as exif_mod

SRC = Path(r"C:\Users\yo\Desktop\新建文件夹 (2)\100NCD90")
nef = SRC / "DSC_0022.NEF"
jpg = SRC / "DSC_0022.JPG"
tmp = Path(__file__).resolve().parents[1] / "_probe_out.jpg"

# 1) Thumbnail 属性
with rawpy.imread(str(nef)) as raw:
    th = raw.extract_thumb()
    print("Thumbnail attrs:", [a for a in dir(th) if not a.startswith("_")])
    try:
        im = Image.open(io.BytesIO(th.data))
        print("embedded preview:", im.size, im.format)
    except Exception as e:
        print("preview open error:", e)

# 2) 黑边检测
with rawpy.imread(str(nef)) as raw:
    arr = raw.postprocess(use_camera_wb=True, output_color=rawpy.ColorSpace.sRGB, output_bps=8)
img = Image.fromarray(arr, "RGB")
a = np.asarray(img, dtype=np.float32)
row_mean = a.mean(axis=(1, 2))
col_mean = a.mean(axis=(0, 2))
print("shape", a.shape)
print("first 12 row means:", row_mean[:12].round(1))
print("last 12 row means:", row_mean[-12:].round(1))
print("first 12 col means:", col_mean[:12].round(1))
print("last 12 col means:", col_mean[-12:].round(1))
print("camera jpg size:", Image.open(jpg).size)

# 3) EXIF 提取
t = time.time()
blob = exif_mod.extract_exif(nef)
print("exif blob:", None if blob is None else len(blob), "head:", (blob or b"")[:16], f"{time.time()-t:.2f}s")
if blob:
    print("summary:", exif_mod.summarize_exif(nef))

# 4) 写入 JPEG 并回读验证
img.save(str(tmp), format="JPEG", quality=100, subsampling=0, exif=blob)
out = Image.open(tmp)
ex = out.getexif()
print("saved size:", out.size, "exif tags:", len(ex))
from PIL.ExifTags import TAGS
for tag in (271, 272, 306, 274, 36867, 33434, 33437, 34855, 37386, 42036):
    if tag in ex:
        print("  tag", tag, TAGS.get(tag, "?"), "=", ex.get(tag))
# 嵌套 IFD
try:
    exif_ifd = ex.get_ifd(34665)
    print("  exif_ifd count:", len(exif_ifd))
    for tag in (36867, 33434, 33437, 34855, 37386):
        if tag in exif_ifd:
            print("    ", tag, TAGS.get(tag, "?"), "=", exif_ifd[tag])
    gps = ex.get_ifd(34853)
    print("  gps count:", len(gps))
except Exception as e:
    print("  ifd error:", e)
print("outfile KB:", tmp.stat().st_size // 1024)
