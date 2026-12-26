# Aperture

**Batch-convert camera RAW files to JPEG.** A single-file, no-install Windows desktop app.

Aperture turns the RAW files from **any** camera brand into high-quality JPEGs — Nikon, Sony,
Canon, Fujifilm, Olympus, Panasonic, Pentax, Samsung, Leica, Hasselblad, Sigma, Phase One and
more — while keeping every EXIF shooting parameter intact.

[中文文档](README.zh-CN.md)

Technical write-up (deep dive into EXIF reconstruction, LibRaw quirks, packaging): **[BLOG.md](BLOG.md)** · single-page HTML: **[BLOG.html](BLOG.html)**

![Aperture desktop app](screenshot/aperture.png)

---

## Why "Aperture"?

RAW is the negative; JPEG is the print. **Aperture** is the camera's iris — the place where
light is shaped before it reaches the sensor, and the place where a negative becomes a
print. Same idea, one click.

---

## Download

**Windows x64 — [⬇ Aperture.exe](https://github.com/yosoroQ/Aperture/releases/download/v1.0.1/Aperture.exe) (25.9 MB)**

Also available from the [Releases page](https://github.com/yosoroQ/Aperture/releases).

No installer, no Python, no runtime — download it, double-click it, done.

---

## Features

| | |
| --- | --- |
| **Every RAW format** | Not just Nikon. See the format table below. |
| **No quality loss** | Default JPEG **quality 100 + 4:4:4** (no chroma subsampling). |
| **EXIF preserved** | Camera, lens, aperture, shutter, ISO, focal length, timestamp and GPS all carried over. |
| **Camera-matched framing** | Optionally crops to the exact framing of the camera's own in-body JPEG. |
| **Two modes** | ① Full decode (LibRaw re-develops the negative) ② Embedded-print extraction (pixel-identical to the camera JPEG, ~9× faster) |
| **Batch & live feedback** | Progress bar, per-file status table, running log, stop at any time. |
| **Zero install** | One `.exe`, no Python, no runtime, no installer. |
| **CLI included** | The same binary also works from cmd / PowerShell / scripts. |

---

## Supported input formats

Aperture converts **every RAW container LibRaw 0.22 can decode**, so it covers roughly 150
camera models across all major brands:

| Brand | Extensions | Typical models |
| --- | --- | --- |
| **Nikon** | `.NEF` `.NRW` | D90, D750, Z6/Z7, Z8, Coolpix A… |
| **Sony** | `.ARW` `.SRF` `.SR2` | A7 III/IV, A9, α6000, RX100… |
| **Canon** | `.CR2` `.CR3` | EOS R/R5/R6, 5D/6D/7D, M50… |
| **Fujifilm** | `.RAF` | X-T3/T4/T5, X-H1, X-Pro3, GFX… |
| **Olympus / OM System** | `.ORF` `.ORW` | E-M1 II/III, E-M10, OM-1… |
| **Panasonic / Leica** | `.RW2` `.RAW` `.RWL` `.RW1` | S1/S5/R5, G9, M10/M11… |
| **Pentax / Ricoh** | `.PEF` `.DNG` | K-1/K-3, K-70, GR III… |
| **Samsung** | `.SRW` | NX1, NX500, NX300… |
| **Leica** | `.DNG` `.RWL` `.RW1` | M10/Q/SL2, CL, TL… |
| **Hasselblad / Leaf** | `.3FR` `.FFF` | X1D, 907X, CFII… |
| **Sigma** | `.X3F` | SD1 Merrill, dp2 Quattro… |
| **Phase One / Sinar** | `.IIQ` | IQ140/180/3… |
| **Konica Minolta** | `.MRW` | DiMAGE A1/A2… |
| **Adobe DNG** | `.DNG` | Used by Apple ProRAW conversions, Leica, Ricoh, drone cameras, and many others |
| **DJI / drone cameras** | `.DNG` | Phantom, Mavic, Air series… |

**How detection works:** Aperture picks up files by extension, so you can simply drop a mixed
folder (e.g. `NEF + ARW + CR3 + DNG`) into the input directory and convert them all in one run.

> The whitelist lives in `code/nef2jpg/core.py` → `RAW_EXTENSIONS`. Adding one more extension
> is a one-line change.

---

## Use it

Pick **输入文件夹** (the folder holding your RAW files), pick **输出文件夹**, then press
**▶ 开始转换**. Progress, per-file status and a log update in real time.

| Option | Default | What it does |
| --- | --- | --- |
| 转换模式 (Mode) | 完整解码 | `完整解码` — LibRaw re-develops the RAW (white balance / colour space tunable).<br>`内嵌原片直取` — pulls the camera's own JPEG straight out of the RAW file; identical to the in-body JPEG, ~9× faster. |
| JPEG 质量 | 100 | 100 = virtually lossless. Drop to 95/90 for smaller files. |
| 白平衡 | 相机白平衡 | As-shot / Auto / Daylight. |
| 色彩空间 | sRGB | sRGB or AdobeRGB. |
| 保留 EXIF | 开 | Copy the shooting parameters into the JPEG. |
| 匹配机身原片尺寸 | 开 | Crop to the camera's own framing. |
| 自动提亮 | 开 | Shadow lift; turn off for a more linear result. |
| 覆盖同名文件 | 开 | Otherwise existing files are skipped. |
| 扫描子文件夹 | 关 | Recurse into sub-directories. |
| 保留子目录结构 | 关 | Mirror the original folder tree in the output. |

---

## Command line

The same `.exe` doubles as a CLI (it attaches to your console, so Chinese output works in
`cmd` and in Windows Terminal):

```bat
Aperture.exe --cli "C:\Photos\100NCD90" "C:\Photos\CS"
```

```
--mode decode|embedded     decode = full develop, embedded = camera's own JPEG
--quality 1-100            JPEG quality (default 100)
--wb camera|auto|daylight  white balance
--color sRGB|AdobeRGB      colour space
--recursive                scan sub-directories
--keep-structure           mirror the source folder tree
--no-exif                  drop EXIF
--no-match-size            don't crop to the camera framing
--no-auto-bright           disable shadow lift
--no-overwrite             skip existing files
--optimize                 enable JPEG optimize (re-compresses; off by default)
```

Example — mixed-brand folder, quality 100, recursive:

```bat
Aperture.exe --cli "D:\Shootings\2026" "D:\Shootings\JPG" --recursive --quality 100
```

---

## Build from source

```bat
pip install -r code\requirements.txt
python code\build_exe.py --clean
```

Output: `exe/Aperture.exe` (single file).

**Project layout**

```
Aperture\
├── README.md               this file (English)
├── README.zh-CN.md         中文文档
├── LICENSE
├── screenshot\             产品截图
├── exe\Aperture.exe        ready-to-run binary
└── code\
    ├── main.py             entry point (GUI / CLI)
    ├── build_exe.py        PyInstaller packaging script
    ├── requirements.txt
    ├── assets\app.ico      aperture icon
    ├── nef2jpg\
    │   ├── core.py         conversion engine: scan / decode / encode / batch
    │   ├── exif.py         EXIF extraction & rebuild (pure Python, no deps)
    │   ├── gui.py          Tkinter desktop UI
    │   └── cli.py          command-line UI
    └── tools\              self-test & diagnostic scripts
```

### How it works

* **Decoding** — [LibRaw](https://www.libraw.us/) through `rawpy`. 16-bit pipeline, camera or
  auto/daylight white balance, sRGB or AdobeRGB output.
* **Encoding** — [Pillow](https://python-pillow.org/), quality 100 / 4:4:4 by default.
* **EXIF** — rawpy exposes no EXIF API, so `exif.py` implements a minimal TIFF/EXIF parser:
  it reads the NEF's IFD0 / ExifIFD / InteropIFD / GPSIFD, **recomputes every offset** and
  rebuilds a valid JPEG APP1 segment. Nikon files carry an XMP packet that overflows JPEG's
  64 KB APP1 limit, so oversized fields are dropped automatically.
* **Threading** — the GUI converts on a worker thread and pushes progress through a queue;
  the window never freezes.

### Packaging notes

PyInstaller is run with `--onefile --windowed --noupx`. One exclusion matters:
`rawpy.enhance` imports `imageio`, and imageio drags in `torch / scipy / pandas / matplotlib`
through static analysis — that alone inflated the binary from 26 MB to 270 MB, so `imageio`
and that dependency chain are excluded in `build_exe.py`.

---

## Test results

Test material: `100NCD90` — 23 Nikon D90 NEF files (+ 5 in-body JPEGs as reference).

| Metric | Result |
| --- | --- |
| Success rate | **23 / 23 (100 %)** |
| Output resolution | 4288 × 2848 — identical framing to the camera JPEG |
| Wall clock (full decode) | 32.9 s for 23 files |
| Wall clock (embedded extraction) | 3.4 s — ~9× faster |
| Output size | 399 MB (quality 100, 4:4:4) |
| EXIF | 24 top-level tags + 31 Exif sub-tags, GPS intact |

Every output was verified: size, EXIF (Make / Model / DateTimeOriginal / FNumber /
ExposureTime / ISO / FocalLength / GPS) and pixel comparison against the camera originals.

---

## FAQ

**Q: The colours don't match the camera's own JPEG.**
A: Nikon's Picture Control (and every other brand's tone curve) is proprietary and runs
inside the camera body. No third-party RAW decoder can reproduce it 1:1. Aperture renders a
faithful sRGB develop — or use **内嵌原片直取 / embedded mode**, which extracts the exact
JPEG the camera made (measured PSNR 42 dB).

**Q: Why are the files so large?**
A: That's the "no compression" mode working as intended: quality 100 + 4:4:4.
A 4288×2848 JPEG lands around 10–25 MB. Set quality to 95 or 90 for smaller files.

**Q: Does it modify my RAW files?**
A: Never. RAW files are opened read-only; only JPEGs are written to the output folder.

**Q: The `.exe` does nothing / is blocked.**
A: The binary is unsigned, so SmartScreen may warn once — choose *More info → Run anyway*.
You can also run it from a console with `--cli` to see the log.

---

## Credits & licences

* [LibRaw](https://www.libraw.us/) / rawpy — RAW decoding (LGPL 2.1)
* [Pillow](https://python-pillow.org/) — JPEG encoding (MIT-CMU)
* [NumPy](https://numpy.org/) — array maths (BSD-3-Clause)
* Tkinter — GUI (Python standard library)
* [PyInstaller](https://pyinstaller.org/) — packaging

Released under the [MIT License](LICENSE).
