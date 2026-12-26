"""对比不同白平衡/提亮参数与相机原片的差异，选定默认参数。"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image
import rawpy

SRC = Path(r"C:\Users\yo\Desktop\新建文件夹 (2)\100NCD90")

for stem in ("DSC_0022", "DSC_0024"):
    nef = SRC / f"{stem}.NEF"
    jpg = SRC / f"{stem}.JPG"
    ref = np.asarray(Image.open(jpg).convert("RGB"), dtype=np.float32)
    print(f"\n=== {stem}  相机原片均值 {ref.reshape(-1,3).mean(axis=0).round(1)} ===")
    with rawpy.imread(str(nef)) as raw:
        day_wb = list(raw.daylight_whitebalance)
    variants = {
        "相机WB+自动提亮": dict(use_camera_wb=True, use_auto_wb=False, output_color=rawpy.ColorSpace.sRGB, output_bps=8),
        "相机WB+不提亮": dict(use_camera_wb=True, use_auto_wb=False, output_color=rawpy.ColorSpace.sRGB, output_bps=8, no_auto_bright=True),
        "自动WB+不提亮": dict(use_camera_wb=False, use_auto_wb=True, output_color=rawpy.ColorSpace.raw, output_bps=8, no_auto_bright=True),
        "自动WB+自动提亮": dict(use_camera_wb=False, use_auto_wb=True, output_color=rawpy.ColorSpace.raw, output_bps=8),
        "日光WB+不提亮": dict(user_wb=day_wb, output_color=rawpy.ColorSpace.sRGB, output_bps=8, no_auto_bright=True),
    }
    for name, kw in variants.items():
        with rawpy.imread(str(nef)) as raw:
            arr = raw.postprocess(**kw)
        im = Image.fromarray(arr, "RGB")
        w, h = im.size
        tw, th = ref.shape[1], ref.shape[0]
        im = im.crop(((w - tw) // 2, (h - th) // 2, (w - tw) // 2 + tw, (h - th) // 2 + th))
        b = np.asarray(im, dtype=np.float32)
        mse = ((a := b - ref) ** 2).mean()
        psnr = 10 * np.log10(255 ** 2 / max(mse, 1e-9))
        print(f"  {name:16s} 均值 {b.reshape(-1,3).mean(axis=0).round(1)}  MAE {np.abs(a).mean():5.2f}  PSNR {psnr:5.2f}dB")
