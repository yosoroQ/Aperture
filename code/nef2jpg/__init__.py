"""Aperture —— 相机原始格式（NEF/ARW/CR2/CR3/RAF/DNG…）批量转 JPG 工具包。

模块结构:
    core   -- 转换引擎（扫描 / 解码 / 编码 / 批处理）
    exif   -- EXIF 提取与写出（纯 Python，无第三方依赖）
    gui    -- Tkinter 桌面界面
    cli    -- 命令行界面
"""

__version__ = "1.0.0"
__all__ = ["core", "exif", "cli", "gui"]
