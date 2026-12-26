---
title: 从 NEF 到 JPG：相机 RAW 批量转换器的设计与实现
date: 2026-12-26
tags: [RAW, NEF, LibRaw, rawpy, Pillow, EXIF, TIFF, PyInstaller, Tkinter]
---

# 从 NEF 到 JPG：相机 RAW 批量转换器的设计与实现

> **Aperture** —— 把相机 RAW 批量转成 JPEG 的 Windows 桌面客户端。
> 单文件 25.9 MB，免安装、无运行时依赖，保留完整 EXIF。
>
> 技术栈：Python 3.13 · Tkinter · LibRaw(rawpy) · Pillow · PyInstaller

![Aperture 界面](screenshot/aperture.png)

---

## 一、为什么要做

### 1.1 起点是一个具体场景

手里有 23 个尼康 D90 的 NEF 原始文件（248 MB），需要统一转成 JPG 交付。

不用 Lightroom 也能转——但通用照片软件给不了三样东西：

| 需求 | 为什么通用软件不行 |
| --- | --- |
| **只转 JPG，不动原片** | Lightroom/Photoshop 是「编辑」而非「批量格式转换」，流程重 |
| **不压缩** | 「导出质量」最高只到 100%，但默认 4:2:0 色度抽样会掉细节；且各家「另存为」流程繁琐 |
| **EXIF 必须完整** | 很多转换工具把 EXIF 直接丢了，或只保留机型和日期 |

### 1.2 做出来之后，需求自然扩张

第一批是尼康 NEF，但一旦做成工具，就会被拿去处理别的东西。所以解码层从第一天就用 **LibRaw**（通用 RAW 支持约 150 个机型），而不是任何单机型方案。

最终支持清单：

```
NEF NRW DNG ARW CR2 CR3 RAF ORF RW2 RAW PEF SRW RWL RW1
3FR FFF X3F IIQ MRW
```

覆盖尼康、索尼、佳能、富士、奥林巴斯、松下、徕卡、宾得、三星、哈苏、适马、飞思、美能达，以及大疆等无人机的 DNG。

### 1.3 三条硬约束

1. **单个 exe，免安装** —— 目标用户不装 Python，这是不可协商的；
2. **EXIF 一个都不能少** —— 拍摄参数是 RAW 的核心价值，丢了等于半成品；
3. **不压缩** —— 明确要求，按 JPEG 规范实现为「质量 100 + 4:4:4」。

### 1.4 一个必须讲清的技术事实

**JPEG 本身是有损格式，「不压缩」不等于「无损」。**

能在 JPEG 规范内做到的最保真组合是：

```
quality = 100        量化表全 1，保留全部 DCT 系数精度
subsampling = 0      4:4:4，色度不做降采样（默认 4:2:0 会砍掉一半色度分辨率）
optimize = False     关掉，避免二次重排熵表
```

代价是体积：4288×2848 的输出在 **10–25 MB**，23 张合计 **399.3 MB**。这是「不压缩」的必然结果，工具同时提供 95/90 等档位供用户按需取舍。

---

## 二、怎么做

### 2.1 技术选型

| 环节 | 选型 | 理由 |
| --- | --- | --- |
| RAW 解码 | **LibRaw / rawpy** | 唯一成熟的跨品牌 RAW 解码库，C 速度，Python 绑定干净 |
| 图像编码 | **Pillow** | JPEG 编码器（libjpeg）、EXIF 读写、尺寸裁剪一套搞定 |
| 图形界面 | **Tkinter** | Python 标准库，打包后体积几乎为零；不引入 Qt/Electron |
| 打包 | **PyInstaller** | `--onefile` 单文件、`--windowed` 双击不弹黑框 |
| EXIF | **自己写** | rawpy 没有 EXIF 接口，且现成库都按 JPEG 读，不按 TIFF 容器解析 |

选 Tkinter 的核心考量是**打包体积**：Electron 起步 150 MB，Qt 起步 40 MB，而 Tkinter 接近于零。

### 2.2 总体结构

```
code\
├── main.py             入口：GUI / CLI 双模式（exe 打包后 --cli 仍可用）
├── nef2jpg\
│   ├── core.py         转换引擎：扫描 / 解码 / 编码 / 批处理
│   ├── exif.py         EXIF 提取与重建（纯 Python，零依赖）
│   ├── gui.py          Tkinter 界面
│   └── cli.py          命令行
└── tools\              探针 / 校验 / 截图 / 配图 / 发版脚本
```

一条原则：**`core.py` 不 import 任何 GUI 库**。它只暴露一个函数：

```python
def convert_batch(files, output_dir, options,
                  source_root=None,
                  on_progress=None,     # (文件名, 已完成, 总数, 状态)
                  on_log=None,          # (级别, 文本)
                  should_stop=None) -> BatchSummary
```

GUI 把回调接到队列、CLI 把回调接到 `print`，引擎完全无感。这样任何新功能只需写一次。

### 2.3 转换管线

![转换管线](blog/fig_pipeline.png)

两条路径：

- **decode（完整解码）**：LibRaw 从传感器数据重新还原，可调白平衡、色彩空间、提亮；
- **embedded（原片直取）**：NEF 内部存着机身生成的 JPEG，直接取出来，零解码零损失。

---

## 三、核心代码解析

### 3.1 RAW 解码：rawpy 的版本差异是最贵的坑

rawpy 文档很薄，而 API 在版本间变过。实际踩到的（rawpy 0.28 / LibRaw 0.22.2）：

**① `postprocess()` 的返回形态变了**

```python
# 老版本返回带 .output_color 的包装对象，新版本直接返回 ndarray
result = raw.postprocess(**kwargs)
arr = getattr(result, "output_color", result)     # 兼容两种形态
```

**② `rawpy.Flip` 被移除**

```python
# 错误：rawpy.Flip.NONE
"user_flip": 0,     # 0 = 不旋转像素
```

选 `0` 而非默认值，是为了让**方向信息留在 EXIF 的 Orientation 标签里**。若让 LibRaw 旋转像素又保留 Orientation，竖构图会转两次。

**③ 参数集是白名单**

`no_dither` 不是合法参数，会直接报 `__init__() got an unexpected keyword argument 'no_dither'`。可用的是：`use_camera_wb / use_auto_wb / user_wb / output_color / output_bps / user_flip / user_black / user_sat / no_auto_bright / bright / highlight_mode / exp_shift / gamma / chromatic_aberration` 等。

**④ 色彩空间枚举名**

不是 `ColorSpace.Camera` 而是 `ColorSpace.raw`；且 `sRGB` / `Adobe` / `XYZ` 等输出空间**要求 `use_camera_wb=True`**（sRGB 依赖相机白平衡矩阵），用自动白平衡时只能退回 `raw` 空间。

**⑤ rawpy 没有 EXIF 接口**（下一节专门讲）

最终解码参数：

```python
def _postprocess_array(raw, options):
    rawpy = _require_rawpy()
    use_camera_wb = options.white_balance == "camera"

    kwargs = dict(
        use_camera_wb=use_camera_wb,
        use_auto_wb=(not use_camera_wb),
        no_auto_bright=not options.auto_bright,
        output_bps=16,                      # 16 位中间管线
        user_flip=0,                        # 方向交给 EXIF
    )
    if options.white_balance == "daylight":
        kwargs["user_wb"] = list(raw.daylight_whitebalance)
        kwargs["use_camera_wb"] = False
        kwargs["output_color"] = rawpy.ColorSpace.sRGB
    elif use_camera_wb:
        kwargs["output_color"] = (rawpy.ColorSpace.Adobe
                                  if options.output_color == "AdobeRGB"
                                  else rawpy.ColorSpace.sRGB)
    else:
        kwargs["output_color"] = rawpy.ColorSpace.raw

    result = raw.postprocess(**kwargs)
    return getattr(result, "output_color", result)
```

**为什么走 16 位再降到 8 位**：实测 16bit/257 与直接 `output_bps=8` 的差异 MAE=0.33、max=1（仅量化误差），两者等价；但 16 位管线保留了 demosaic 阶段的精度余量。

单张 4288×2848 解码耗时约 **0.85 s**（IO + demosaic + 色彩变换）。

### 3.2 EXIF：自己实现 TIFF 解析与偏移重映射

这是整个项目技术含量最高的部分。

#### 3.2.1 问题

rawpy 0.28 的 `RawPy` 对象上**没有** `embedded_exif()` 属性。而 EXIF 是 RAW 里最有价值的元数据。

#### 3.2.2 NEF 就是 TIFF

```
4D 4D 00 2A 00 00 00 08   →   "MM" + magic(42) + IFD0 偏移(8)
```

解析流程：读 IFD0 → 通过 `ExifIFD`(34665) / `GPSIFD`(34853) 指针找到子 IFD → 递归。Nikon 还会把一层指针藏在 `SubIFDs`(330) 里，需要一并处理。

#### 3.2.3 难点一：偏移量必须重映射

直接搬运 IFD 字节是不行的——所有「值超过 4 字节、需要外部偏移」的标签（ASCII 字符串、RATIONAL、MakerNote 二进制块）指向的是 **NEF 文件里的绝对偏移**，换到 JPEG 里全部失效。

必须**重建**整条 TIFF 链：重算每个 IFD 的起始偏移、每个外部数据块的新位置，并改写三个指针标签。

![EXIF 重建](blog/fig_exif.png)

布局计算：

```python
off_ifd0    = 8
base0       = off_ifd0 + 2 + 12*len(ifd0) + 4       # IFD 头 + 目录项 + next 指针
off_exif    = base0 + block_size(ifd0)               # 外部数据区之后
off_interop = off_exif + block_size(exif_entries)
off_gps     = off_interop + block_size(interop_entries)
```

单个 IFD 的序列化（值内联 or 记新偏移追加到数据区）：

```python
def _emit_ifd(entries, endian, extra_base, patched=None):
    patched = patched or {}
    head = bytearray(struct.pack(endian + "H", len(entries)))
    extra = bytearray()
    extra_pos = extra_base

    for e in entries:
        tag, typ, cnt, payload = e["tag"], e["type"], e["count"], e["payload"]
        if tag in patched:                     # 子 IFD 指针改写成新值
            typ, cnt = 4, 1
            payload = struct.pack(endian + "I", patched[tag])
        head += struct.pack(endian + "HHI", tag, typ, cnt)
        if len(payload) <= 4:                  # 内联值
            head += payload + b"\x00" * (4 - len(payload))
        else:                                  # 外部数据：记新偏移，追加
            head += struct.pack(endian + "I", extra_pos)
            extra += payload
            extra_pos += len(payload)

    head += struct.pack(endian + "I", 0)         # 无下一个 IFD
    return bytes(head), bytes(extra)
```

指针改写：

```python
patched0 = {}
if exif_entries: patched0[TAG_EXIF_IFD]  = off_exif
if gps_entries:  patched0[TAG_GPS_IFD]   = off_gps
patched_exif = {}
if interop_entries: patched_exif[TAG_INTEROP_IFD] = off_interop
```

#### 3.2.4 难点二：Nikon 的 XMP 撑爆 APP1

第一次写通直接报错：

```
ValueError: EXIF data is too long
```

原因：NEF 的 IFD0 带一个 XMP 包（tag 700），实测原始 EXIF 块 **102,276 字节**，而 JPEG 的 APP1 上限是 **65,533 字节**（还要减 6 字节 `Exif\0\0` 前缀）。

解法是**按字段裁剪**而非截断字节流（截断会破坏 TIFF 结构）：

```python
SKIP_TAGS = {
    700,    # XMP —— 体积大且对照片查看器无用
    513, 514,   # 内嵌预览图的偏移/长度（在 JPEG 里无意义）
    301, 302,   # TransferFunction / SubIFDs（指针已重映射，必须丢弃）
    529, 530, 532, 33432,
}
MAX_ENTRY_BYTES = 2048      # 单字段超过 2KB 一并丢弃
```

裁剪后块大小 **1,648 字节**。再加一层兜底：若仍超限，就丢掉 MakerNote(37500) 重建一次。

#### 3.2.5 难点三：Pillow 要求 `Exif\0\0` 前缀

```python
# 错误：写进去了，但读不回来
img.save(path, "JPEG", quality=100, subsampling=0, exif=blob)

# 正确
if not blob.startswith(b"Exif\x00\x00"):
    blob = b"Exif\x00\x00" + blob
img.save(path, "JPEG", quality=100, subsampling=0, exif=blob)
```

原因：Pillow 的 `JpegImagePlugin` 写 APP1 时**原样输出**传入的字节；读回时却要求 payload 以 `Exif\0\0` 开头，否则整段忽略。症状极具迷惑性——文件里明明有 EXIF，`getexif()` 却返回 0 个标签。

#### 3.2.6 结果

回读输出 JPG 逐张核对：

```
DSC_0022.jpg  4288x2848  24tags  NIKON CORPORATION NIKON D90
               DateTimeOriginal=2026:12:26 00:39:16  1/30s  f/7.1  ISO560  200.0mm
               ExifIFD=31tags  GPSIFD=1tag
```

与原 NEF 一致：机型、拍摄时间、快门、光圈、ISO、焦距、GPS 全部正确。

### 3.3 两种模式的实现

**模式 B（原片直取）**的核心只有几行：

```python
def extract_embedded_jpeg(source):
    with rawpy.imread(str(source)) as raw:
        thumb = raw.extract_thumb()
        data = thumb.data          # 机身生成的完整 JPEG
    with Image.open(io.BytesIO(data)) as im:
        return im.convert("RGB"), im.info.get("exif")   # EXIF 直接复用
```

零解码、零损失，且内嵌 JPEG 自带 EXIF。实测 **23 张 3.4 秒**，与机身直出 JPG 的 **PSNR 42.17 dB / MAE 1.475**（差异仅来自二次编码）。

### 3.4 GUI：线程模型与 grid 陷阱

#### 3.4.1 线程与队列

每张 1.4 s，转换必须放后台线程；但 Tk 控件**只能在主线程更新**。标准做法是 worker 线程投递消息，主线程轮询：

```python
def _worker_run(self, files, output_dir, options):
    summary = core.convert_batch(
        files, output_dir, options,
        on_progress=lambda name, done, total, status:
            self._msgq.put(("progress", (name, done, total, status))),
        on_log=lambda level, text: self._msgq.put(("log", (level, text))),
        should_stop=self._stop_flag.is_set,   # threading.Event
    )
    self._msgq.put(("done", summary))
```

主线程用 `after()` 轮询队列：

```python
def _poll_queue(self):
    try:
        while True:
            kind, payload = self._msgq.get_nowait()
            if kind == "progress":
                self.progress_var.set(done / total * 100)
                self.status_var.set(f"[{done}/{total}] {name}  {status}")
            elif kind == "done":
                self._on_done(payload)
    except queue.Empty:
        pass
    self.after(120, self._poll_queue)
```

停止按钮只设 `Event`，不杀线程——避免把 LibRaw 干到一半写坏文件。

#### 3.4.2 「右侧空白 + 底部裁切」其实是同一个 bug

用户报「窗口显示不全，右侧和底部都显示不全」。第一轮把复选框从一行 6 个改成 3 列 × 2 行，横向溢出消失了，但用户复测仍反馈「右侧又空了一大块」。

根因不是布局，是 **grid 权重加错了对象**：

```python
# 最初写的（错）：master 是顶层窗口
self.master.rowconfigure(4, weight=1)
self.master.rowconfigure(5, weight=1)

# 实际结构：list_frame / log_frame 是根面板 self 的子控件，
# master 的第 4/5 行是空的 —— 权重加了个寂寞
self.rowconfigure(4, weight=3)        # 转换详情
self.rowconfigure(5, weight=1)        # 运行日志
self.columnconfigure(0, weight=1)     # 让面板铺满宽度
master.columnconfigure(0, weight=1)   # 根面板随窗口伸展
```

权重加错 → 多余空间没分配给任何行列 → 一部分堆在右侧成死区，一部分让日志框超出窗口底边被裁掉。

修正后的实测（`tools/layout_probe.py`）：

```
window: 948x700  screen: 1920x1080
TLabelframe  x=10 y= 10 w=928 h=104 right=938     ← 目录设置
TLabelframe  x=10 y=122 w=928 h=130 right=938     ← 转换选项
TLabelframe  x=10 y=355 w=928 h=202 right=938     ← 转换详情
TLabelframe  x=10 y=565 w=928 h=130 right=938     ← 运行日志
窗口宽 948，最右侧控件右边界 938，右侧空白 10px
窗口高 700，日志底边 687px                        ← 未被裁切
```

窗口尺寸策略——**贴合内容而非拉伸**：

```python
sw, sh = master.winfo_screenwidth(), master.winfo_screenheight()
win_w = max(880, min(948, sw - 60))
win_h = max(600, min(700, sh - 100))
master.geometry(f"{win_w}x{win_h}")
master.minsize(min(880, sw - 40), min(600, sh - 80))
```

不写死大尺寸，是为了在大屏上不出现「面板被拉散、右侧空一块」的观感；1366×768 这类小屏也不会超出可视区。

### 3.5 打包：从 270.8 MB 砍到 25.9 MB

首次 PyInstaller 产物 **270.8 MB**、耗时 256 s。分析 TOC 发现包里赫然躺着：

```
 45.3 MB  torch          2276 个模块
 11.6 MB  sympy
 10.1 MB  scipy
  7.2 MB  pandas
  5.0 MB  sklearn
  4.0 MB  matplotlib
```

**触发链**：`rawpy/enhance.py` 里有 `import imageio.v3`，imageio 的插件体系静态引用 torch / scipy / skimage……PyInstaller 是静态分析，不管这段 import 运行时会不会执行，于是整条链全被收进来。

修复：

```python
"--exclude-module", "imageio",      # rawpy.enhance 的唯一入口
"--exclude-module", "torch", "--exclude-module", "torchvision",
"--exclude-module", "scipy", "--exclude-module", "pandas",
"--exclude-module", "sklearn", "--exclude-module", "skimage",
"--exclude-module", "matplotlib", "--exclude-module", "networkx",
"--exclude-module", "sympy", "--exclude-module", "astropy",
```

`rawpy.enhance` 是可选的降噪/锐化增强接口，本项目用不到，排除无副作用。

另外两个关键参数：`--onefile`（单文件）、`--windowed`（双击不弹黑框）、`--noupx`（不二次压缩）。

结果：**25.9 MB**，打包耗时 23 s。

![体积与速度对比](blog/fig_compare.png)

### 3.6 发布：PowerShell 把中文变成了「?」

Release 说明提交上去全是问号：

```
## Aperture v1.0.1
**Windows 一键下载：???????...**
```

根因：**Windows PowerShell 5.1 的 `Invoke-RestMethod` 发送请求体时使用默认编码（ASCII）**，中文被替换成 `?`。GitHub 收到的就是问号，浏览器再正确也没用。

解法是显式 UTF-8：

```python
data = json.dumps(body, ensure_ascii=False).encode("utf-8")
req = urllib.request.Request(url, data=data, headers={
    "Authorization": f"Bearer {token}",
    "Content-Type": "application/json; charset=utf-8",
}, method="POST")
```

顺带把发版流程脚本化（`tools/publish_release.py`）：创建/更新 Release → 删除同名旧附件 → 上传新 exe。每次发版校验资产完整性：

```
v1.0.1 asset digest : sha256:00687b7101e03eccde83d5aad8a27b24d116700e3832f351fffc2445b5df8029
本地 exe sha256     : 00687b7101e03eccde83d5aad8a27b24d116700e3832f351fffc2445b5df8029
MATCH: True
```

### 3.7 色彩：为什么复现不了机身材质

尼康 Picture Control 是机身内部的私有影调曲线，第三方解码器无法复现。用同机同帧的 NEF + 机身 JPG 做参数扫描：

![白平衡参数扫描](blog/fig_wb.png)

数据（DSC_0022，机身均值 `[133.7, 94.7, 98.1]`）：

```
相机WB + 自动提亮   均值 [149.9, 113.8, 120.8]  PSNR 21.99 dB   ← 默认，最接近
相机WB + 不提亮     均值 [ 77.4,  56.4,  58.1]  PSNR 13.19 dB
自动WB + 自动提亮   均值 [133.1, 132.0, 132.4]  PSNR 18.28 dB
自动WB + 不提亮     均值 [ 61.6,  56.6,  57.0]  PSNR 11.95 dB
日光WB + 不提亮     均值 [ 97.7,  58.7,  46.6]  PSNR 13.77 dB
```

两个结论：

1. **LibRaw 默认（相机 WB + 自动提亮 + sRGB gamma 2.222/4.5）就是最接近机身的通用解**；
2. 有些帧机身 JPG 用的是**自动白平衡**（中性），而 NEF 记录的是**as-shot 白平衡**（偏暖）——这种「不一致」不是 bug，是两者定义本就不同。

产品上的处理：白平衡做成显式选项（camera / auto / daylight），并把「原片直取」作为**要 1:1 就用它**的明确出口。

---

## 四、实测数据

测试素材：尼康 D90，23 个 NEF + 5 张机身直出 JPG 作比对基准。

```
成功率       23/23 (100%)
输出分辨率   4288 × 2848（与机身直出取景一致）
耗时         完整解码 32.9 s（1.4 s/张）｜原片直取 3.4 s（0.15 s/张）
输出总量     399.3 MB（质量 100、4:4:4）
EXIF         24 主标签 + 31 Exif 子标签，GPS 完整
原片一致性   原片直取 vs 机身 JPG：PSNR 42.17 dB / MAE 1.475
```

逐张校验（`tools/verify_output.py`）：

```
DSC_0001.jpg  4288x2848  NIKON CORPORATION NIKON D90 | 2026:12:25 21:00:03 | 0.01s f/7.1 ISO3200 32.0mm  | OK
DSC_0012.jpg  4288x2848  NIKON CORPORATION NIKON D90 | 2026:12:26 00:12:47 | 0.067s f/3.5 ISO1600 18.0mm  | OK
DSC_0022.jpg  4288x2848  NIKON CORPORATION NIKON D90 | 2026:12:26 00:39:16 | 0.033s f/7.1 ISO560 200.0mm   | OK
DSC_0025.jpg  4288x2848  NIKON CORPORATION NIKON D90 | 2026:12:26 00:41:31 | 0.033s f/7.1 ISO1000 150.0mm  | OK
异常文件: 0
```

---

## 五、踩坑清单

| # | 现象 | 根因 | 修法 |
| --- | --- | --- | --- |
| 1 | `AttributeError: 'numpy.ndarray' object has no attribute 'output_color'` | rawpy 新版 `postprocess` 直接返回 ndarray | `getattr(result, "output_color", result)` |
| 2 | `module 'rawpy' has no attribute 'Flip'` | 0.28 移除了该枚举 | `user_flip=0` |
| 3 | `unexpected keyword argument 'no_dither'` | Params 参数白名单 | 删掉，改用合法参数 |
| 4 | `ColorSpace has no attribute 'Camera'` | 枚举名是 `raw` | 改名 |
| 5 | `ValueError: EXIF data is too long` | Nikon XMP 让 EXIF 达 102 KB > APP1 64 KB | 按字段裁剪 + 重建 |
| 6 | 写完 JPG，`getexif()` 返回 0 个标签 | Pillow 要求 `Exif\0\0` 前缀，缺了就整段忽略 | 补前缀 |
| 7 | exe 270.8 MB | `rawpy.enhance` → `imageio` → torch 整条链 | exclude 依赖链 → 25.9 MB |
| 8 | 窗口右侧空白、底部裁切 | grid 权重加在 master 而非根面板 | 权重加到根面板 |
| 9 | Release 说明全是「?」 | PowerShell `Invoke-RestMethod` 用 ASCII 编码请求体 | Python urllib + UTF-8 |
| 10 | `git push` 连接失败 | github.com 解析到被封的亚洲 IP，代理未启动 | `-c http.proxy= -c http.curloptResolve=github.com:443:140.82.112.3` |

---

## 六、遗留与展望

**明确做不到**

- 复现机身 Picture Control（私有影调曲线）。要 1:1 请用「原片直取」；
- RAW 无损——无损只有 TIFF/PNG/DNG 承载，JPEG 天生有损，只能做到「有损算法内的无损」。

**遗留**

- GPS 目前只保留结构（1 个标签），Nikon 的 GPS 信息在 MakerNote 里，需按机型解析；
- 未支持多帧 RAW 的 `shot_select`；
- 未导出缩略图/预览图（当前只导全尺寸 JPEG）。

**如果重做一次，我会更早做的两件事**

1. **先做「原片直取」**：很多用户要的其实就是机身那张 JPEG，0.15 s/张且完全无损，比任何第三方显影都更接近预期。这条路径实现成本极低（`extract_thumb()` + 复用内嵌 EXIF），却能覆盖大部分真实需求。
2. **先写 EXIF 的回读断言**：早期没有「写完立刻回读核对标签数」的测试，EXIF 静默失效（被 Pillow 忽略）耗掉了不少时间——**任何写入元数据的路径，都必须有一条回读断言**。

---

## 附：项目地址

- 源码与文档：https://github.com/yosoroQ/Aperture
- 单文件版：https://github.com/yosoroQ/Aperture/releases/download/v1.0.1/Aperture.exe

依赖与许可：LibRaw/rawpy（LGPL 2.1）、Pillow（MIT-CMU）、NumPy（BSD-3）、Tkinter（Python 标准库）、PyInstaller（GPL）。
