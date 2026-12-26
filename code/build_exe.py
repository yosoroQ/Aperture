"""打包脚本：生成单文件、免安装的 Windows exe。

用法:
    python build_exe.py            # 打包到 ../exe/
    python build_exe.py --clean    # 先清理构建缓存再打包

产物:
    ../exe/Aperture.exe   —— 单个可执行文件，双击即用，无需安装 Python。
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
EXE_DIR = ROOT.parent / "exe"
BUILD_DIR = ROOT / "_build"
SPEC_DIR = ROOT / "_build" / "spec"
ICON = ROOT / "assets" / "app.ico"
APP_NAME = "Aperture"


def ensure_dependencies() -> None:
    print("==> 检查依赖 ...")
    required = ["rawpy", "numpy", "PIL", "PyInstaller"]
    missing = []
    for mod in required:
        try:
            __import__(mod)
        except Exception:
            missing.append(mod)
    if missing:
        print("缺少模块:", ", ".join(missing))
        print("正在安装: pip install " + " ".join(missing))
        subprocess.check_call([sys.executable, "-m", "pip", "install", *missing])


def build(clean: bool = False) -> Path:
    ensure_dependencies()

    if clean and BUILD_DIR.exists():
        shutil.rmtree(BUILD_DIR, ignore_errors=True)
    SPEC_DIR.mkdir(parents=True, exist_ok=True)
    EXE_DIR.mkdir(parents=True, exist_ok=True)

    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",            # 单个 exe
        "--windowed",           # 双击不弹黑窗口
        "--noupx",              # 不使用 UPX 压缩
        "--name", APP_NAME,
        "--distpath", str(EXE_DIR),
        "--workpath", str(BUILD_DIR),
        "--specpath", str(SPEC_DIR),
        "--hidden-import", "rawpy",
        "--hidden-import", "rawpy._rawpy",
        "--hidden-import", "numpy",
        # rawpy.enhance 里 import imageio，而 imageio 会连带把
        # torch / scipy / pandas / matplotlib 整条依赖链拖进来（体积暴涨到 270MB），
        # 本程序用不到 enhance，这里直接排除。
        "--exclude-module", "imageio",
        "--exclude-module", "torch",
        "--exclude-module", "torchvision",
        "--exclude-module", "scipy",
        "--exclude-module", "pandas",
        "--exclude-module", "sklearn",
        "--exclude-module", "skimage",
        "--exclude-module", "matplotlib",
        "--exclude-module", "networkx",
        "--exclude-module", "sympy",
        "--exclude-module", "astropy",
        "--exclude-module", "cv2",
        "--exclude-module", "IPython",
        "--exclude-module", "pytest",
        "--exclude-module", "tkinter.test",
        "--exclude-module", "unittest",
        "--exclude-module", "pydoc_data",
    ]
    if ICON.exists():
        cmd += ["--icon", str(ICON)]
    cmd.append(str(ROOT / "main.py"))

    print("==> 执行 PyInstaller ...")
    print(" ".join(cmd))
    started = time.time()
    subprocess.check_call(cmd, cwd=str(ROOT))
    print(f"==> 打包完成，用时 {time.time() - started:.1f}s")

    exe = EXE_DIR / f"{APP_NAME}.exe"
    if not exe.exists():
        raise SystemExit(f"未找到产物: {exe}")
    print(f"==> 产物: {exe}  ({exe.stat().st_size/1024/1024:.1f} MB)")
    return exe


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--clean", action="store_true", help="打包前清理构建缓存")
    args = ap.parse_args()
    build(clean=args.clean)
