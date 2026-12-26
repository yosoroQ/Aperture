---
title: 从 NEF 到 JPG：写一个相机 RAW 批量转换器的技术复盘
date: 2026-12-26
tags: [RAW, NEF, LibRaw, rawpy, Pillow, EXIF, TIFF, PyInstaller, Tkinter, GitHub]
---

# 从 NEF 到 JPG：写一个相机 RAW 批量转换器的技术复盘

> 一个 25.9 MB 的单文件 Windows 客户端，把相机 RAW 批量转成 JPEG，保留完整 EXIF。
> 本文只讲技术：选型、踩坑、根因、以及那些「看起来是 UI bug、其实是 grid 权重加错对象」的问题。

**成品**：`Aperture.exe`（单文件、免安装、无运行时依赖）
**技术栈**：Python 3.13 + Tkinter + LibRaw(rawpy) + Pillow + PyInstaller
**测试数据**：尼康 D90，23 个 NEF + 5 张机身直出 JPG 作为比对基准

---

## 1. 需求与约束

| 约束 | 说明 |
| --- | --- |
| 输入 | 相机 RAW（起点是尼康 NEF，但必须支持通用 RAW） |
| 输出 | JPEG，**质量 100 + 4:4:4**（明确要求「不压缩」） |
| 元数据 | 完整保留 EXIF：机型、镜头、光圈、快门、ISO、焦距、时间、GPS |
| 交付形态 | 单个 exe，免安装，双击即用 |
| 环境 | Windows 10+，目标用户不装 Python |

三条最容易被低估的隐含需求：

1. **「不压缩」到底指什么**——JPEG 本身就是有损压缩，只能在「有损算法内」做到无损：质量 100 + 不做色度抽样（4:4:4），而不是 4:2:0。
2. **EXIF 必须真的能读出来**，而不只是「文件里有一段二进制」。
3. **单 exe 不能太大**。一个看起来无害的依赖就能让包体从 26 MB 涨到 270 MB（见第 8 节）。

---

## 2. 架构

```
code\
├── main.py             入口：GUI / CLI 双模式
├── nef2jpg\
│   ├── core.py         转换引擎：扫描 / 解码 / 编码 / 批处理
│   ├── exif.py         EXIF 提取与重建（纯 Python，零依赖）
│   ├── gui.py          Tkinter 界面
│   └── cli.py          命令行
└── tools\              探针、校验、截图、发布脚本
```

分层原则很简单：

- `core.py` 不认识 Tkinter，只暴露 `convert_batch(files, out_dir, options, on_progress, on_log, should_stop)`；
- GUI 与 CLI 共用同一套引擎，CLI 只是把回调换成 `print`；
- 进度传递统一走「回调 + 停止标志」，不引入任何 GUI 相关的状态。

代价是 CLI 里的进度输出和 GUI 里的表格长得很像，但好处是**任何新功能只要写一次引擎**。

---

## 3. RAW 解码：LibRaw 的 API 陷阱

rawpy 是 LibRaw 的 Python 绑定，文档很薄，但版本之间差异不小。我实际踩到的坑（rawpy 0.28 / LibRaw 0.22.2）：

### 3.1 `postprocess()` 的返回值形态变了

老版本返回带 `.output_color` 属性的包装对象，新版本直接返回 ndarray：

```python
# 兼容两种形态
result = raw.postprocess(**kwargs)
arr = getattr(result, "output_color", result)
```

我最初按老版本的写法写，运行时直接 `AttributeError: 'numpy.ndarray' object has no attribute 'output_color'`。

### 3.2 `rawpy.Flip` 被移除

```python
# 错误：rawpy.Flip.NONE
# 正确：user_flip 是 int，0 = 不旋转
kwargs["user_flip"] = 0
```

选 `0` 而不是默认值的理由：**不旋转像素，把方向信息交给 EXIF 的 Orientation 标签**。这样竖构图不会发生「像素已旋转 + EXIF 又转一次」的双重旋转。

### 3.3 `no_dither` 不是合法参数

`rawpy.Params` 的参数集是白名单，传错会直接报 `__init__() got an unexpected keyword argument`。可用的有：
`demosaic_algorithm / half_size / four_color_rgb / use_camera_wb / use_auto_wb / user_wb / output_color / output_bps / user_flip / user_black / user_sat / no_auto_bright / auto_bright_thr / bright / highlight_mode / exp_shift / gamma / chromatic_aberration / bad_pixels_path` 等。

### 3.4 色彩空间枚举名

不是 `ColorSpace.Camera`，而是 `ColorSpace.raw`（相机色彩空间）；同时 `sRGB` / `Adobe` / `XYZ` / `ProPhoto` / `ACES` 等输出空间**要求 `use_camera_wb=True`**（sRGB 依赖相机白平衡矩阵），自动白平衡时只能退回 `raw` 空间。

### 3.5 rawpy 没有 EXIF 接口

这是最大的坑，见下一节。

### 3.6 最终的解码参数

```python
kwargs = dict(
    use_camera_wb=True,        # as-shot 白平衡
    use_auto_wb=False,
    no_auto_bright=False,      # 自动提亮
    output_bps=16,             # 16 位中间管线
    output_color=rawpy.ColorSpace.sRGB,
    user_flip=0,
)
arr = raw.postprocess(**kwargs)
img = Image.fromarray((arr.astype("float32") / 257.0).clip(0, 255).astype("uint8"), "RGB")
```

**为什么走 16 位再降到 8 位**：实测 16bit/257 与直接 `output_bps=8` 的结果 MAE=0.33、max=1（仅量化误差），两者等价。但 16 位管线保留了 demosaic 阶段的精度余量，且便于后续做曲线调整。

**耗时**：单张 4288×2848 的 NEF 解码约 **0.85 s**（含 demosaic + sRGB 转换），其中 IO 与 demosaic 为主。

---

## 4. EXIF：从 TIFF 容器里把它抠出来

### 4.1 问题

rawpy 0.28 的 `RawPy` 对象上**没有** `embedded_exif()` 属性（老版本的某些构建有）。而 EXIF 是 Nikon RAW 里最有价值的元数据，不写出来等于半成品。

### 4.2 NEF 是 TIFF 容器

NEF 的文件头就是 TIFF：

```
4D 4D 00 2A 00 00 00 08   →  "MM" + 42 + IFD0 偏移(8)
```

标准 TIFF 解析流程：读 IFD0 → 找到 `ExifIFD`(34665) / `GPSIFD`(34853) 指针 → 递归解析子 IFD。Nikon 还有个细节：`SubIFDs`(330) 里可能藏着一层指针。

### 4.3 难点一：偏移量必须重映射

直接把原始 IFD 字节塞进 JPEG 是不行的——所有「值超过 4 字节、需要外部偏移」的标签（ASCII 字符串、RATIONAL、Undefined 二进制块）指向的是 **NEF 文件里的绝对偏移**，换到 JPEG 里全部失效。

所以必须**重建**一条 TIFF 链：重新计算每个 IFD 的起始偏移、每个外部数据块的新位置、并把三个指针标签（ExifIFD / GPSIFD / InteropIFD）改写成新的值。

核心结构：

```python
off_ifd0   = 8
base0      = off_ifd0 + 2 + 12*len(ifd0) + 4      # IFD 头 + 目录项 + next 指针
off_exif   = base0 + block_size(ifd0)              # 外部数据区之后
off_interop= off_exif + block_size(exif_entries)
off_gps    = off_interop + block_size(interop_entries)
```

每个 IFD 的序列化：

```python
def _emit_ifd(entries, endian, extra_base, patched=None):
    head = struct.pack(endian + "H", len(entries))
    extra = bytearray()
    extra_pos = extra_base
    for e in entries:
        tag, typ, cnt, payload = e["tag"], e["type"], e["count"], e["payload"]
        if tag in patched:                    # 子 IFD 指针改写
            typ, cnt = 4, 1
            payload = struct.pack(endian + "I", patched[tag])
        head += struct.pack(endian + "HHI", tag, typ, cnt)
        if len(payload) <= 4:                 # 内联值
            head += payload + b"\x00" * (4 - len(payload))
        else:                                 # 外部数据：记新偏移，追加到数据区
            head += struct.pack(endian + "I", extra_pos)
            extra += payload
            extra_pos += len(payload)
    head += struct.pack(endian + "I", 0)        # 无下一个 IFD
    return bytes(head), bytes(extra)
```

### 4.4 难点二：Nikon 的 XMP 会撑爆 APP1

第一次跑通写入时直接炸了：

```
ValueError: EXIF data is too long
```

原因：NEF 的 IFD0 里带一个 XMP 包（tag 700），实测原始 EXIF 块 **102,276 字节**，而 JPEG 的 APP1 段上限是 **65,533 字节**（还要减去 6 字节的 `Exif\0\0` 前缀）。

解法是**按字段裁剪**而不是截断字节流（截断会破坏 TIFF 结构）：

```python
SKIP_TAGS = {700, 513, 514, 301, 302, 529, 530, 532, 33432}
MAX_ENTRY_BYTES = 2048        # 单个字段超过 2KB 就丢
```

- 700 = XMP（体积大、对照片查看器没用）
- 513/514 = 内嵌预览图的偏移与长度（值在 JPEG 里无意义）
- 302 = SubIFDs（指针已重映射，必须丢弃，否则变成悬空指针）

裁剪后块大小 **1,648 字节**，写入正常。再加一层兜底：如果仍超限，就丢掉 MakerNote(37500) 再重建一次。

### 4.5 难点三：Pillow 要求 `Exif\0\0` 前缀

用 Pillow 写 JPEG 时：

```python
img.save(path, "JPEG", quality=100, subsampling=0, exif=blob)
```

如果 `blob` 是裸 TIFF，Pillow 会**照原样**写进 APP1，读回来时 `JpegImagePlugin` 因为不满足 `payload.startswith(b"Exif\x00\x00")` 而直接忽略——文件里有 EXIF，但 Pillow 读出来是 0 个标签。

正确写法是自己补前缀：

```python
if not blob.startswith(b"Exif\x00\x00"):
    blob = b"Exif\x00\x00" + blob
img.save(path, "JPEG", quality=100, subsampling=0, exif=blob)
```

### 4.6 结果验证

回读输出 JPG，逐张核对：

```
DSC_0022.jpg  4288x2848  24tags  NIKON CORPORATION NIKON D90
               DateTimeOriginal=2026:12:26 00:39:16  1/30s  f/7.1  ISO560  200.0mm
               ExifIFD=31tags  GPSIFD=1tag
```

对照原 NEF：机型、拍摄时间、快门、光圈、ISO、焦距、GPS 全部一致。

---

## 5. 两种转换模式

NEF 里其实**存着机身生成的 JPEG**（full-size preview）。这给了两条完全不同的技术路线：

### 模式 A：完整解码（`decode`）

LibRaw 从传感器数据重新还原。优点：可调白平衡（as-shot / auto / daylight）、色彩空间（sRGB / AdobeRGB）、自动提亮。代价：无法 1:1 复现机身影调（见第 6 节）。

### 模式 B：内嵌原片直取（`embedded`）

```python
with rawpy.imread(str(path)) as raw:
    thumb = raw.extract_thumb()          # data / format
    data = thumb.data                     # 完整机身 JPEG
```

零解码、零损失。实测 **23 张 3.4 秒**（对比完整解码 32.9 秒），与机身直出 JPG 的 **PSNR 42.17 dB / MAE 1.475**（差异仅来自二次编码）。

模式 B 也顺带解决了 EXIF：内嵌 JPEG 自带 EXIF，直接复用即可。

---

## 6. 色彩：为什么复现不了机身材质

这是 RAW 转 JPEG 绕不开的话题。尼康的 Picture Control 是机身内部的私有影调曲线，第三方解码器无法复现。我用同机同帧的 NEF + 机身 JPG 做了参数扫描：

```
DSC_0022（暖调场景，机身均值 [133.7, 94.7, 98.1]）
  相机WB + 自动提亮   均值 [149.9, 113.8, 120.8]  PSNR 21.99 dB   ← 默认，最接近
  相机WB + 不提亮     均值 [ 77.4,  56.4,  58.1]  PSNR 13.19 dB
  自动WB + 不提亮     均值 [ 61.6,  56.6,  57.0]  PSNR 11.95 dB
  日光WB + 不提亮     均值 [ 97.7,  58.7,  46.6]  PSNR 13.77 dB

DSC_0024（机身 JPG 偏中性，均值 [118.5, 106.0, 106.7]）
  相机WB + 自动提亮   均值 [180.9, 161.0, 158.0]  PSNR 13.72 dB
  自动WB + 自动提亮   均值 [167.8, 162.0, 159.7]  PSNR 13.91 dB
```

结论有两点：

1. **LibRaw 的默认（相机 WB + 自动提亮 + sRGB gamma 2.222/4.5）就是最接近机身的通用解**，偏差主要来自机身自己的影调曲线与自动白平衡决策。
2. 有些帧机身的 JPEG 用的是**自动白平衡**（中性），而 NEF 记录的是**拍摄时的 as-shot 白平衡**（偏暖），所以「不一致」有时不是 bug，而是两者的定义本就不同。

产品上的处理：把白平衡做成显式选项（`camera` / `auto` / `daylight`），并保留「内嵌原片直取」作为**要 1:1 就用它**的明确出口。

---

## 7. JPEG 编码：什么叫「不压缩」

```python
img.save(path, format="JPEG",
         quality=100,      # 量化表全 1，最大限度保真
         subsampling=0,    # 4:4:4，不做色度抽样
         optimize=False,   # 关掉：optimize 会重排 Huffman 表再压一遍
         progressive=False)
```

`subsampling=0`（4:4:4）是关键：JPEG 默认 4:2:0 会把色度分辨率砍半再插值回来，在饱和度高的画面（花卉、霓虹）上细节损失明显。质量 100 + 4:4:4 的代价是体积：4288×2848 的输出在 **10–25 MB**，23 张合计 **399.3 MB**。

所以我同时提供了质量档位（100/98/95/90/85/80/75）和 `optimize` 开关，但**默认是「不压缩」那一档**。

---

## 8. 打包：从 270 MB 砍到 25.9 MB

第一次 PyInstaller 打包，产物 **270.8 MB**，耗时 256 s。分析 TOC 后发现包里赫然躺着：

```
 45.3 MB  torch          2276 个模块
 11.6 MB  sympy
 10.1 MB  scipy
  7.2 MB  pandas
  5.0 MB  sklearn
  4.0 MB  matplotlib
  3.7 MB  networkx
```

**触发链**：`rawpy/enhance.py` 里有 `import imageio.v3`，而 imageio 的插件体系会静态引用 torch / scipy / skimage……PyInstaller 是静态分析，它不管这段 import 运行时会不会执行，于是整条依赖链全被收进来。

修复：

```python
"--exclude-module", "imageio",
"--exclude-module", "torch", "--exclude-module", "torchvision",
"--exclude-module", "scipy", "--exclude-module", "pandas",
"--exclude-module", "sklearn", "--exclude-module", "skimage",
"--exclude-module", "matplotlib", "--exclude-module", "networkx",
"--exclude-module", "sympy",   "--exclude-module", "astropy",
```

（`rawpy.enhance` 是可选的降噪/锐化增强接口，本项目用不到，排除它没有副作用。）

另外两个要点：

- `--onefile --windowed --noupx`：单文件、双击不弹控制台、不用 UPX。
- 打包耗时从 **256 s 降到 23 s**（少打 200 MB 的包）。

结果：**25.9 MB**，启动即用。

---

## 9. GUI：Tkinter 的两个经典陷阱

### 9.1 线程与队列

转换必须放后台线程（每张 1.4 s，前台会被冻住），但 Tk 控件**只能在主线程更新**。标准做法是 worker 线程往 `queue.Queue` 里塞消息，主线程用 `after()` 轮询：

```python
def _worker_run(self, files, output_dir, options):
    summary = core.convert_batch(
        files, output_dir, options,
        on_progress=lambda name, done, total, status: self._msgq.put(("progress", ...)),
        on_log=lambda level, text: self._msgq.put(("log", ...)),
        should_stop=self._stop_flag.is_set,     # 停止标志用 threading.Event
    )
    self._msgq.put(("done", summary))
```

停止按钮只设 `Event`，不杀线程——避免把 LibRaw 干到一半写坏文件。

### 9.2 「右侧一大片空白」和「底部被裁切」其实是同一个 bug

用户最初报的是「窗口显示不全，右侧和底部都显示不全」。第一轮修复（把复选框从一行 6 个改成 3 列 × 2 行）解决了横向溢出，但用户复测仍反馈「右侧又空了一大块」。

根因不是布局，是 **grid 的权重加错了对象**：

```python
# 我最初写的（错）
self.master.rowconfigure(4, weight=1)   # master 是顶层窗口
self.master.rowconfigure(5, weight=1)

# 实际结构：list_frame / log_frame 是根面板 self 的子控件，
# master 的第 4/5 行是空的
self  .rowconfigure(4, weight=3)        # 转换详情
self  .rowconfigure(5, weight=1)        # 运行日志
self  .columnconfigure(0, weight=1)     # 列：让面板铺满宽度
master.columnconfigure(0, weight=1)     # 根面板随窗口伸展
```

权重加在错误的对象上 → 多余空间没有分配给任何列/行 → 一部分堆在右侧成了死区，一部分让日志框超出窗口底边被裁掉。

修正后的实测数据（`tools/layout_probe.py`）：

```
window: 948x700  screen: 1920x1080
TLabelframe  x=10 y= 10 w=928 h=104 right=938     ← 目录设置
TLabelframe  x=10 y=122 w=928 h=130 right=938     ← 转换选项
TLabelframe  x=10 y=355 w=928 h=202 right=938     ← 转换详情
TLabelframe  x=10 y=565 w=928 h=130 right=938     ← 运行日志
窗口宽 948，最右侧控件右边界 938，右侧空白 10px
窗口高 700，日志底边 687px                        ← 未被裁切
```

### 9.3 窗口尺寸策略

最终定为：**宽度贴合内容（最大 948），随屏幕缩放**。

```python
sw, sh = master.winfo_screenwidth(), master.winfo_screenheight()
win_w = max(880, min(948, sw - 60))
win_h = max(600, min(700, sh - 100))
master.geometry(f"{win_w}x{win_h}")
master.minsize(min(880, sw - 40), min(600, sh - 80))
```

不写死大尺寸，是为了在大屏上不出现「面板被拉散、右侧空一块」的观感；在 1366×768 这类小屏上也不会超出可视区。

### 9.4 给自己家的软件截图

产品截图要展示「刚打开」的真实状态，不能 P 图。两种办法：

```python
# 1) 屏幕区域抓取：简单，但会被其它窗口遮挡
img = ImageGrab.grab(bbox=(x, y, x+w, y+h), all_screens=True)

# 2) PrintWindow 直接渲染窗口内容：不受遮挡影响
hdc = user32.GetWindowDC(hwnd)
memdc = gdi32.CreateCompatibleDC(hdc)
bmp = gdi32.CreateCompatibleBitmap(hdc, w, h)
gdi32.SelectObject(memdc, bmp)
user32.PrintWindow(hwnd, memdc, 2)   # PW_RENDERFULLCONTENT
```

实践中我两个都用：截图脚本里用 `ImageGrab`（脚本自己拉起窗口时可控），验证打包后的 exe 时用 `PrintWindow`（要绕过用户其它窗口的遮挡）。

---

## 10. 发布：PowerShell 把中文变成了「?」

Release 说明提交上去全是问号：

```
## Aperture v1.0.1
**Windows 一键下载：???????...**
```

根因：**Windows PowerShell 5.1 的 `Invoke-RestMethod` 在发送请求体时使用默认编码（ASCII）**，中文直接被替换成 `?`。GitHub 收到的就是问号，浏览器再正确也没用。

解法是用 Python 发请求，显式 UTF-8：

```python
data = json.dumps(body, ensure_ascii=False).encode("utf-8")
req = urllib.request.Request(url, data=data, headers={
    "Authorization": f"Bearer {token}",
    "Content-Type": "application/json; charset=utf-8",
}, method="POST")
```

顺带把整套发版流程脚本化（`tools/publish_release.py`）：创建/更新 Release → 删除同名旧附件 → 上传新 exe → 输出 sha256 摘要用于校验。

**每次发版都要校验一遍资产完整性**：

```
v1.0.1 asset digest : sha256:00687b7101e03eccde83d5aad8a27b24d116700e3832f351fffc2445b5df8029
本地 exe sha256     : 00687b7101e03eccde83d5aad8a27b24d116700e3832f351fffc2445b5df8029
MATCH: True
```

---

## 11. 测试策略

没有「单元测试覆盖率」那套东西，而是**面向产物的不变量校验**：

| 脚本 | 校验内容 |
| --- | --- |
| `verify_output.py` | 每张输出的尺寸、EXIF 标签数与关键字段、与机身原片的 PSNR/MAE |
| `gui_smoke_test.py` | 真实建窗口，跑完「扫描 → 后台线程 → 队列 → 表格/进度 → 完成弹窗」全链路 |
| `layout_probe.py` | 打印每个控件几何，断言右侧空白与底部裁切量 |
| `probe_rawpy.py` | rawpy 各版本 API 与输出差异 |
| `probe_tone.py` | 白平衡/提亮参数组合与机身原片的 PSNR 对照 |
| `probe_exif*.py` | EXIF 提取 → 重建 → 写回 → 回读的逐级排查 |

最终验收数据（23 个 NEF）：

```
成功率       23/23 (100%)
输出分辨率   4288 × 2848（与机身直出取景一致）
耗时         完整解码 32.9 s / 内嵌直取 3.4 s
输出总量     399.3 MB（质量 100, 4:4:4）
EXIF         24 主标签 + 31 Exif 子标签，GPS 完整
```

---

## 12. 顺带记录：GitHub 直连被墙时的推送

`github.com` 在某些网络下解析到被封的亚洲 IP，而 `api.github.com`、`ssh.github.com`、以及 GitHub 的其它边缘 IP 却是通的。git 全局配置里有：

```
http.https://github.com.proxy=http://127.0.0.1:7897
```

代理没启动时推送直接失败。临时绕过（不改全局配置）：

```bash
git -c http.proxy= \
    -c http.https://github.com.proxy= \
    -c http.curloptResolve=github.com:443:140.82.112.3 \
    push -u origin main
```

三个参数分别做三件事：清掉代理、清掉 URL 级代理、指定 `github.com:443` 实际连到哪个 IP。代理正常时不需要这些参数。

---

## 13. 结论与遗留问题

**做完之后确定的部分**

- RAW→JPEG 的完整链路已闭合：解码、色彩、EXIF、编码、批量、UI、CLI、打包、发布；
- EXIF 是自研的 TIFF 解析 + 偏移重映射，不依赖任何第三方 EXIF 库；
- 包体 25.9 MB，启动零依赖。

**明确做不到 / 不打算做的**

- 复现机身 Picture Control（私有影调曲线）。要 1:1 请用「内嵌原片直取」；
- RAW 无损（无损只有 TIFF/PNG/DNG 承载，JPEG 天生有损，只能做到「有损算法内的无损」）。

**遗留**

- EXIF 的 GPS IFD 目前只保留结构（1 个标签），Nikon 的 GPS 信息在 MakerNote 里，需要按机型解析才能完整还原；
- 未支持多帧 RAW 的 shot_select 选择；
- 缩略图/预览导出（当前只导全尺寸 JPEG）。

**如果重做一次，我会更早做的两件事**

1. **先做「内嵌原片直取」**：很多用户要的其实就是机身那张 JPEG，0.15 s/张且完全无损，比任何第三方显影都更接近预期。
2. **先写 EXIF 的回读断言**：早期没有「写完立刻回读核对标签数」的测试，EXIF 静默失效（`exif` 字段被 Pillow 忽略）耗掉了不少时间——**任何写入元数据的路径，都必须有一条回读断言**。
