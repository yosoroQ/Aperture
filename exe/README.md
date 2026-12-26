# Aperture.exe —— 免安装单文件版

**双击 `Aperture.exe` 即可运行**，无需安装 Python 或任何运行库。

1. 选「输入文件夹」（放 RAW 文件的目录）；
2. 选「输出文件夹」；
3. 点「▶ 开始转换」。

支持尼康 NEF、索尼 ARW、佳能 CR2/CR3、富士 RAF、奥林巴斯 ORF、松下 RW2、
宾得 PEF、三星 SRW、徕卡/哈苏/适马/飞思/美能达、以及通用 DNG 等格式，
默认以 **JPEG 质量 100 + 4:4:4（不压缩）** 输出，并保留完整 EXIF。

命令行用法（在本目录按住 Shift 右键 →「在此处打开 PowerShell 窗口」）：

```powershell
.\Aperture.exe --cli "C:\照片\100NCD90" "C:\照片\CS"
```

详细说明见 [../README.md](../README.md)。
