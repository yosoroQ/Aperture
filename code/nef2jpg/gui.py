"""Tkinter 桌面界面：Aperture —— 原始格式批量转 JPG。

特点:
    * 中文界面，操作直观；
    * 输入/输出目录可视化选择，实时统计待转换文件；
    * 后台线程转换，界面不卡死，实时进度 + 逐文件日志；
    * 支持随时停止；
    * 记住上次使用的目录。
"""

from __future__ import annotations

import json
import os
import queue
import threading
import time
import traceback
from pathlib import Path
from typing import Optional

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from . import core
from .core import (MODE_DECODE, MODE_EMBEDDED, ConversionError, ConvertOptions)

APP_TITLE = "Aperture · 原始格式批量转 JPG"
CONFIG_DIR = Path(os.environ.get("APPDATA", Path.home())) / "Aperture"
CONFIG_FILE = CONFIG_DIR / "config.json"


def load_config() -> dict:
    try:
        if CONFIG_FILE.exists():
            return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    except Exception:
        pass
    return {}


def save_config(cfg: dict) -> None:
    try:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        CONFIG_FILE.write_text(json.dumps(cfg, ensure_ascii=False, indent=2),
                               encoding="utf-8")
    except Exception:
        pass


class Nef2JpgApp(ttk.Frame):
    def __init__(self, master: tk.Tk):
        super().__init__(master, padding=10)
        self.master = master
        self.grid(row=0, column=0, sticky="nsew")

        self.cfg = load_config()
        self._msgq: "queue.Queue[tuple]" = queue.Queue()
        self._worker: Optional[threading.Thread] = None
        self._stop_flag = threading.Event()
        self._files: list[Path] = []
        self._rows: dict[str, str] = {}

        self.input_dir = tk.StringVar(value=self.cfg.get("input_dir", ""))
        self.output_dir = tk.StringVar(value=self.cfg.get("output_dir", ""))
        self.mode = tk.StringVar(value=self.cfg.get("mode", MODE_DECODE))
        self.quality = tk.IntVar(value=int(self.cfg.get("quality", 100)))
        self.wb = tk.StringVar(value=self.cfg.get("wb", "camera"))
        self.keep_exif = tk.BooleanVar(value=bool(self.cfg.get("keep_exif", True)))
        self.match_size = tk.BooleanVar(value=bool(self.cfg.get("match_size", True)))
        self.auto_bright = tk.BooleanVar(value=bool(self.cfg.get("auto_bright", True)))
        self.overwrite = tk.BooleanVar(value=bool(self.cfg.get("overwrite", True)))
        self.recursive = tk.BooleanVar(value=bool(self.cfg.get("recursive", False)))
        self.keep_struct = tk.BooleanVar(value=bool(self.cfg.get("keep_struct", False)))
        self.color_space = tk.StringVar(value=self.cfg.get("color_space", "sRGB"))
        self.status_var = tk.StringVar(value="就绪")
        self.count_var = tk.StringVar(value="")
        self.progress_var = tk.DoubleVar(value=0.0)

        self._build_ui()
        self.after(120, self._poll_queue)
        self.master.protocol("WM_DELETE_WINDOW", self._on_close)

    # ------------------------------------------------------------------
    # 界面搭建
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        master = self.master
        master.title(APP_TITLE)
        # 按屏幕分辨率自适应：宽度贴合内容（不会拉出大片空白），
        # 小屏时自动收窄，保证右侧与底部都完整可见。
        sw = master.winfo_screenwidth()
        sh = master.winfo_screenheight()
        win_w = max(880, min(948, sw - 60))
        win_h = max(600, min(700, sh - 100))
        master.geometry(f"{win_w}x{win_h}")
        master.minsize(min(880, sw - 40), min(600, sh - 80))

        # 让各面板随窗口均匀伸缩：表格/日志吃掉多余高度，其余面板铺满宽度
        master.columnconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(4, weight=3)
        self.rowconfigure(5, weight=1)

        # 目录设置
        dir_frame = ttk.LabelFrame(self, text="目录设置", padding=8)
        dir_frame.grid(row=0, column=0, sticky="ew")
        dir_frame.columnconfigure(1, weight=1)

        ttk.Label(dir_frame, text="输入文件夹：").grid(row=0, column=0, sticky="w", pady=3)
        ttk.Entry(dir_frame, textvariable=self.input_dir).grid(row=0, column=1, sticky="ew", pady=3)
        ttk.Button(dir_frame, text="浏览…", command=self._pick_input).grid(row=0, column=2, padx=(6, 0))
        ttk.Button(dir_frame, text="刷新列表", command=self._refresh_list).grid(row=0, column=3, padx=(4, 0))

        ttk.Label(dir_frame, text="输出文件夹：").grid(row=1, column=0, sticky="w", pady=3)
        ttk.Entry(dir_frame, textvariable=self.output_dir).grid(row=1, column=1, sticky="ew", pady=3)
        ttk.Button(dir_frame, text="浏览…", command=self._pick_output).grid(row=1, column=2, padx=(6, 0))
        ttk.Button(dir_frame, text="打开", command=self._open_output).grid(row=1, column=3, padx=(4, 0))

        # 转换选项
        opt_frame = ttk.LabelFrame(self, text="转换选项", padding=8)
        opt_frame.grid(row=1, column=0, sticky="ew", pady=(8, 0))
        for col in (1, 3, 5, 7):
            opt_frame.columnconfigure(col, weight=1)

        ttk.Label(opt_frame, text="转换模式：").grid(row=0, column=0, sticky="w")
        mode_box = ttk.Combobox(opt_frame, textvariable=self.mode, state="readonly",
                                values=(MODE_DECODE, MODE_EMBEDDED), width=16)
        mode_box.grid(row=0, column=1, sticky="w")
        mode_box.bind("<<ComboboxSelected>>", lambda _e: self._on_mode_change())

        ttk.Label(opt_frame, text="JPEG 质量：").grid(row=0, column=2, sticky="w", padx=(16, 0))
        quality_box = ttk.Combobox(opt_frame, textvariable=self.quality, state="readonly",
                                   values=(100, 98, 95, 90, 85, 80, 75), width=6)
        quality_box.grid(row=0, column=3, sticky="w")

        ttk.Label(opt_frame, text="白平衡：").grid(row=0, column=4, sticky="w", padx=(16, 0))
        wb_box = ttk.Combobox(opt_frame, textvariable=self.wb, state="readonly",
                              values=("camera", "auto", "daylight"), width=12)
        wb_box.grid(row=0, column=5, sticky="w")

        ttk.Label(opt_frame, text="色彩空间：").grid(row=0, column=6, sticky="w", padx=(16, 0))
        cs_box = ttk.Combobox(opt_frame, textvariable=self.color_space, state="readonly",
                              values=("sRGB", "AdobeRGB"), width=16)
        cs_box.grid(row=0, column=7, sticky="w")

        # 复选框改成 3 列 x 2 行，避免一行放不下被裁掉
        checks = ttk.Frame(opt_frame)
        checks.grid(row=1, column=0, columnspan=8, sticky="w", pady=(8, 0))
        check_items = (
            ("保留 EXIF", self.keep_exif),
            ("匹配机身原片尺寸", self.match_size),
            ("自动提亮", self.auto_bright),
            ("覆盖同名文件", self.overwrite),
            ("扫描子文件夹", self.recursive),
            ("保留子目录结构", self.keep_struct),
        )
        for idx, (text, var) in enumerate(check_items):
            ttk.Checkbutton(checks, text=text, variable=var).grid(
                row=idx // 3, column=idx % 3, sticky="w", padx=(0, 24), pady=(0, 2))

        # 操作区
        action_frame = ttk.Frame(self)
        action_frame.grid(row=2, column=0, sticky="ew", pady=(8, 0))
        self.start_btn = ttk.Button(action_frame, text="▶ 开始转换", command=self._start)
        self.start_btn.pack(side="left")
        self.stop_btn = ttk.Button(action_frame, text="■ 停止", command=self._stop, state="disabled")
        self.stop_btn.pack(side="left", padx=8)
        ttk.Label(action_frame, textvariable=self.count_var).pack(side="left", padx=(10, 0))

        # 进度条
        prog_frame = ttk.Frame(self)
        prog_frame.grid(row=3, column=0, sticky="ew", pady=(8, 0))
        prog_frame.columnconfigure(0, weight=1)
        self.progress = ttk.Progressbar(prog_frame, variable=self.progress_var, maximum=100.0)
        self.progress.grid(row=0, column=0, sticky="ew")
        ttk.Label(prog_frame, textvariable=self.status_var).grid(row=1, column=0, sticky="w", pady=(3, 0))

        # 文件列表
        list_frame = ttk.LabelFrame(self, text="转换详情", padding=6)
        list_frame.grid(row=4, column=0, sticky="nsew", pady=(8, 0))
        list_frame.rowconfigure(0, weight=1)
        list_frame.columnconfigure(0, weight=1)

        columns = ("name", "status", "size", "bytes", "time")
        self.tree = ttk.Treeview(list_frame, columns=columns, show="headings", height=7)
        heads = {"name": "文件名", "status": "状态", "size": "分辨率",
                 "bytes": "文件大小", "time": "耗时"}
        widths = {"name": 260, "status": 70, "size": 120, "bytes": 100, "time": 80}
        for col in columns:
            self.tree.heading(col, text=heads[col])
            self.tree.column(col, width=widths[col], anchor="w")
        vsb = ttk.Scrollbar(list_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        self.tree.tag_configure("ok", foreground="#1a7f37")
        self.tree.tag_configure("fail", foreground="#c62828")
        self.tree.tag_configure("skip", foreground="#8a8a8a")

        # 日志
        log_frame = ttk.LabelFrame(self, text="运行日志", padding=6)
        log_frame.grid(row=5, column=0, sticky="nsew", pady=(8, 0))
        log_frame.rowconfigure(0, weight=1)
        log_frame.columnconfigure(0, weight=1)
        self.log = tk.Text(log_frame, height=5, wrap="word", state="disabled",
                           font=("Consolas", 9))
        log_sb = ttk.Scrollbar(log_frame, orient="vertical", command=self.log.yview)
        self.log.configure(yscrollcommand=log_sb.set)
        self.log.grid(row=0, column=0, sticky="nsew")
        log_sb.grid(row=0, column=1, sticky="ns")

    # ------------------------------------------------------------------
    # 交互
    # ------------------------------------------------------------------
    def _pick_input(self) -> None:
        d = filedialog.askdirectory(title="选择包含 NEF 文件的文件夹",
                                     initialdir=self.input_dir.get() or str(Path.home()))
        if d:
            self.input_dir.set(d)
            self._refresh_list()

    def _pick_output(self) -> None:
        d = filedialog.askdirectory(title="选择输出文件夹",
                                     initialdir=self.output_dir.get() or str(Path.home()))
        if d:
            self.output_dir.set(d)

    def _open_output(self) -> None:
        d = self.output_dir.get().strip()
        if not d:
            messagebox.showinfo("提示", "请先设置输出文件夹。")
            return
        p = Path(d)
        if not p.exists():
            p.mkdir(parents=True, exist_ok=True)
        if not core.open_in_explorer(p):
            messagebox.showwarning("提示", f"无法打开目录: {p}")

    def _on_mode_change(self) -> None:
        if self.mode.get() == MODE_EMBEDDED:
            self.status_var.set("已选择「内嵌原片直取」：直接取出机身生成的 JPEG，速度极快、与原片 1:1。")
        else:
            self.status_var.set("已选择「完整解码」：由 LibRaw 重新处理 RAW，可自由设定白平衡/色彩空间。")

    def _refresh_list(self) -> None:
        self.tree.delete(*self.tree.get_children())
        self._rows.clear()
        folder = self.input_dir.get().strip()
        if not folder:
            self.count_var.set("")
            return
        try:
            self._files = core.scan_raw_files(Path(folder), self.recursive.get())
        except ConversionError as exc:
            self._log("error", str(exc))
            self.count_var.set("")
            return
        for f in self._files:
            self.tree.insert("", "end", values=(f.name, "待转换", "", "", ""))
        self.count_var.set(f"共 {len(self._files)} 个原始文件待转换")
        self.status_var.set("列表已刷新")

    def _log(self, level: str, text: str) -> None:
        stamp = time.strftime("%H:%M:%S")
        prefix = {"info": "", "warn": "[警告] ", "error": "[错误] "}.get(level, "")
        self.log.configure(state="normal")
        self.log.insert("end", f"[{stamp}] {prefix}{text}\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def _collect_options(self) -> ConvertOptions:
        return ConvertOptions(
            mode=self.mode.get(),
            quality=int(self.quality.get()),
            subsampling=0,           # 固定 4:4:4，不做色度压缩
            white_balance=self.wb.get(),
            output_color=self.color_space.get(),
            preserve_exif=self.keep_exif.get(),
            match_camera_size=self.match_size.get(),
            auto_bright=self.auto_bright.get(),
            overwrite=self.overwrite.get(),
            recursive=self.recursive.get(),
            keep_structure=self.keep_struct.get(),
            optimize=False,
        )

    # ------------------------------------------------------------------
    # 转换
    # ------------------------------------------------------------------
    def _start(self) -> None:
        if self._worker and self._worker.is_alive():
            return
        src = self.input_dir.get().strip()
        dst = self.output_dir.get().strip()
        if not src or not dst:
            messagebox.showwarning("提示", "请填写输入文件夹和输出文件夹。")
            return
        try:
            files = core.scan_raw_files(Path(src), self.recursive.get())
        except ConversionError as exc:
            messagebox.showerror("错误", str(exc))
            return
        if not files:
            messagebox.showinfo("提示", "输入目录中没有找到 NEF/NRW 等原始文件。")
            return
        if Path(dst).resolve() == Path(src).resolve():
            if not messagebox.askyesno("确认", "输入和输出是同一个文件夹，继续吗？"):
                return

        options = self._collect_options()
        self._files = files
        self.tree.delete(*self.tree.get_children())
        self._stop_flag.clear()
        self.progress_var.set(0)
        self.start_btn.configure(state="disabled")
        self.stop_btn.configure(state="normal")
        self.status_var.set("正在转换…")
        self._log("info", f"开始转换 {len(files)} 个文件 -> {dst}")
        self._log("info", f"参数：{options.describe()}")

        self._worker = threading.Thread(target=self._worker_run, args=(files, Path(dst), options),
                                        daemon=True)
        self._worker.start()

    def _worker_run(self, files, output_dir: Path, options: ConvertOptions) -> None:
        try:
            def on_progress(name: str, done: int, total: int, status: str) -> None:
                self._msgq.put(("progress", (name, done, total, status)))

            def on_log(level: str, text: str) -> None:
                self._msgq.put(("log", (level, text)))

            summary = core.convert_batch(
                files, output_dir, options,
                source_root=Path(self.input_dir.get().strip()),
                on_progress=on_progress, on_log=on_log,
                should_stop=self._stop_flag.is_set,
            )
            self._msgq.put(("done", summary))
        except Exception:
            self._msgq.put(("error", traceback.format_exc()))

    def _stop(self) -> None:
        if self._worker and self._worker.is_alive():
            self._stop_flag.set()
            self.status_var.set("正在停止…")
            self._log("warn", "已请求停止，当前文件处理完后结束。")

    def _poll_queue(self) -> None:
        try:
            while True:
                kind, payload = self._msgq.get_nowait()
                if kind == "progress":
                    name, done, total, status = payload
                    self.progress_var.set((done / total * 100.0) if total else 0)
                    self.status_var.set(f"[{done}/{total}] {name}  {status}")
                    self._update_row(name, status)
                elif kind == "log":
                    level, text = payload
                    self._log(level, text)
                elif kind == "done":
                    self._on_done(payload)
                elif kind == "error":
                    self._log("error", payload)
                    self.status_var.set("转换出错")
                    self.start_btn.configure(state="normal")
                    self.stop_btn.configure(state="disabled")
        except queue.Empty:
            pass
        self.after(120, self._poll_queue)

    def _update_row(self, name: str, status: str) -> None:
        iid = self._rows.get(name)
        if iid is None:
            iid = self.tree.insert("", "end", values=(name, status, "", "", ""))
            self._rows[name] = iid
        values = list(self.tree.item(iid, "values"))
        values[1] = status
        self.tree.item(iid, values=values)
        tag = {"完成": "ok", "失败": "fail", "跳过": "skip"}.get(status)
        if tag:
            self.tree.item(iid, tags=(tag,))

    def _on_done(self, summary) -> None:
        self.start_btn.configure(state="normal")
        self.stop_btn.configure(state="disabled")
        self.progress_var.set(100.0)
        for r in summary.results:
            iid = self._rows.get(r.source.name)
            if iid is None:
                iid = self.tree.insert("", "end", values=(r.source.name, r.status, "", "", ""))
                self._rows[r.source.name] = iid
            values = [r.source.name, r.status,
                      f"{r.width}×{r.height}" if r.width else "",
                      f"{r.bytes_out/1024/1024:.2f} MB" if r.bytes_out else "",
                      f"{r.elapsed:.2f}s"]
            self.tree.item(iid, values=values)
            tag = {"完成": "ok", "失败": "fail", "跳过": "skip"}.get(r.status)
            self.tree.item(iid, tags=(tag,) if tag else ())
        self.status_var.set(
            f"完成：成功 {summary.succeeded}，跳过 {summary.skipped}，失败 {summary.failed}，"
            f"耗时 {summary.elapsed:.1f} 秒，输出 {summary.total_mb:.1f} MB")
        self._log("info", self.status_var.get())
        self._save_cfg()
        messagebox.showinfo("转换完成", self.status_var.get())

    def _save_cfg(self) -> None:
        cfg = {
            "input_dir": self.input_dir.get().strip(),
            "output_dir": self.output_dir.get().strip(),
            "mode": self.mode.get(),
            "quality": int(self.quality.get()),
            "wb": self.wb.get(),
            "color_space": self.color_space.get(),
            "keep_exif": self.keep_exif.get(),
            "match_size": self.match_size.get(),
            "auto_bright": self.auto_bright.get(),
            "overwrite": self.overwrite.get(),
            "recursive": self.recursive.get(),
            "keep_struct": self.keep_struct.get(),
        }
        save_config(cfg)

    def _on_close(self) -> None:
        if self._worker and self._worker.is_alive():
            if not messagebox.askyesno("退出", "转换仍在进行，确定退出吗？"):
                return
            self._stop_flag.set()
        self._save_cfg()
        self.master.destroy()


def main() -> int:
    root = tk.Tk()
    style = ttk.Style()
    try:
        if "vista" in style.theme_names():
            style.theme_use("vista")
    except Exception:
        pass
    try:
        style.configure(".", font=("Microsoft YaHei UI", 9))
    except Exception:
        pass
    app = Nef2JpgApp(root)
    app.pack(fill="both", expand=True)
    root.mainloop()
    return 0
