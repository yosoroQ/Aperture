## Aperture v1.0.1

**Windows 一键下载：[⬇ Aperture.exe](https://github.com/yosoroQ/Aperture/releases/download/v1.0.1/Aperture.exe)（25.9 MB，免安装、不需要 Python）**

### 本次更新
- **修复窗口拉伸问题**：默认窗口固定为 **948×700**（按屏幕自适应缩放），面板全部贴合内容——不再在右侧留出大片空白。
- **修复底部被裁切**：把行权重从「窗口」纠正到「内容面板」上，转换详情表与运行日志现在完整显示，日志底边不再超出窗口。
- 转换选项的复选框由一行 6 个改为 **3 列 × 2 行**，横向不再溢出。
- 新增产品截图（软件刚打开的原样状态），README 中英双语同步展示。

### 功能一览
- **全格式 RAW**：尼康 NEF/NRW、索尼 ARW、佳能 CR2/CR3、富士 RAF、奥林巴斯 ORF、松下 RW2、宾得 PEF、三星 SRW、徕卡 RWL、哈苏 3FR、适马 X3F、飞思 IIQ、美能达 MRW、通用 DNG（含大疆无人机）等约 150 个机型
- **不压缩**：默认 JPEG 质量 100 + 4:4:4（无色度抽样）
- **EXIF 完整保留**：机型、镜头、光圈、快门、ISO、焦距、拍摄时间、GPS
- **两种模式**：完整解码（LibRaw 重新显影）/ 内嵌原片直取（与机身 JPG 像素级一致，约 9 倍速）
- **图形界面 + 命令行**双入口，实时进度、逐文件状态、运行日志，可随时中止

### 使用
```bat
Aperture.exe --cli "C:\照片\NEF" "C:\照片\JPG" --quality 100
```

### 提示
- 程序未做数字签名，Windows SmartScreen 可能提示一次（选「更多信息 → 仍要运行」）。
- 实测：23 个尼康 D90 NEF 全部转换成功，输出 4288×2848，EXIF 完整。

---
**English** — Batch-convert camera RAW to JPEG. Single file, no installation, no runtime.
Supports NEF / NRW / ARW / CR2 / CR3 / RAF / ORF / RW2 / PEF / SRW / RWL / 3FR / X3F / IIQ / MRW / DNG
(~150 camera models). Quality 100 + 4:4:4 by default, full EXIF preserved.
This release fixes the window layout: the UI now hugs its content (948×700) instead of stretching,
and the file table and log are no longer cut off at the bottom.
