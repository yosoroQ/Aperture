"""把 blog/*.mmd 渲染成 blog/*.svg（Mermaid CLI）。

依赖：
    npm install @mermaid-js/mermaid-cli
若 puppeteer 未下载 Chromium，可用系统 Chrome：
    创建 puppeteer-config.json:
    {"executablePath": "C:\\\\Program Files\\\\Google\\\\Chrome\\\\Application\\\\chrome.exe",
     "args": ["--no-sandbox", "--disable-gpu"]}

用法:
    python tools/render_mermaid.py [--mmd <目录>] [--cfg puppeteer-config.json]
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BLOG = ROOT / "blog"
BG = "#12172a"


def find_mmdc() -> str | None:
    exe = shutil.which("mmdc")
    if exe:
        return exe
    for base in (Path.cwd(), ROOT, ROOT.parent):
        for cand in (base / "node_modules" / ".bin" / "mmdc.cmd",
                     base / "node_modules" / ".bin" / "mmdc"):
            if cand.exists():
                return str(cand)
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mmd", default=str(BLOG))
    ap.add_argument("--cfg", default="")
    args = ap.parse_args()

    mmdc = find_mmdc()
    if not mmdc:
        print("找不到 mmdc，请先执行: npm install @mermaid-js/mermaid-cli")
        return 2

    src_dir = Path(args.mmd)
    files = sorted(src_dir.glob("*.mmd"))
    if not files:
        print(f"{src_dir} 下没有 .mmd 文件")
        return 1

    for f in files:
        out = f.with_suffix(".svg")
        cmd = [mmdc, "-i", str(f), "-o", str(out), "-b", BG, "--scale", "1"]
        if args.cfg:
            cmd = [mmdc, "-p", args.cfg] + cmd[1:]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode == 0 and out.exists():
            print(f"OK  {out.name}  {out.stat().st_size/1024:.1f} KB")
        else:
            print(f"FAIL {f.name}\n{r.stdout[-500:]}\n{r.stderr[-500:]}")
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
