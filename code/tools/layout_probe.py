"""布局体检：打印各关键控件的几何，确认没有空白区 / 没有被裁切。

用法: python tools/layout_probe.py
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import tkinter as tk

from nef2jpg import gui as gui_mod

SRC = Path(r"C:\Users\yo\Desktop\新建文件夹 (2)\100NCD90")

root = tk.Tk()
app = gui_mod.Nef2JpgApp(root)
app.input_dir.set(str(SRC))
app._refresh_list()
root.update_idletasks()
root.update()
time.sleep(0.6)
root.update()

W, H = root.winfo_width(), root.winfo_height()
print(f"window: {W}x{H}  screen: {root.winfo_screenwidth()}x{root.winfo_screenheight()}")
print(f"root frame: {app.winfo_width()}x{app.winfo_height()} at "
      f"({app.winfo_rootx()-root.winfo_rootx()}, {app.winfo_rooty()-root.winfo_rooty()})")


def walk(w, depth=0):
    for child in w.winfo_children():
        try:
            info = (f"{child.winfo_class():12s} x={child.winfo_x():4d} y={child.winfo_y():4d} "
                    f"w={child.winfo_width():4d} h={child.winfo_height():4d} "
                    f"right={child.winfo_x() + child.winfo_width():4d}")
        except Exception:
            info = ""
        if depth <= 1 and child.winfo_class() not in ("Text", "Toplevel"):
            print("  " * depth + info)
        walk(child, depth + 1)


walk(root)

# 检查：窗口宽度是否被浪费（最右侧控件离窗口右边太远）
rightmost = 0
for child in root.winfo_children():
    for c in child.winfo_children():
        try:
            rightmost = max(rightmost, c.winfo_x() + c.winfo_width())
        except Exception:
            pass
print(f"\n窗口宽 {W}，最右侧控件右边界 {rightmost}，右侧空白 {W - rightmost}px")
print(f"窗口高 {H}，日志底边 {app.log.winfo_rooty() + app.log.winfo_height() - root.winfo_rooty()}px")

root.destroy()
