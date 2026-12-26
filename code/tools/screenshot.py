"""生成产品截图：按软件「刚打开」的原样状态截取窗口。

用法:
    python tools/screenshot.py [输出目录]          # 默认抓取初始状态
    python tools/screenshot.py --demo [输出目录]   # 抓取跑完一批后的状态
默认输出到仓库根目录的 screenshot/aperture.png。
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import tkinter as tk
from tkinter import messagebox

from PIL import ImageGrab

from nef2jpg import gui as gui_mod

SRC = Path(r"C:\Users\yo\Desktop\新建文件夹 (2)\100NCD90")
DST = Path(r"C:\Users\yo\Desktop\新建文件夹 (2)\CS")

args = [a for a in sys.argv[1:]]
demo = "--demo" in args
args = [a for a in args if a != "--demo"]
OUT_DIR = Path(args[0]) if args else Path(__file__).resolve().parents[2] / "screenshot"
OUT_FILE = OUT_DIR / "aperture.png"

messagebox.showinfo = lambda *a, **k: None
messagebox.showwarning = lambda *a, **k: None
messagebox.showerror = lambda *a, **k: None
messagebox.askyesno = lambda *a, **k: True


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    # 备份用户配置，截图结束后还原
    cfg = gui_mod.CONFIG_FILE
    backup = cfg.read_bytes() if cfg.exists() else None

    root = tk.Tk()
    app = gui_mod.Nef2JpgApp(root)
    root.geometry("+40+20")

    if demo:
        app.input_dir.set(str(SRC))
        app.output_dir.set(str(DST))
        app._refresh_list()
        done = {"flag": False}
        orig_done = app._on_done

        def patched(summary):
            orig_done(summary)
            done["flag"] = True

        app._on_done = patched
        app._start()

    def shoot():
        if demo and not done["flag"]:
            root.after(200, shoot)
            return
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

    root.after(300, shoot)
    root.mainloop()

    if backup is not None:
        cfg.write_bytes(backup)
    elif cfg.exists():
        cfg.unlink()
    print("done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
