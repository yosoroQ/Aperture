import re
from pathlib import Path

html = Path(r"C:\Users\yo\Desktop\新建文件夹 (2)\Aperture\code\_build\Aperture\xref-Aperture.html").read_text(
    encoding="utf-8", errors="ignore")

for mod in ("torch", "scipy", "pandas", "imageio", "skimage", "matplotlib"):
    m = re.search(r'<a name="\'?' + mod + r'\'?">(.{0,1200}?)</div>', html, re.S)
    if not m:
        print(mod, "-> not found")
        continue
    txt = re.sub(r"<.*?>", " ", m.group(1))
    txt = re.sub(r"\s+", " ", txt).strip()
    print(f"{mod} => {txt[:320]}")
    print()
