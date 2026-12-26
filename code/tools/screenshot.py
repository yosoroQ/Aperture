"""生成产品截图：真实跑一次小批量转换，截取窗口保存为 PNG。

用法:
    python tools/screenshot.py [输出目录]
默认输出到仓库根目录的 screenshot/ 目录。
"""
from __future__ import annotations

import shutil
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import tkinter as tk
from tkinter import messagebox

from PIL import ImageGrab

from nef2jpg import gui as gui_mod

SRC = Path(r"C:\Users\yo\Desktop\新建文件夹 (2)\100NCD90")
DST = Path(r"C:\Users\yo\Desktop\新建文件夹 (2)\CS")
OUT_DIR = Path(sys.argv[1]) if len(sys.argv) > 1 else \
    Path(__file__).resolve().parents[2] / "screenshot"
OUT_FILE = OUT_DIR / "aperture.png"

# 截图时不弹窗
messagebox.showinfo = lambda *a, **k: None
messagebox.showwarning = lambda *a, **k: None
messagebox.showerror = lambda *a, **k: None
messagebox.askyesno = lambda *a, **k: True


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    # 备份用户配置，截图结束后还原
    cfg = gui_mod.CONFIG_FILE
    backup = cfg.read_bytes() if cfg.exists() else None

    tmp = Path(tempfile.mkdtemp(prefix="aperture_shot_"))
    in_dir = SRC          # 用真实测试目录，截图里的路径更真实
    out_dir = DST         # 用真实输出目录
    out_dir.mkdir(parents=True, exist_ok=True)

    root = tk.Tk()
    app = gui_mod.Nef2JpgApp(root)
    root.geometry("+40+20")

    app.input_dir.set(str(in_dir))
    app.output_dir.set(str(out_dir))
    app._refresh_list()

    done = {"flag": False}
    orig_done = app._on_done

    def patched(summary):
        orig_done(summary)
        done["flag"] = True

    app._on_done = patched
    app._start()

    def wait_and_shoot():
        if not done["flag"]:
            root.after(200, wait_and_shoot)
            return
        # 置顶并等界面稳定
        root.attributes("-topmost", True)
        root.lift()
        root.update_idletasks()
        root.update()
        time.sleep(1.2)
        root.update()

        x, y = root.winfo_rootx(), root.winfo_rooty()
        w, h = root.winfo_width(), root.winfo_height()
        print(f"window bbox: ({x}, {y}, {x + w}, {y + h})  {w}x{h}")
        img = ImageGrab.grab(bbox=(x, y, x + w, y + h), all_screens=True)
        img.save(OUT_FILE)
        print("screenshot saved:", OUT_FILE, img.size)

        root.attributes("-topmost", False)
        root.destroy()

    root.after(200, wait_and_shoot)
    root.mainloop()

    shutil.rmtree(tmp, ignore_errors=True)
    if backup is not None:
        cfg.write_bytes(backup)
    elif cfg.exists():
        cfg.unlink()
    print("done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
