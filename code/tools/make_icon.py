"""生成应用图标 assets/app.ico（纯 Pillow，无需设计软件）。

设计：深色圆角底板 + 六叶光圈（aperture）造型。
"""
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parents[1] / "assets" / "app.ico"
OUT.parent.mkdir(parents=True, exist_ok=True)

S = 256
SS = 4  # 超采样倍数，绘制后缩小以获得平滑边缘
W = S * SS

img = Image.new("RGBA", (W, W), (0, 0, 0, 0))
d = ImageDraw.Draw(img)

# 圆角底板
d.rounded_rectangle([6 * SS, 6 * SS, W - 6 * SS, W - 6 * SS], radius=42 * SS,
                    fill=(18, 24, 38, 255), outline=(56, 120, 196, 255), width=5 * SS)

cx = cy = W / 2
R = 88 * SS          # 光圈外半径
HOLE = 34 * SS       # 光圈孔径
BLADES = 6

blade_colors = [
    (72, 158, 226, 255),
    (60, 140, 210, 255),
    (48, 122, 196, 255),
    (44, 108, 182, 255),
    (56, 130, 204, 255),
    (66, 148, 218, 255),
]

# 六片光圈叶片：每片是 外圆弧两点 + 孔径边两点的四边形
for i in range(BLADES):
    a0 = 2 * math.pi * i / BLADES
    a1 = 2 * math.pi * (i + 1) / BLADES
    am = a0 + (a1 - a0) * 0.5
    outer0 = (cx + R * math.cos(a0), cy + R * math.sin(a0))
    outer1 = (cx + R * math.cos(a1), cy + R * math.sin(a1))
    inner0 = (cx + HOLE * math.cos(am - 0.42), cy + HOLE * math.sin(am - 0.42))
    inner1 = (cx + HOLE * math.cos(am + 0.42), cy + HOLE * math.sin(am + 0.42))
    d.polygon([outer0, outer1, inner1, inner0], fill=blade_colors[i % len(blade_colors)])

# 中心孔
d.ellipse([cx - HOLE * 0.96, cy - HOLE * 0.96, cx + HOLE * 0.96, cy + HOLE * 0.96],
          fill=(12, 16, 26, 255))

# 右上角绿色对焦框点缀
d.ellipse([W - 74 * SS, 34 * SS, W - 40 * SS, 68 * SS], outline=(126, 224, 143, 255),
          width=5 * SS)

img = img.resize((S, S), Image.LANCZOS)
img.save(OUT, format="ICO", sizes=[(256, 256), (128, 128), (64, 64), (48, 48),
                                    (32, 32), (24, 24), (16, 16)])
print("icon written:", OUT, OUT.stat().st_size, "bytes")
