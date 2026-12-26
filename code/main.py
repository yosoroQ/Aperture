"""Aperture —— 相机原始格式批量转 JPG，程序入口。

用法:
    双击运行        -> 启动图形界面
    main.py --cli IN OUT [选项]  -> 命令行批量转换
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

# 兼容 PyInstaller 打包后的运行方式
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from nef2jpg import core  # noqa: E402


def _attach_console() -> None:
    """打包成无控制台 exe 后，让 --cli 模式仍能向控制台输出。

    Windows 上用 AttachConsole 挂到调用方（例如 cmd / PowerShell）的控制台，
    并重新绑定 stdout / stderr；其他平台为 no-op。
    """
    if not sys.platform.startswith("win"):
        return
    if not getattr(sys, "frozen", False):
        return
    try:
        import ctypes

        if ctypes.windll.kernel32.AttachConsole(-1):
            import io

            # 跟随调用方控制台的代码页（中文系统通常是 cp936 / GBK），
            # 否则中文输出会出现乱码。
            try:
                cp = int(ctypes.windll.kernel32.GetConsoleOutputCP())
                encoding = "utf-8" if cp == 65001 else f"cp{cp}"
            except Exception:
                encoding = "utf-8"

            sys.stdout = io.TextIOWrapper(
                open("CONOUT$", "w", encoding=encoding, errors="replace", closefd=True),
                encoding=encoding, errors="replace", line_buffering=True)
            sys.stderr = io.TextIOWrapper(
                open("CONOUT$", "w", encoding=encoding, errors="replace", closefd=True),
                encoding=encoding, errors="replace", line_buffering=True)
    except Exception:
        pass


def main() -> int:
    argv = sys.argv[1:]
    if "--cli" in argv:
        _attach_console()
        from nef2jpg.cli import main as cli_main

        return cli_main([a for a in argv if a != "--cli"])

    try:
        from nef2jpg.gui import main as gui_main

        return gui_main()
    except Exception:
        # GUI 无法启动时（例如缺少 Tk）退回命令行提示
        import traceback

        sys.stderr.write("图形界面启动失败：\n" + traceback.format_exc() + "\n")
        sys.stderr.write("命令行用法： main.py --cli 输入目录 输出目录\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
