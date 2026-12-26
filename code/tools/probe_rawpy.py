"""开发期探针脚本：验证 rawpy 解码参数与相机原片差异。

用法: python tools/probe_rawpy.py
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
from PIL import Image
import rawpy

SRC = Path(r"C:\Users\yo\Desktop\新建文件夹 (2)\100NCD90")
nef = SRC / "DSC_0022.NEF"
jpg = SRC / "DSC_0022.JPG"

print("rawpy", rawpy.__version__, "libraw", rawpy.libraw_version)

with rawpy.imread(str(nef)) as raw:
    print("camera_whitebalance:", raw.camera_whitebalance)
    print("daylight_whitebalance:", raw.daylight_whitebalance)
    print("sizes:", raw.sizes)

variants = {
    "sRGB_camwb_16": dict(use_camera_wb=True, output_color=rawpy.ColorSpace.sRGB, output_bps=16),
    "sRGB_camwb_8": dict(use_camera_wb=True, output_color=rawpy.ColorSpace.sRGB, output_bps=8),
    "raw_camwb_8": dict(use_camera_wb=True, output_color=rawpy.ColorSpace.raw, output_bps=8),
    "raw_autowb_8": dict(use_auto_wb=True, output_color=rawpy.ColorSpace.raw, output_bps=8),
}

ref_img = Image.open(jpg).convert("RGB")
ref = np.asarray(ref_img, dtype=np.float32)
print("camera JPG:", ref_img.size, "mean", ref.reshape(-1, 3).mean(axis=0).round(2))

arrays = {}
for name, kw in variants.items():
    t = time.time()
    with rawpy.imread(str(nef)) as raw:
        arr = raw.postprocess(**kw)      # rawpy >= 0.20 直接返回 ndarray
    dt = time.time() - t
    arrays[name] = arr
    print(f"{name}: dtype={arr.dtype} shape={arr.shape} "
          f"mean={arr.reshape(-1, 3).mean(axis=0).round(2)} t={dt:.2f}s")

a16 = arrays["sRGB_camwb_16"].astype("float32") / 257.0
a8 = arrays["sRGB_camwb_8"].astype("float32")
print("16bit/257 vs 8bit  MAE=%.3f max=%.1f" % (np.abs(a16 - a8).mean(), np.abs(a16 - a8).max()))
