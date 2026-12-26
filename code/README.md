# Aperture · 源码说明（开发者文档）

完整的产品文档见仓库根目录：

* 英文：[../README.md](../README.md)
* 中文：[../README.zh-CN.md](../README.zh-CN.md)

## 目录结构

```
code\
├── main.py             程序入口（GUI / CLI 双模式）
├── build_exe.py        PyInstaller 打包脚本（--onefile --windowed --noupx）
├── requirements.txt    依赖清单
├── assets\app.ico      光圈图标（由 tools\make_icon.py 生成）
├── nef2jpg\
│   ├── __init__.py
│   ├── core.py         转换引擎：扫描 / 解码 / 编码 / 批处理
│   ├── exif.py         EXIF 提取与重建（纯 Python，无额外依赖）
│   ├── gui.py          Tkinter 中文图形界面
│   └── cli.py          命令行界面
└── tools\              自测与诊断脚本
```

## 本地运行

```bat
pip install -r requirements.txt
python main.py                              :: 图形界面
python main.py --cli "输入目录" "输出目录"     :: 命令行
```

## 打包

```bat
python build_exe.py --clean
```

产物：`..\exe\Aperture.exe`（单文件，约 26MB）。

打包注意：`rawpy.enhance` 会 import imageio，而 imageio 在 PyInstaller 静态分析下会把
torch / scipy / pandas / matplotlib 整条链拖进来，导致 exe 从 26MB 暴涨到 270MB。
`build_exe.py` 已显式排除这些模块，**新增依赖时不要删掉 exclude 列表**。

## 自测脚本（tools\）

| 脚本 | 用途 |
| --- | --- |
| `gui_smoke_test.py` | 真实创建窗口，跑完「扫描 → 后台线程 → 队列 → 表格/进度 → 完成弹窗」全链路 |
| `verify_output.py` | 校验输出 JPG 的尺寸、EXIF 完整性，并与机身原片做像素比对 |
| `probe_rawpy.py` | rawpy 解码参数与机身原片差异对照 |
| `probe_exif.py` / `probe_exif2.py` / `probe_exif3.py` | EXIF 提取 → 重建 → 写回 JPEG 的链路排查 |
| `probe_tone.py` | 白平衡 / 提亮参数组合与机身原片的 PSNR 对照 |
| `make_icon.py` | 生成 assets\app.ico |

## 扩展支持的 RAW 格式

扩展名白名单在 `nef2jpg/core.py`：

```python
RAW_EXTENSIONS = (".nef", ".nrw", ".dng", ".arw", ".cr2", ".cr3", ".raf", ".orf",
                  ".rw2", ".pef", ".srw", ".x3f", ".3fr", ".fff", ".iiq", ".mrw", ".raw")
```

加一行即可支持新的容器；底层 LibRaw 0.22 已覆盖约 150 个机型。
