"""命令行界面：适合批量脚本 / 无界面环境。

用法示例:
    python main.py --cli "C:\\photos\\NEF" "D:\\out" --quality 100
    python main.py --cli 输入目录 输出目录 --mode embedded --recursive
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import core
from .core import MODE_DECODE, MODE_EMBEDDED, ConvertOptions


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="aperture",
        description="相机原始格式（NEF/ARW/CR2/CR3/RAF/ORF/RW2/PEF/DNG…）批量转换为 JPG"
                    "（默认 100 质量 + 4:4:4，不做色度压缩）",
    )
    p.add_argument("input", help="输入文件夹")
    p.add_argument("output", help="输出文件夹")
    p.add_argument("--mode", choices=(MODE_DECODE, MODE_EMBEDDED), default=MODE_DECODE,
                   help="decode=LibRaw 完整解码；embedded=直接提取机身内嵌 JPEG")
    p.add_argument("--quality", type=int, default=100, help="JPEG 质量 1-100（默认 100）")
    p.add_argument("--wb", choices=("camera", "auto", "daylight"), default="camera",
                   help="白平衡模式")
    p.add_argument("--color", choices=("sRGB", "AdobeRGB"), default="sRGB", help="色彩空间")
    p.add_argument("--no-exif", action="store_true", help="不保留 EXIF")
    p.add_argument("--no-match-size", action="store_true",
                   help="不裁剪到与机身原片相同的尺寸")
    p.add_argument("--no-auto-bright", action="store_true", help="关闭自动提亮")
    p.add_argument("--recursive", action="store_true", help="递归扫描子文件夹")
    p.add_argument("--keep-structure", action="store_true", help="保留子目录结构")
    p.add_argument("--no-overwrite", action="store_true", help="跳过已存在的同名文件")
    p.add_argument("--optimize", action="store_true", help="启用 JPEG optimize（会二次压缩）")
    p.add_argument("--quiet", action="store_true", help="只输出最终结果")
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv if argv is not None else sys.argv[1:])

    options = ConvertOptions(
        mode=args.mode,
        quality=max(1, min(100, args.quality)),
        subsampling=0,
        white_balance=args.wb,
        output_color=args.color,
        preserve_exif=not args.no_exif,
        match_camera_size=not args.no_match_size,
        auto_bright=not args.no_auto_bright,
        overwrite=not args.no_overwrite,
        recursive=args.recursive,
        keep_structure=args.keep_structure,
        optimize=args.optimize,
    )

    try:
        files = core.scan_raw_files(Path(args.input), options.recursive)
    except core.ConversionError as exc:
        print(f"[错误] {exc}", file=sys.stderr)
        return 2

    if not files:
        print(f"[提示] 在 {args.input} 中没有找到原始文件。")
        return 0

    def on_log(level: str, text: str) -> None:
        if not args.quiet:
            prefix = {"info": "", "warn": "[警告] ", "error": "[错误] "}.get(level, "")
            print(f"{prefix}{text}", flush=True)

    summary = core.convert_batch(
        files, Path(args.output), options,
        source_root=Path(args.input),
        on_log=on_log,
    )

    print()
    print("=" * 60)
    print(f"总文件 : {summary.total}")
    print(f"成功   : {summary.succeeded}")
    print(f"跳过   : {summary.skipped}")
    print(f"失败   : {summary.failed}")
    print(f"耗时   : {summary.elapsed:.1f} 秒")
    print(f"输出量 : {summary.total_mb:.1f} MB")
    print("=" * 60)
    return 0 if summary.failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
