# Aperture · 相机原始格式批量转 JPG

**把任何品牌的相机 RAW 批量转成高质量 JPEG** 的 Windows 桌面工具，**单个 exe，免安装**。

Aperture 能转换**所有主流相机**的原始文件——尼康、索尼、佳能、富士、奥林巴斯、松下、
宾得、三星、徕卡、哈苏、适马、飞思…… 并完整保留每张照片的 EXIF 拍摄参数。

[English version](README.md)

技术复盘（EXIF 重建、LibRaw 踩坑、打包瘦身等）：**[BLOG.md](BLOG.md)** · 单页 HTML：**[BLOG.html](BLOG.html)**

![Aperture 桌面客户端](screenshot/aperture.png)

---

## 为什么叫 Aperture？

RAW 是底片，JPEG 是照片。**Aperture（光圈）**是光线在抵达传感器前被塑形的地方，
也是底片变成照片的地方——同一个道理，一次点击。

---

## 下载

**Windows x64 — [⬇ Aperture.exe](https://github.com/yosoroQ/Aperture/releases/download/v1.0.1/Aperture.exe)（25.9 MB）**

也可前往 [Releases 页面](https://github.com/yosoroQ/Aperture/releases) 下载。

无需安装、无需 Python、无需运行库——下载下来双击就能用。

---

## 功能一览

| | |
| --- | --- |
| **全格式支持** | 不止尼康，见下方格式表 |
| **画质不压缩** | 默认 JPEG **质量 100 + 4:4:4**（无色度抽样） |
| **EXIF 完整保留** | 相机、镜头、光圈、快门、ISO、焦距、拍摄时间、GPS 全部带过去 |
| **取景对齐** | 可自动裁剪到与机身直出 JPG 完全一致的取景范围 |
| **两种模式** | ① 完整解码（LibRaw 重新显影） ② 内嵌原片直取（与机身 JPG 像素级一致，快 9 倍） |
| **批量 + 实时反馈** | 进度条、逐文件状态表、运行日志，随时可停 |
| **零安装** | 一个 `.exe`，不需要 Python、不需要运行库、不需要安装器 |
| **自带命令行** | 同一个 exe 也能在 cmd / PowerShell / 脚本里跑 |

---

## 支持的输入格式

Aperture 支持 **LibRaw 0.22 能解码的全部 RAW 容器**，覆盖约 150 个机型：

| 品牌 | 扩展名 | 代表机型 |
| --- | --- | --- |
| **尼康** | `.NEF` `.NRW` | D90、D750、Z6/Z7、Z8、Coolpix A… |
| **索尼** | `.ARW` `.SRF` `.SR2` | A7 III/IV、A9、α6000、RX100… |
| **佳能** | `.CR2` `.CR3` | EOS R/R5/R6、5D/6D/7D、M50… |
| **富士** | `.RAF` | X-T3/T4/T5、X-H1、X-Pro3、GFX… |
| **奥林巴斯 / OM** | `.ORF` `.ORW` | E-M1 II/III、E-M10、OM-1… |
| **松下 / 徕卡** | `.RW2` `.RAW` `.RWL` `.RW1` | S1/S5/R5、G9、M10/M11… |
| **宾得 / 理光** | `.PEF` `.DNG` | K-1/K-3、K-70、GR III… |
| **三星** | `.SRW` | NX1、NX500、NX300… |
| **徕卡** | `.DNG` `.RWL` `.RW1` | M10/Q/SL2、CL、TL… |
| **哈苏 / Leaf** | `.3FR` `.FFF` | X1D、907X、CFII… |
| **适马** | `.X3F` | SD1 Merrill、dp2 Quattro… |
| **飞思 / Sinar** | `.IIQ` | IQ140/180/3… |
| **美能达** | `.MRW` | DiMAGE A1/A2… |
| **Adobe DNG** | `.DNG` | 苹果 ProRAW 转换、徕卡、理光、无人机相机等 |
| **大疆 / 无人机** | `.DNG` | Phantom、Mavic、Air 系列… |

**识别方式**：Aperture 按扩展名自动识别，所以你可以把一个混合文件夹
（例如 `NEF + ARW + CR3 + DNG`）丢进输入目录，一次全部转完。

> 扩展名白名单在 `code/nef2jpg/core.py` → `RAW_EXTENSIONS`，要加格式改一行即可。

---

## 使用方法

1. **输入文件夹**——放 RAW 文件的目录；
2. **输出文件夹**——JPG 输出的位置；
3. 点 **▶ 开始转换**，进度、逐文件状态、日志实时刷新。

| 选项 | 默认 | 说明 |
| --- | --- | --- |
| 转换模式 | 完整解码 | `完整解码`——LibRaw 重新显影，可调白平衡/色彩空间<br>`内嵌原片直取`——直接取出机身生成的 JPEG，**与原片 1:1**、快 9 倍 |
| JPEG 质量 | 100 | 100 = 几乎无损失；想缩小体积调 95/90 |
| 白平衡 | 相机白平衡 | 相机 / 自动 / 日光 |
| 色彩空间 | sRGB | sRGB 或 AdobeRGB |
| 保留 EXIF | 开 | 把拍摄参数写进 JPG |
| 匹配机身原片尺寸 | 开 | 裁剪到机身直出的取景范围 |
| 自动提亮 | 开 | 暗部补偿；关掉更接近线性结果 |
| 覆盖同名文件 | 开 | 关闭后遇到同名文件会跳过 |
| 扫描子文件夹 | 关 | 递归处理下级目录 |
| 保留子目录结构 | 关 | 输出时镜像原有目录层级 |

---

## 命令行

同一个 `.exe` 也能当命令行用（会自动挂接你的控制台，`cmd` 与 Windows Terminal 下中文正常显示）：

```bat
Aperture.exe --cli "C:\照片\100NCD90" "C:\照片\CS"
```

```
--mode decode|embedded     decode=完整显影，embedded=提取机身原片
--quality 1-100            JPEG 质量（默认 100）
--wb camera|auto|daylight  白平衡
--color sRGB|AdobeRGB      色彩空间
--recursive                扫描子文件夹
--keep-structure           保留子目录结构
--no-exif                  不保留 EXIF
--no-match-size            不裁剪到机身原片尺寸
--no-auto-bright           关闭自动提亮
--no-overwrite             跳过已存在的同名文件
--optimize                 开启 JPEG optimize（会二次压缩，默认关闭）
```

示例——混合品牌文件夹，质量 100，递归：

```bat
Aperture.exe --cli "D:\拍摄\2026" "D:\拍摄\JPG" --recursive --quality 100
```

---

## 从源码打包

```bat
pip install -r code\requirements.txt
python code\build_exe.py --clean
```

产物：`exe/Aperture.exe`（单文件）。

**目录结构**

```
Aperture\
├── README.md               英文文档（GitHub 默认展示）
├── README.zh-CN.md         中文文档
├── LICENSE
├── screenshot\             产品截图
├── exe\Aperture.exe        可直接运行的成品
└── code\
    ├── main.py             程序入口（GUI / CLI）
    ├── build_exe.py        PyInstaller 打包脚本
    ├── requirements.txt
    ├── assets\app.ico      光圈图标
    ├── nef2jpg\
    │   ├── core.py         转换引擎：扫描 / 解码 / 编码 / 批处理
    │   ├── exif.py         EXIF 提取与重建（纯 Python，无额外依赖）
    │   ├── gui.py          Tkinter 桌面界面
    │   └── cli.py          命令行界面
    └── tools\              自测与诊断脚本
```

**实现要点**

* **解码**——[LibRaw](https://www.libraw.us/)（rawpy），16 位管线，相机/自动/日光白平衡，sRGB 或 AdobeRGB 输出。
* **编码**——[Pillow](https://python-pillow.org/)，默认质量 100 / 4:4:4。
* **EXIF**——rawpy 没有 EXIF 接口，`exif.py` 自实现了最小 TIFF/EXIF 解析器：
  读取 NEF 的 IFD0 / ExifIFD / InteropIFD / GPSIFD，**重算每一个偏移量**，
  重建出合法的 JPEG APP1 段。尼康文件里的 XMP 数据块会超出 JPEG 的 64KB 上限，
  脚本会自动剔除过大字段。
* **线程**——GUI 用后台线程转换、通过队列回传进度，窗口不会卡死。

**打包注意**

PyInstaller 参数为 `--onefile --windowed --noupx`。有一处排除很关键：
`rawpy.enhance` 里 `import imageio`，而 imageio 会通过静态分析把
`torch / scipy / pandas / matplotlib` 整条链拖进来——仅此一项就把 exe 从 26MB 撑到 270MB，
因此在 `build_exe.py` 里显式排除了 `imageio` 及那条依赖链。

---

## 实测结果

测试素材：`100NCD90`（尼康 D90，23 个 NEF + 5 张机身原片 JPG 作比对基准）。

| 指标 | 结果 |
| --- | --- |
| 成功率 | **23 / 23（100%）** |
| 输出分辨率 | 4288 × 2848，与机身直出 JPG 取景完全一致 |
| 耗时（完整解码） | 23 张共 32.9 秒 |
| 耗时（内嵌直取） | 23 张共 3.4 秒（快约 9 倍） |
| 输出总量 | 399 MB（质量 100、4:4:4） |
| EXIF | 24 个主标签 + 31 个 Exif 子标签，GPS 正常 |

所有输出都已逐张校验：尺寸、EXIF（机型/拍摄时间/光圈/快门/ISO/焦距/GPS），
并与机身原片做了像素级比对。

---

## 常见问题

**Q：颜色和相机直出的 JPG 不完全一样？**
A：尼康的 Picture Control（以及各品牌的影调曲线）是相机内部的私有算法，
第三方 RAW 解码器无法 1:1 复现。Aperture 给出的是忠实的 sRGB 显影；
若要**与原片完全一致**，请切到「内嵌原片直取」模式——那是从 RAW 里直接取出机身生成的那张
JPEG（实测 PSNR 42dB）。

**Q：为什么输出文件这么大？**
A：这是"不压缩"模式的预期结果：质量 100 + 4:4:4，4288×2848 的 JPEG 约 10–25MB。
需要小体积就把质量调到 95 或 90。

**Q：会改动我的 RAW 文件吗？**
A：不会。RAW 只读打开，只往输出文件夹写 JPG。

**Q：双击 exe 没反应 / 被拦截？**
A：程序未做数字签名，SmartScreen 可能提示一次，选「更多信息 → 仍要运行」即可。
也可以用 `--cli` 在命令行里跑查看日志。

---

## 致谢与许可

* [LibRaw](https://www.libraw.us/) / rawpy —— RAW 解码（LGPL 2.1）
* [Pillow](https://python-pillow.org/) —— JPEG 编码（MIT-CMU）
* [NumPy](https://numpy.org/) —— 数组运算（BSD-3-Clause）
* Tkinter —— 图形界面（Python 标准库）
* [PyInstaller](https://pyinstaller.org/) —— 打包

本项目以 [MIT 许可证](LICENSE) 发布。
