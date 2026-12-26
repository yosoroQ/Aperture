"""生成博客配图（流程图 / EXIF 结构图 / 数据对比图）。

用法: python tools/make_blog_figs.py
输出: ../blog/*.png
"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei"]
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["figure.dpi"] = 160

OUT = Path(__file__).resolve().parents[2] / "blog"
OUT.mkdir(parents=True, exist_ok=True)

C_BG = "#12172a"
C_PANEL = "#1d2740"
C_LINE = "#3b4c73"
C_TEXT = "#e8eefc"
C_MUTED = "#9fb0d0"
C_ACCENT = "#7ee08f"
C_BLUE = "#4f8fd8"
C_AMBER = "#e8b04b"
C_RED = "#e06c75"


def _box(ax, x, y, w, h, text, color=C_BLUE, fs=11, weight="normal"):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.012,rounding_size=0.02",
                                linewidth=1.4, edgecolor=color, facecolor=C_PANEL))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", color=C_TEXT,
            fontsize=fs, fontweight=weight, linespacing=1.5)


def _arrow(ax, x1, y1, x2, y2, color=C_MUTED, style="-|>", lw=1.6):
    ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle=style,
                                 mutation_scale=13, color=color, linewidth=lw,
                                 shrinkA=2, shrinkB=2))


# ---------------------------------------------------------------------------
# 图 1：转换管线
# ---------------------------------------------------------------------------
def fig_pipeline() -> None:
    fig, ax = plt.subplots(figsize=(11.2, 4.3))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    fig.patch.set_facecolor(C_BG)
    ax.set_facecolor(C_BG)

    ax.text(0.012, 0.945, "Aperture 转换管线", color=C_TEXT, fontsize=15,
            fontweight="bold", va="center")
    ax.text(0.012, 0.885, "两条路径：重新显影（可调） / 原片直取（无损）",
            color=C_MUTED, fontsize=10.5, va="center")

    # 主链路
    y = 0.60
    h = 0.17
    w = 0.145
    xs = [0.015, 0.185, 0.355, 0.525, 0.695, 0.845]
    labels = [
        "NEF\n(TIFF 容器)",
        "LibRaw 解码\n16bit · demosaic",
        "色彩处理\n相机WB · sRGB",
        "取景裁剪\n对齐机身尺寸",
        "Pillow 编码\nq100 · 4:4:4",
        "JPG\n+ EXIF(APP1)",
    ]
    colors = [C_BLUE, C_BLUE, C_BLUE, C_BLUE, C_BLUE, C_ACCENT]
    for x, t, c in zip(xs, labels, colors):
        _box(ax, x, y, w, h, t, color=c, fs=10.5)
    for i in range(len(xs) - 1):
        _arrow(ax, xs[i] + w, y + h / 2, xs[i + 1], y + h / 2)

    # 旁路：内嵌原片直取
    y2 = 0.26
    _box(ax, 0.185, y2, 0.29, 0.15, "extract_thumb()\n取出机身生成的 JPEG（零解码）\n0.15 s/张",
         color=C_AMBER, fs=10.5)
    _arrow(ax, 0.015 + w / 2, y, 0.33, y2 + 0.15, color=C_AMBER)
    _arrow(ax, 0.475, y2 + 0.075, 0.695 + w / 2, y, color=C_AMBER)

    # EXIF 支线
    _box(ax, 0.695, 0.26, 0.30, 0.15,
         "exif.py 自研 TIFF 解析\n偏移重映射 · 剔除 XMP", color=C_AMBER, fs=10.5)
    _arrow(ax, 0.845, y2 + 0.15, 0.912, y, color=C_AMBER)

    ax.text(0.012, 0.075,
            "实测：完整解码 23 张 32.9 s（1.4 s/张）｜内嵌直取 23 张 3.4 s（0.15 s/张）",
            color=C_MUTED, fontsize=10)
    fig.savefig(OUT / "fig_pipeline.png", facecolor=C_BG, bbox_inches="tight")
    plt.close(fig)


# ---------------------------------------------------------------------------
# 图 2：EXIF 重建
# ---------------------------------------------------------------------------
def fig_exif() -> None:
    fig, ax = plt.subplots(figsize=(11.2, 4.6))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    fig.patch.set_facecolor(C_BG)
    ax.set_facecolor(C_BG)

    ax.text(0.012, 0.945, "EXIF 从 NEF 到 JPEG 的重建", color=C_TEXT, fontsize=15,
            fontweight="bold", va="center")
    ax.text(0.012, 0.885,
             "NEF 里的偏移指向 NEF 文件本身，直接搬运到 JPEG 必然失效 —— 必须重映射",
             color=C_MUTED, fontsize=10.5, va="center")

    # 左：NEF
    ax.text(0.06, 0.80, "① NEF 文件（TIFF）", color=C_BLUE, fontsize=11.5,
            fontweight="bold", ha="center")
    _box(ax, 0.015, 0.63, 0.09, 0.10, "头\nMM*", color=C_BLUE, fs=9.5)
    _box(ax, 0.125, 0.63, 0.09, 0.10, "IFD0\n@8", color=C_BLUE, fs=9.5)
    _box(ax, 0.235, 0.63, 0.09, 0.10, "ExifIFD\n34665", color=C_BLUE, fs=9.5)
    _box(ax, 0.345, 0.63, 0.09, 0.10, "GPSIFD\n34853", color=C_BLUE, fs=9.5)
    _arrow(ax, 0.105, 0.68, 0.125, 0.68)
    _arrow(ax, 0.215, 0.68, 0.235, 0.68)
    _arrow(ax, 0.325, 0.68, 0.345, 0.68)
    _box(ax, 0.015, 0.44, 0.42, 0.11,
         "外部数据区：ASCII / RATIONAL / MakerNote\n偏移指向 NEF 绝对位置", color=C_MUTED,
         fs=9.5)
    _box(ax, 0.015, 0.25, 0.42, 0.12,
         "XMP 包 (tag 700) ≈ 96 KB\n→ 整块 EXIF 102,276 B > JPEG APP1 上限 65,533 B",
         color=C_RED, fs=9.8)

    # 中间处理
    ax.text(0.55, 0.80, "② 重建", color=C_AMBER, fontsize=11.5, fontweight="bold",
            ha="center")
    _box(ax, 0.46, 0.56, 0.18, 0.14, "重算每个\nIFD 的新偏移", color=C_AMBER, fs=10)
    _box(ax, 0.46, 0.38, 0.18, 0.14, "改写子 IFD\n指针标签", color=C_AMBER, fs=10)
    _box(ax, 0.46, 0.20, 0.18, 0.14, "剔除 XMP 等\n超大字段", color=C_AMBER, fs=10)
    _arrow(ax, 0.55, 0.56, 0.55, 0.52, color=C_AMBER)
    _arrow(ax, 0.55, 0.38, 0.55, 0.34, color=C_AMBER)

    # 右：JPEG
    ax.text(0.855, 0.80, "③ JPEG APP1", color=C_ACCENT, fontsize=11.5,
            fontweight="bold", ha="center")
    _box(ax, 0.70, 0.63, 0.30, 0.10, "Exif\\0\\0 + 重建的 TIFF 链", color=C_ACCENT, fs=10)
    _arrow(ax, 0.64, 0.63, 0.70, 0.68, color=C_ACCENT)
    _box(ax, 0.70, 0.44, 0.30, 0.11, "最终 EXIF 块 1,648 B\n24 主标签 + 31 Exif 子标签",
         color=C_ACCENT, fs=9.8)

    ax.text(0.012, 0.10,
            "坑：Pillow 收到裸 TIFF 会原样写入 APP1，读回时因缺少 Exif\\0\\0 前缀被整个忽略（标签数=0）",
            color=C_MUTED, fontsize=9.8)
    fig.savefig(OUT / "fig_exif.png", facecolor=C_BG, bbox_inches="tight")
    plt.close(fig)


# ---------------------------------------------------------------------------
# 图 3：白平衡 / 提亮参数与机身原片的差距
# ---------------------------------------------------------------------------
def fig_wb() -> None:
    variants = ["相机WB\n+自动提亮", "相机WB\n不提亮", "自动WB\n+自动提亮",
                "自动WB\n不提亮", "日光WB\n不提亮"]
    psnr_22 = [21.99, 13.19, 18.28, 11.95, 13.77]
    psnr_24 = [13.72, 13.17, 13.91, 12.90, 13.14]
    x = range(len(variants))
    w = 0.38

    fig, ax = plt.subplots(figsize=(10.2, 4.4))
    fig.patch.set_facecolor(C_BG)
    ax.set_facecolor(C_BG)
    ax.bar([i - w / 2 for i in x], psnr_22, w, label="DSC_0022（机身偏暖）",
           color=C_BLUE, edgecolor=C_BG)
    ax.bar([i + w / 2 for i in x], psnr_24, w, label="DSC_0024（机身偏中性）",
           color=C_AMBER, edgecolor=C_BG)
    ax.axhline(30, color=C_RED, ls="--", lw=1.2)
    ax.text(len(variants) - 0.45, 30.6, "PSNR 30dB 以上才算肉眼难辨", color=C_RED,
            fontsize=9.5, ha="right")

    ax.set_xticks(list(x))
    ax.set_xticklabels(variants, color=C_TEXT, fontsize=10)
    ax.tick_params(colors=C_MUTED)
    ax.set_ylabel("PSNR (dB) vs 机身直出 JPG", color=C_TEXT, fontsize=11)
    ax.set_title("白平衡 / 提亮参数扫描：LibRaw 默认最接近机身，但无法 1:1 复现",
                 color=C_TEXT, fontsize=13, fontweight="bold", pad=12)
    ax.grid(axis="y", color=C_LINE, alpha=0.5, lw=0.7)
    for s in ax.spines.values():
        s.set_color(C_LINE)
    leg = ax.legend(facecolor=C_PANEL, edgecolor=C_LINE, fontsize=10)
    for t in leg.get_texts():
        t.set_color(C_TEXT)
    ax.text(0.0, -0.22, "差异来源：机身 Picture Control 是私有影调曲线；"
                        "部分帧机身用自动白平衡，而 NEF 记录的是 as-shot 白平衡",
            transform=ax.transAxes, color=C_MUTED, fontsize=9.6)
    fig.savefig(OUT / "fig_wb.png", facecolor=C_BG, bbox_inches="tight")
    plt.close(fig)


# ---------------------------------------------------------------------------
# 图 4：打包瘦身 + 速度对比
# ---------------------------------------------------------------------------
def fig_compare() -> None:
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.6, 4.2),
                                   gridspec_kw={"width_ratios": [1.25, 1]})
    fig.patch.set_facecolor(C_BG)

    # 左：体积
    ax1.set_facecolor(C_BG)
    labels = ["首次打包\n(rawpy→imageio→torch)", "排除依赖链后"]
    vals = [270.8, 25.9]
    bars = ax1.bar(labels, vals, color=[C_RED, C_ACCENT], width=0.5, edgecolor=C_BG)
    for b, v in zip(bars, vals):
        ax1.text(b.get_x() + b.get_width() / 2, v + 7, f"{v} MB", ha="center",
                 color=C_TEXT, fontsize=12, fontweight="bold")
    ax1.set_ylim(0, 320)
    ax1.set_ylabel("exe 体积 (MB)", color=C_TEXT, fontsize=11)
    ax1.set_title("打包瘦身", color=C_TEXT, fontsize=13, fontweight="bold", pad=10)
    ax1.tick_params(colors=C_MUTED)
    ax1.grid(axis="y", color=C_LINE, alpha=0.5, lw=0.7)
    for s in ax1.spines.values():
        s.set_color(C_LINE)
    ax1.text(0.5, -0.19, "imageio 是 torch/scipy/pandas 的入口；排除后打包耗时 256s → 23s",
             transform=ax1.transAxes, color=C_MUTED, fontsize=9.4, ha="center")

    # 右：速度
    ax2.set_facecolor(C_BG)
    bars2 = ax2.bar(["完整解码", "内嵌直取"], [32.9, 3.4], color=[C_BLUE, C_ACCENT],
                    width=0.5, edgecolor=C_BG)
    for b, v in zip(bars2, [32.9, 3.4]):
        ax2.text(b.get_x() + b.get_width() / 2, v + 0.8, f"{v}s", ha="center",
                 color=C_TEXT, fontsize=12, fontweight="bold")
    ax2.set_ylim(0, 40)
    ax2.set_ylabel("23 张耗时 (s)", color=C_TEXT, fontsize=11)
    ax2.set_title("两种模式", color=C_TEXT, fontsize=13, fontweight="bold", pad=10)
    ax2.tick_params(colors=C_MUTED)
    ax2.grid(axis="y", color=C_LINE, alpha=0.5, lw=0.7)
    for s in ax2.spines.values():
        s.set_color(C_LINE)
    ax2.text(0.5, -0.19, "内嵌直取与机身 JPG 的 PSNR 42.17 dB（像素级一致）",
             transform=ax2.transAxes, color=C_MUTED, fontsize=9.4, ha="center")

    fig.tight_layout()
    fig.savefig(OUT / "fig_compare.png", facecolor=C_BG, bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    fig_pipeline()
    fig_exif()
    fig_wb()
    fig_compare()
    for p in sorted(OUT.glob("*.png")):
        print("generated:", p.name, f"{p.stat().st_size/1024:.0f} KB")
