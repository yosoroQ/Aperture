"""校验输出 JPG：尺寸 / EXIF / 与相机原片的相似度。"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from PIL.ExifTags import TAGS, GPSTAGS

SRC = Path(r"C:\Users\yo\Desktop\新建文件夹 (2)\100NCD90")
OUT = Path(r"C:\Users\yo\Desktop\新建文件夹 (2)\CS")

print("=== 输出文件清单 ===")
outs = sorted(OUT.glob("*.jpg"), key=lambda p: p.name)
for p in outs:
    print(f"  {p.name:16s} {p.stat().st_size/1024/1024:8.2f} MB")

print("\n=== 逐个校验 ===")
bad = 0
for p in outs:
    with Image.open(p) as im:
        ex = im.getexif()
        ifd = ex.get_ifd(34665) if 34665 in ex else {}
        size = im.size
        make = ex.get(271, "")
        model = ex.get(272, "")
        dt = ifd.get(36867, "")
        exp = ifd.get(33434, "")
        fnum = ifd.get(33437, "")
        iso = ifd.get(34855, "")
        focal = ifd.get(37386, "")
        gps = ex.get_ifd(34853) if 34853 in ex else {}
        ok = bool(make and model and dt) and size == (4288, 2848)
        if not ok:
            bad += 1
        print(f"  {p.name:16s} {size} EXIF:{len(ex):3d}tags {make} {model} | {dt} | {exp}s f/{fnum} ISO{iso} {focal}mm "
              f"| GPS:{len(gps)} | {'OK' if ok else 'CHECK'}")
print(f"\n异常文件: {bad}")

print("\n=== 与相机原片 JPG 比对 ===")
for jpg in sorted(SRC.glob("*.JPG")):
    nef = jpg.with_suffix(".NEF")
    if not nef.exists():
        continue
    out = OUT / (jpg.stem + ".jpg")
    if not out.exists():
        print(f"  {jpg.name}: 无对应输出")
        continue
    a = np.asarray(Image.open(jpg).convert("RGB"), dtype=np.float32)
    b = np.asarray(Image.open(out).convert("RGB"), dtype=np.float32)
    if a.shape != b.shape:
        print(f"  {jpg.name}: 尺寸不同 {a.shape} vs {b.shape}")
        continue
    mse = ((a - b) ** 2).mean()
    psnr = 10 * np.log10(255 ** 2 / max(mse, 1e-9))
    mae = np.abs(a - b).mean()
    print(f"  {jpg.name}: PSNR={psnr:6.2f}dB MAE={mae:5.2f} "
          f"| 原片均值 {a.reshape(-1,3).mean(axis=0).round(1)} "
          f"| 输出均值 {b.reshape(-1,3).mean(axis=0).round(1)}")
