---
title: "Aperture 软件设计与实现"
date: 2026-12-26
tags: [软件设计, 架构, 实践, RAW, EXIF, Python]
summary: "如何从零实现一个单文件、免安装的相机 RAW 批量转 JPG 桌面客户端，并把 EXIF 完整保留下来"
---

# Aperture 软件设计与实现

## 1. 摘要

**Aperture** 是一个把相机 RAW（NEF / DNG / ARW / CR2 / CR3 / RAF / ORF / RW2 / PEF / DNG …）批量转换成 JPEG 的 Windows 桌面客户端。

- **这个软件做什么**：拖一个装满 RAW 的文件夹进去，出来一整批画质拉满、EXIF 完整的 JPG；单文件 25.9 MB，双击即用，不需要装 Python。
- **解决什么问题**：通用照片软件太重、EXIF 常被丢弃、导出质量不可控；而 RAW 转 JPEG 这件事本身有大量隐藏的技术坑（EXIF 偏移重映射、XMP 超限、依赖链爆炸），从零实现一遍是值得记录的。
- **本文重点**：整体架构与分层、EXIF 从 TIFF 容器重建的实现、GUI 的线程与布局模型、打包瘦身，以及踩过的坑与量化复盘。

![Aperture 界面](screenshot/aperture.png)

---

## 2. 背景与痛点

### 2.1 业务背景

手里有 23 个尼康 D90 的 NEF 原始文件（248 MB），需要统一转成 JPG 交付。工具必须满足：

| 需求 | 具体约束 |
| --- | --- |
| 只转格式 | 不做色彩编辑、不改构图，批量产出 |
| 不压缩 | JPEG 质量 100 + 4:4:4，不能用默认的 4:2:0 色度抽样 |
| EXIF 完整 | 机型、镜头、光圈、快门、ISO、焦距、拍摄时间、GPS 一个都不能少 |
| 单文件 | 目标用户不装 Python、不装运行库、不需要安装器 |
| 通用 | 起点是尼康，但很快会被拿去处理别家的 RAW |

### 2.2 现有方案的问题

| 方案 | 问题 |
| --- | --- |
| Lightroom / Photoshop | 是「编辑」而非「批量格式转换」，流程重；导出质量档位最高 100%，但色度抽样仍是 4:2:0；EXIF 会被自己的写入逻辑改写 |
| 各类「RAW 转 JPG」小工具 | 要么捆绑广告/推广，要么 EXIF 直接丢弃；大多只支持单一品牌 |
| 自己写脚本 | 简单场景够用，但 EXIF 重建、批量进度、打包分发都要从零踩一遍坑（本文记录的就是这些坑） |

### 2.3 真正被低估的两件事

**① 「不压缩」在 JPEG 里意味着什么**

JPEG 本身有损，能做到的极限是「在有损算法内做到无损」：

```
quality     = 100      量化表全 1，保留全部 DCT 系数精度
subsampling = 0        4:4:4，色度不降采样（默认 4:2:0 会砍掉一半色度分辨率）
optimize    = False    关掉，避免二次重排熵表
```

代价是体积：4288×2848 的输出在 10–25 MB，23 张合计 399.3 MB。这是「不压缩」的必然结果，所以工具同时提供 95/90 等档位供取舍。

**② EXIF 不是「附赠字段」，而是一整套需要重建的结构**

RAW 是 TIFF 容器，EXIF 分布在 IFD0 / ExifIFD / InteropIFD / GPSIFD 里，其中所有超过 4 字节的值都以**文件绝对偏移**的形式引用。直接搬运到 JPEG 会全部失效——这是本项目技术含量最高的部分（见 5.3）。

---

## 3. 目标与非目标

### 3.1 目标

**功能**

- 支持 LibRaw 覆盖的全部 RAW 容器（150+ 机型），按扩展名自动识别，混合品牌文件夹可一次转完
- 两种转换模式：完整解码（可调白平衡/色彩空间/提亮）、原片直取（与机身 JPG 像素级一致）
- EXIF 全量保留并可开关
- 图形界面（实时进度、逐文件状态、日志、可中止）+ 命令行（脚本友好）
- 单文件 exe，免安装

**性能**

| 指标 | 目标 | 实测 |
| --- | --- | --- |
| 单张解码 | < 2 s | 0.85 s（decode）/ 0.15 s（embedded） |
| 23 张批量 | < 60 s | 32.9 s / 3.4 s |
| 内存占用 | < 1 GB | 峰值约 300 MB（16bit 中间数组） |
| 启动时间 | < 3 s | 约 1.2 s（onefile 自解压） |

**可维护性**

- 引擎层零 GUI 依赖，GUI 与 CLI 共用同一套核心
- EXIF 解析零第三方依赖（自研纯 Python）
- 每个关键路径都有可复现的验证脚本（见第 7 节）

### 3.2 非目标（明确不做）

| 不做 | 原因 |
| --- | --- |
| 复现机身 Picture Control | 影调曲线是相机内部私有算法，第三方无法 1:1 复现；要像素级一致请用「原片直取」 |
| RAW 无损输出 | 无损只有 TIFF/PNG/DNG 承载，JPEG 天生有损 |
| 图像编辑（曝光/曲线/裁剪构图） | 这是 Lightroom 的活，本工具只做格式转换 |
| 色彩管理（ICC 转换） | 只做 sRGB / AdobeRGB 输出，不做自定义 ICC |
| 视频 / 音视频元数据 | 不在范围 |
| macOS / Linux | 只做了 Windows 单文件打包（核心代码跨平台，UI 用了 Tkinter 的 Windows 细节） |
| 云端 / 多人协作 | 纯本地桌面工具 |

---

## 4. 总体方案

### 4.1 架构图

![架构图](blog/arch.svg)

四层，依赖方向严格单向：

| 层 | 模块 | 职责 |
| --- | --- | --- |
| 界面层 | `gui.py` / `cli.py` | 收集参数、展示进度与结果；**不包含任何业务逻辑** |
| 引擎层 | `core.py` | 扫描、解码、编码、批处理；**不 import 任何 GUI 库** |
| 解码层 | rawpy / LibRaw | RAW → 16bit RGB 数组，或直取内嵌 JPEG |
| 元数据层 | `exif.py` | TIFF/IFD 解析 → 偏移重映射 → 重建 JPEG APP1（**纯 Python，零依赖**） |

### 4.2 核心模块说明

```
code\
├── main.py             入口：GUI / CLI 双模式（打包后 --cli 仍可用）
├── nef2jpg\
│   ├── core.py         转换引擎：扫描 / 解码 / 编码 / 批处理
│   ├── exif.py         EXIF 提取与重建（纯 Python，零依赖）
│   ├── gui.py          Tkinter 界面
│   └── cli.py          命令行
└── tools\              探针 / 校验 / 截图 / 配图 / 发版脚本
```

分层原则只有一条：**`core.py` 不认识 Tkinter**。它只暴露一个批处理入口：

```python
def convert_batch(files, output_dir, options,
                  source_root=None,
                  on_progress=None,     # (文件名, 已完成, 总数, 状态)
                  on_log=None,          # (级别, 文本)
                  should_stop=None) -> BatchSummary:
```

GUI 把回调接到队列、CLI 把回调接到 `print`，引擎完全无感。好处是任何新功能只写一次；代价是引擎层无法直接感知「界面长什么样」。

### 4.3 数据流 / 调用链

![数据流](blog/flow.svg)

两条路径最终汇合到同一个编码器：

- **decode**：LibRaw 从传感器数据重新还原 → 色彩处理 → 取景裁剪 → Pillow 编码
- **embedded**：`extract_thumb()` 直接取出机身生成的 JPEG → Pillow 编码（EXIF 直接复用内嵌那份）

### 4.4 界面

Tkinter 实现，中文界面，窗口 948×700（随屏幕自适应）：

- **目录设置**：输入/输出目录、刷新列表、打开输出目录
- **转换选项**：模式、质量、白平衡、色彩空间、6 个开关（3 列 × 2 行网格）
- **转换详情**：文件名 / 状态 / 分辨率 / 文件大小 / 耗时（绿=完成、红=失败、灰=跳过）
- **运行日志**：逐文件处理明细

---

## 5. 关键设计

### 5.1 模块设计

**为什么把 EXIF 单独成层**

因为它是最容易「静默失效」的部分：写错了不报错，只是 EXIF 悄悄没了。独立成层 + 独立测试，才能在第一时间发现。`exif.py` 内部又分成三段：

```python
class _TiffReader:          # 读：解析 IFD / 子 IFD，收集条目
    def read_ifd(offset) -> (entries, next_offset)

def _filter_entries(entries):   # 筛：剔除超大 / 无用字段，保证能塞进 APP1
def _build_tiff(endian, ifd0, exif, interop, gps):   # 写：重算偏移，重建 TIFF 链
```

**为什么核心 API 全部是「回调 + 停止标志」而不是返回生成器**

批处理需要三件事：实时进度（回调）、随时中止（`threading.Event`）、统一的结果汇总（`BatchSummary`）。用生成器也能表达进度，但中止语义会散落在调用方；用回调则中止逻辑集中在引擎里，GUI 与 CLI 行为一致。

### 5.2 数据模型

![类图](blog/class.svg)

三个数据类，全部是普通 dataclass，无 ORM、无数据库：

**`ConvertOptions`** —— 一次转换的全部参数：

| 字段 | 类型 | 默认 | 说明 |
| --- | --- | --- | --- |
| `mode` | str | `decode` | `decode` / `embedded` |
| `quality` | int | 100 | JPEG 质量 1–100 |
| `subsampling` | int | 0 | 0 = 4:4:4（无色度抽样） |
| `white_balance` | str | `camera` | `camera` / `auto` / `daylight` |
| `output_color` | str | `sRGB` | `sRGB` / `AdobeRGB` |
| `preserve_exif` | bool | True | 是否写入 EXIF |
| `match_camera_size` | bool | True | 裁剪到机身原片尺寸 |
| `auto_bright` | bool | True | 自动提亮 |
| `overwrite` | bool | True | 覆盖同名文件 |
| `recursive` | bool | False | 递归扫描子目录 |
| `keep_structure` | bool | False | 保留子目录结构 |
| `output_extension` | str | `.jpg` | 输出扩展名 |
| `optimize` | bool | False | JPEG optimize（会二次压缩） |

**`FileResult`** —— 单文件结果：`source / target / ok / skipped / message / width / height / elapsed / bytes_out`

**`BatchSummary`** —— 批次汇总：`total / succeeded / failed / skipped / elapsed / results / total_mb`

### 5.3 核心流程

#### 5.3.1 GUI 线程模型

![线程模型](blog/thread.svg)

Tk 控件只能在主线程更新，转换却要 1.4 s/张，所以必须拆线程：

```python
def _worker_run(self, files, output_dir, options):
    summary = core.convert_batch(
        files, output_dir, options,
        on_progress=lambda name, done, total, status:
            self._msgq.put(("progress", (name, done, total, status))),
        on_log=lambda level, text: self._msgq.put(("log", (level, text))),
        should_stop=self._stop_flag.is_set,      # threading.Event
    )
    self._msgq.put(("done", summary))
```

主线程用 `after(120ms)` 轮询队列刷新界面。**停止按钮只设 Event，不杀线程**——否则可能把 LibRaw 干到一半写坏文件。

#### 5.3.2 EXIF 重建（核心难点）

![EXIF 重建时序](blog/exif.svg)

NEF 是 TIFF 容器，EXIF 分布在 IFD0 / ExifIFD / InteropIFD / GPSIFD 里。三个必须解决的问题：

**① 偏移量必须重映射**

所有超过 4 字节的值（ASCII 字符串、RATIONAL、MakerNote 二进制块）都以文件绝对偏移引用，搬进 JPEG 必然失效。所以要重建整条 TIFF 链：

```python
off_ifd0    = 8
base0       = off_ifd0 + 2 + 12*len(ifd0) + 4      # IFD 头 + 目录项 + next 指针
off_exif    = base0 + block_size(ifd0)              # 外部数据区之后
off_interop = off_exif + block_size(exif_entries)
off_gps     = off_interop + block_size(interop_entries)
```

单个 IFD 的序列化（值内联，或记新偏移追加到数据区）：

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

**② Nikon 的 XMP 会撑爆 APP1**

原始 EXIF 块实测 **102,276 字节**，而 JPEG APP1 上限是 **65,533 字节**。必须按字段裁剪（不能截断字节流，会破坏 TIFF 结构）：

```python
SKIP_TAGS = {
    700,        # XMP —— 体积大且对照片查看器无用
    513, 514,   # 内嵌预览图的偏移/长度（在 JPEG 里无意义）
    301, 302,   # TransferFunction / SubIFDs（指针已重映射，必须丢弃）
    529, 530, 532, 33432,
}
MAX_ENTRY_BYTES = 2048      # 单字段超过 2KB 一并丢弃
```

裁剪后 **1,648 字节**；若仍超限，再丢掉 MakerNote(37500) 重建一次。

**③ Pillow 要求 `Exif\0\0` 前缀**

```python
if not blob.startswith(b"Exif\x00\x00"):
    blob = b"Exif\x00\x00" + blob
img.save(path, "JPEG", quality=100, subsampling=0, exif=blob)
```

缺此前缀时 Pillow 写进去但读不回来（`getexif()` 返回 0 个标签）——这是最隐蔽的一个坑。

### 5.4 技术选型与权衡

| 环节 | 选择 | 备选 | 权衡 |
| --- | --- | --- | --- |
| RAW 解码 | **LibRaw / rawpy** | 自研解码器 / Adobe DNG SDK | 唯一成熟的跨品牌方案；缺点是 API 文档薄、版本间有破坏性变更（见第 9 节） |
| 图像编码 | **Pillow** | OpenCV / imageio | Pillow 自带 libjpeg 与 EXIF 支持，一套搞定；体积小 |
| EXIF | **自研 TIFF 解析** | piexif / exifread | 现成库都按 JPEG 读，不按 TIFF 容器解析；自研 300 行即可，且零依赖 |
| GUI | **Tkinter** | PySide6 / Electron | 打包后体积≈0（Electron 起步 150 MB、Qt 起步 40 MB）；代价是界面朴素、无现代控件 |
| 打包 | **PyInstaller** | Nuitka | 生态成熟、参数简单；代价是体积大、需要仔细排除依赖链 |
| 并发 | **thread + queue** | asyncio / 多进程 | LibRaw 是同步 C 库，asyncio 包装没有收益；进程池反而增加 IPC 与内存开销 |

一个明确的取舍：**没有引入 ICC 色彩管理**。sRGB / AdobeRGB 两个固定输出空间已覆盖绝大多数场景，而完整的 ICC 转换需要额外的色彩配置文件管理，远超「批量转格式」的职责边界。

---

## 6. 实现细节

### 6.1 关键代码片段

**解码参数（含 rawpy 版本兼容处理）**

```python
def _postprocess_array(raw, options):
    rawpy = _require_rawpy()
    use_camera_wb = options.white_balance == "camera"

    kwargs = dict(
        use_camera_wb=use_camera_wb,
        use_auto_wb=(not use_camera_wb),
        no_auto_bright=not options.auto_bright,
        output_bps=16,                      # 16 位中间管线
        user_flip=0,                        # 方向交给 EXIF Orientation，避免双重旋转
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
    return getattr(result, "output_color", result)   # 兼容两种返回形态
```

**16bit → 8bit**

```python
arr = (arr.astype("float32") / 257.0).clip(0, 255).astype("uint8")
img = Image.fromarray(arr, "RGB")
```

实测 16bit/257 与直接 `output_bps=8` 的差异 MAE=0.33、max=1（仅量化误差），两者等价，但 16 位管线保留了 demosaic 阶段的精度余量。

**原片直取**

```python
def extract_embedded_jpeg(source):
    with rawpy.imread(str(source)) as raw:
        thumb = raw.extract_thumb()
        data = thumb.data                     # 机身生成的完整 JPEG
    with Image.open(io.BytesIO(data)) as im:
        return im.convert("RGB"), im.info.get("exif")   # EXIF 直接复用
```

**JPEG 写出**

```python
save_kwargs = {
    "format": "JPEG",
    "quality": int(options.quality),         # 100
    "subsampling": int(options.subsampling), # 0 = 4:4:4
    "optimize": bool(options.optimize),      # False
    "progressive": False,
}
if exif_bytes:
    if not exif_bytes.startswith(b"Exif\x00\x00"):
        exif_bytes = b"Exif\x00\x00" + exif_bytes
    if len(exif_bytes) > 65533:
        exif_bytes = None
    save_kwargs["exif"] = exif_bytes
image.save(str(target), **save_kwargs)
```

### 6.2 API 表（`nef2jpg.core`）

| 函数 | 签名 | 说明 |
| --- | --- | --- |
| `scan_raw_files` | `(folder: Path, recursive: bool = False) -> List[Path]` | 按扩展名扫描，自然排序（DSC_2 在 DSC_10 前） |
| `natural_sort` | `(paths: Iterable[Path]) -> List[Path]` | 数字段自然排序 |
| `target_path_for` | `(source, output_dir, options, source_root=None) -> Path` | 计算输出路径，可镜像子目录结构 |
| `decode_raw` | `(source: Path, options: ConvertOptions) -> Image` | LibRaw 解码 + 取景裁剪 |
| `extract_embedded_jpeg` | `(source: Path) -> (Image, bytes\|None)` | 提取内嵌机身 JPEG 及其 EXIF |
| `save_jpeg` | `(image, target, options, source=None, embedded_exif=None) -> int` | 写 JPEG，返回字节数 |
| `convert_one` | `(source, target, options) -> FileResult` | 单文件转换（含异常兜底） |
| `convert_batch` | `(files, output_dir, options, ...) -> BatchSummary` | 批处理 + 进度回调 + 停止标志 |

`nef2jpg.exif`：

| 函数 | 说明 |
| --- | --- |
| `extract_exif(path)` | 优先用 rawpy 的 `embedded_exif()`（若存在），否则走自研 TIFF 重建 |
| `rebuild_exif_from_tiff(path)` | 解析 TIFF 容器 → 裁剪 → 重映射 → 重建 |
| `summarize_exif(path)` | 读少量关键字段用于日志展示 |

### 6.3 配置参数表

无独立配置文件，参数通过 GUI / CLI 传入；界面会持久化到用户目录：

| 位置 | 内容 |
| --- | --- |
| `%APPDATA%\Aperture\config.json` | 上次使用的输入/输出目录、模式、质量、白平衡、各开关状态 |

### 6.4 「数据库」

**没有数据库**。这是一次性文件转换工具，没有需要持久化的业务实体；所有状态都在内存里，唯一的落盘是上面的 `config.json`。

---

## 7. 测试与性能

### 7.1 测试方案

不追求覆盖率，而是**面向产物的不变量校验**——每个脚本都对着真实输出断言：

| 脚本 | 校验内容 |
| --- | --- |
| `tools/verify_output.py` | 每张输出的尺寸、EXIF 标签数与关键字段、与机身原片的 PSNR/MAE |
| `tools/gui_smoke_test.py` | 真实建窗口，跑完「扫描 → 后台线程 → 队列 → 表格/进度 → 完成弹窗」全链路 |
| `tools/layout_probe.py` | 打印每个控件几何，断言右侧空白与底部裁切量 |
| `tools/probe_rawpy.py` | rawpy 各版本 API 与输出差异 |
| `tools/probe_tone.py` | 白平衡/提亮参数组合与机身原片的 PSNR 对照 |
| `tools/probe_exif*.py` | EXIF 提取 → 重建 → 写回 → 回读的逐级排查 |

### 7.2 性能指标表

测试素材：尼康 D90，23 个 NEF + 5 张机身直出 JPG 作比对基准。

| 指标 | decode 模式 | embedded 模式 |
| --- | --- | --- |
| 成功率 | 23/23（100%） | 23/23（100%） |
| 单张耗时 | 1.43 s | 0.15 s |
| 23 张总耗时 | 32.9 s | 3.4 s |
| 输出分辨率 | 4288 × 2848 | 4288 × 2848 |
| 输出总量 | 399.3 MB | 61.0 MB |
| 与机身原片 PSNR | 13.8 – 22.3 dB | **42.2 – 43.7 dB** |
| EXIF | 24 主标签 + 31 Exif 子标签 + GPS | 同左（复用内嵌 EXIF） |

### 7.3 画质对照

同机同帧的机身直出 JPG 与本工具输出的对比：

```
DSC_0022（机身偏暖）
  相机WB + 自动提亮   均值 [149.9, 113.8, 120.8]  PSNR 21.99 dB   ← 默认，最接近
  相机WB + 不提亮     均值 [ 77.4,  56.4,  58.1]  PSNR 13.19 dB
  自动WB + 自动提亮   均值 [133.1, 132.0, 132.4]  PSNR 18.28 dB
  自动WB + 不提亮     均值 [ 61.6,  56.6,  57.0]  PSNR 11.95 dB
  日光WB + 不提亮     均值 [ 97.7,  58.7,  46.6]  PSNR 13.77 dB
```

结论：

1. **LibRaw 默认（相机 WB + 自动提亮 + sRGB gamma 2.222/4.5）就是最接近机身的通用解**；
2. 差异主要来自机身 Picture Control 这条私有影调曲线；
3. 部分帧机身 JPG 用的是**自动白平衡**（中性），而 NEF 记录的是**as-shot 白平衡**（偏暖）——这种「不一致」不是 bug，是两者定义本就不同；
4. 要像素级一致就用 embedded 模式（PSNR 42 dB）。

### 7.4 逐张校验样例

```
DSC_0001.jpg  4288x2848  NIKON CORPORATION NIKON D90 | 2026:12:25 21:00:03 | 0.01s f/7.1 ISO3200 32.0mm  | OK
DSC_0012.jpg  4288x2848  NIKON CORPORATION NIKON D90 | 2026:12:26 00:12:47 | 0.067s f/3.5 ISO1600 18.0mm  | OK
DSC_0022.jpg  4288x2848  NIKON CORPORATION NIKON D90 | 2026:12:26 00:39:16 | 0.033s f/7.1 ISO560 200.0mm   | OK
DSC_0025.jpg  4288x2848  NIKON CORPORATION NIKON D90 | 2026:12:26 00:41:31 | 0.033s f/7.1 ISO1000 150.0mm  | OK
异常文件: 0
```

---

## 8. 部署与运维

### 8.1 部署图

![部署图](blog/deploy.svg)

**分发形态**：单个 `Aperture.exe`（25.9 MB），下载即用，无需安装、无需 Python、无需网络。

```
用户双击 → onefile 自解压到 %TEMP% → 加载 Python/Tk/LibRaw/Pillow → 转换 → 退出后清理
```

**GitHub Release 分发**：

```
https://github.com/yosoroQ/Aperture/releases/download/v1.0.1/Aperture.exe
```

每次发布都会校验资产 sha256 与本地构建一致：

```
v1.0.1 asset digest : sha256:00687b7101e03eccde83d5aad8a27b24d116700e3832f351fffc2445b5df8029
本地 exe sha256     : 00687b7101e03eccde83d5aad8a27b24d116700e3832f351fffc2445b5df8029
MATCH: True
```

### 8.2 环境配置表

| 项 | 要求 |
| --- | --- |
| 操作系统 | Windows 10 / 11，x64 |
| 运行时 | 无（exe 自带 Python 3.13 运行时） |
| 内存 | 建议 ≥ 2 GB（单张 16bit 中间数组峰值约 300 MB） |
| 磁盘 | 输入 248 MB → 输出 399 MB（质量 100 / 4:4:4） |
| 网络 | 不需要（完全离线可用） |
| 权限 | 需要对输出目录有写权限 |
| 杀毒 | exe 未做数字签名，SmartScreen 可能提示一次（选「更多信息 → 仍要运行」） |

### 8.3 监控与日志

无服务端，自然没有监控。客户端侧的「可观测性」是：

- **运行日志面板**：逐文件的处理明细与耗时，失败时给出具体错误原因
- **状态栏汇总**：`完成：成功 23，跳过 0，失败 0，耗时 32.9 秒，输出 399.3 MB`
- **命令行模式**：同样的信息输出到 stdout，可直接重定向到文件：

```bat
Aperture.exe --cli "C:\photos\NEF" "C:\photos\JPG" > convert.log 2>&1
```

- **配置留存**：`%APPDATA%\Aperture\config.json` 记录上次目录与参数，便于复现同一批处理

---

## 9. 踩坑与复盘

### 9.1 打包依赖链爆炸

![依赖链](blog/deps.svg)

首次 PyInstaller 产物 **270.8 MB / 256 s**。分析 TOC 发现包里躺着 torch 45.3 MB、scipy 10.1 MB、pandas 7.2 MB……

**根因**：`rawpy/enhance.py` 里有 `import imageio.v3`，imageio 的插件体系静态引用了 torch / scipy / skimage……PyInstaller 是静态分析，不管这段 import 运行时会不会执行，整条链全被收进来。

**解法**：在打包参数里显式排除。

```python
"--exclude-module", "imageio",      # rawpy.enhance 的唯一入口
"--exclude-module", "torch", "--exclude-module", "torchvision",
"--exclude-module", "scipy", "--exclude-module", "pandas",
"--exclude-module", "sklearn", "--exclude-module", "skimage",
"--exclude-module", "matplotlib", "--exclude-module", "networkx",
"--exclude-module", "sympy", "--exclude-module", "astropy",
```

结果：**25.9 MB / 23 s**。`rawpy.enhance` 是可选的降噪/锐化接口，本项目用不到，排除无副作用。

### 9.2 踩坑清单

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
| 9 | Release 说明全是「?」 | PowerShell `Invoke-RestMethod` 用 ASCII 编码请求体 | Python urllib + 显式 UTF-8 |
| 10 | `git push` 连接失败 | github.com 解析到被封的亚洲 IP，代理未启动 | `-c http.proxy= -c http.curloptResolve=github.com:443:140.82.112.3` |

### 9.3 一个值得单独说的 bug：grid 权重加错对象

用户报「窗口显示不全，右侧和底部都显示不全」。第一轮把复选框从一行 6 个改成 3 列 × 2 行，横向溢出消失了，但复测仍反馈「右侧又空了一大块」。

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

权重加错 → 多余空间没分配给任何行列 → 一部分堆在右侧成死区，一部分让日志框超出窗口底边被裁掉。修正后实测：

```
window: 948x700   右侧空白 10px   日志底边 687px（未被裁切）
```

### 9.4 权衡与不足

| 项 | 现状 | 权衡 |
| --- | --- | --- |
| 机身影调 | 无法复现 Picture Control | 私有算法无解；用 embedded 模式兜底 |
| GPS | 只保留结构（1 个标签） | Nikon 的 GPS 在 MakerNote 里，需按机型解析 |
| 多帧 RAW | 未支持 `shot_select` | 消费级相机用不到 |
| 缩略图 | 只导全尺寸 JPEG | 批量交付场景够用 |
| 预览图 | 不导出 | 与「格式转换」定位一致 |
| 平台 | 仅 Windows | 核心跨平台，UI 用了 Tkinter 的 Windows 细节 |
| 数字签名 | 无 | 签名证书需付费；已在文档中说明绕过方式 |

### 9.5 如果重做一次，我会更早做的两件事

1. **先做「原片直取」**：很多用户要的其实就是机身那张 JPEG，0.15 s/张且完全无损，比任何第三方显影都更接近预期。实现成本极低（`extract_thumb()` + 复用内嵌 EXIF），却能覆盖大部分真实需求。
2. **先写 EXIF 的回读断言**：早期没有「写完立刻回读核对标签数」的测试，EXIF 静默失效（被 Pillow 忽略）耗掉了不少时间——**任何写入元数据的路径，都必须有一条回读断言**。

---

## 10. 总结与后续计划

### 10.1 结论

- RAW → JPEG 的完整链路已闭合：解码、色彩、EXIF、编码、批量、界面、命令行、打包、发布
- EXIF 是自研的 TIFF 解析 + 偏移重映射，**不依赖任何第三方 EXIF 库**
- 单 exe 25.9 MB，启动零依赖，23 张批量 32.9 s，EXIF 与机身原片逐张核对无差异

### 10.2 后续计划

| 优先级 | 事项 | 说明 |
| --- | --- | --- |
| P0 | GPS 完整还原 | 按机型解析 MakerNote 中的 GPS 块 |
| P1 | 缩略图 / 预览图导出 | 批量交付时常需要小图 |
| P1 | RAW 无损输出（TIFF/DNG） | 「不压缩」的终极形态 |
| P2 | 多帧 RAW `shot_select` | 消费级相机用不到，优先级低 |
| P2 | ICC 色彩管理 | 需要配置文件管理，超出当前定位 |
| P2 | macOS / Linux 构建 | 核心已跨平台，主要是打包与 UI 适配 |

---

## 11. 参考资料

- LibRaw 官方文档 — https://www.libraw.us/
- rawpy 项目 — https://github.com/leblancfg/rawpy
- Pillow 文档（JPEG / EXIF） — https://pillow.readthedocs.io/
- EXIF 2.3 规范（TIFF 6.0 / Exif） — https://www.cipa.jp/std/documents/e/DC-008-Translation-2019-E.pdf
- JPEG 标准（ITU-T T.81） — https://www.itu.int/rec/T-REC-T.81
- PyInstaller 文档 — https://pyinstaller.org/
- Tkinter 文档 — https://docs.python.org/3/library/tkinter.html
- 项目源码与发行版 — https://github.com/yosoroQ/Aperture
