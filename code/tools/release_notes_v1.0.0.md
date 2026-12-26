## Aperture v1.0.0

首个正式版。**Windows 一键下载：[⬇ Aperture.exe](https://github.com/yosoroQ/Aperture/releases/download/v1.0.0/Aperture.exe)（25.9 MB，免安装、不需要 Python）**

> ⚠️ 本版本的窗口尺寸偏大，在 1366×768 等小屏上右侧与底部会显示不全。
> 请升级到 **[v1.0.1](https://github.com/yosoroQ/Aperture/releases/tag/v1.0.1)**（已修复自适应）。

### 功能
- **全格式 RAW**：尼康 NEF/NRW、索尼 ARW、佳能 CR2/CR3、富士 RAF、奥林巴斯 ORF、松下 RW2、宾得 PEF、三星 SRW、徕卡 RWL、哈苏 3FR、适马 X3F、飞思 IIQ、美能达 MRW、通用 DNG 等约 150 个机型
- **不压缩**：默认 JPEG 质量 100 + 4:4:4（无色度抽样）
- **EXIF 完整保留**：机型、镜头、光圈、快门、ISO、焦距、拍摄时间、GPS
- **两种模式**：完整解码（LibRaw 重新显影）/ 内嵌原片直取（与机身 JPG 像素级一致，约 9 倍速）
- **图形界面 + 命令行**双入口

### 使用
```bat
Aperture.exe --cli "C:\照片\NEF" "C:\照片\JPG" --quality 100
```

### 提示
- 程序未做数字签名，Windows SmartScreen 可能提示一次（选「更多信息 → 仍要运行」）。

---
**English** — Batch-convert camera RAW to JPEG. Single file, no installation.
Supports NEF / ARW / CR2 / CR3 / RAF / ORF / RW2 / PEF / DNG ... (~150 camera models).
