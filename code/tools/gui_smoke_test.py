"""GUI 冒烟测试：真实创建窗口，走完「扫描 -> 后台线程转换 -> 队列回传 -> 表格/进度更新」全链路。

不依赖桌面截图（CI/无头环境也能跑）。
"""
import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import tkinter as tk
from tkinter import messagebox

from nef2jpg import gui as gui_mod

# 屏蔽弹窗，避免阻塞
messagebox.showinfo = lambda *a, **k: print("[showinfo]", a[1] if len(a) > 1 else "")
messagebox.showwarning = lambda *a, **k: print("[showwarn]", a[1] if len(a) > 1 else "")
messagebox.showerror = lambda *a, **k: print("[showerror]", a[1] if len(a) > 1 else "")
messagebox.askyesno = lambda *a, **k: True

SRC = Path(r"C:\Users\yo\Desktop\新建文件夹 (2)\100NCD90")
tmp = Path(tempfile.mkdtemp(prefix="nef2jpg_gui_"))
in_dir = tmp / "in"
out_dir = tmp / "out"
in_dir.mkdir()
for name in ("DSC_0001.NEF", "DSC_0022.NEF"):
    shutil.copy2(SRC / name, in_dir / name)

print("== 启动 GUI ==")
root = tk.Tk()
app = gui_mod.Nef2JpgApp(root)
app.input_dir.set(str(in_dir))
app.output_dir.set(str(out_dir))

app._refresh_list()
rows = app.tree.get_children()
print(f"文件列表行数: {len(rows)}")
assert len(rows) == 2, "扫描结果不正确"
print("首行:", app.tree.item(rows[0], "values"))

# 启动转换（走 GUI 的线程 + 队列 + 进度回调）
done = threading.Event()
orig_done = app._on_done


def patched(summary):
    orig_done(summary)
    done.set()


app._on_done = patched
app._start()

print("== 等待转换完成 ==")


def poll_done():
    if done.is_set():
        root.quit()
    else:
        root.after(100, poll_done)


root.after(100, poll_done)
root.mainloop()
finished = done.is_set()

assert finished, "GUI 转换超时"
outs = sorted(out_dir.glob("*.jpg"))
print("输出文件:", [(p.name, f"{p.stat().st_size/1024/1024:.2f}MB") for p in outs])
assert len(outs) == 2, "输出数量不对"
for p in outs:
    from PIL import Image
    with Image.open(p) as im:
        ex = im.getexif()
        print(f"  {p.name} size={im.size} Make={ex.get(271)} Model={ex.get(272)}")
        assert im.size == (4288, 2848)
        assert ex.get(272) == "NIKON D90"

print("== 表格内容 ==")
for r in app.tree.get_children():
    print("  ", app.tree.item(r, "values"))
print("状态栏:", app.status_var.get())

shutil.rmtree(tmp, ignore_errors=True)
print("== GUI 冒烟测试通过 ==")
