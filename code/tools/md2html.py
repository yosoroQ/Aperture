"""把 Markdown 技术文档转成自包含的单页 HTML（图片内嵌为 base64）。

用法:
    python tools/md2html.py BLOG.md BLOG.html
"""
from __future__ import annotations

import base64
import mimetypes
import re
import sys
from pathlib import Path

import markdown

try:
    from pygments.formatters import HtmlFormatter
    PYGMENTS = True
except ImportError:          # pragma: no cover
    PYGMENTS = False


CSS = """
:root{
  --bg:#f2f3f5; --bg-soft:#fafbfc; --panel:#ffffff; --line:#d9dee5;
  --text:#1f2937; --muted:#5b6472; --accent:#0e8a5f; --blue:#2563eb;
  --amber:#b45309; --red:#c41b2a; --code-bg:#f6f8fa;
}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{
  margin:0; background:var(--bg); color:var(--text);
  font-family:"Microsoft YaHei","Segoe UI",system-ui,-apple-system,sans-serif;
  font-size:15.5px; line-height:1.85;
}
.layout{display:flex; align-items:flex-start; max-width:1500px; margin:0 auto;}
/* ---------- 侧边目录 ---------- */
.toc{
  position:sticky; top:0; width:290px; flex:0 0 290px; height:100vh;
  overflow-y:auto; padding:28px 18px 40px 24px; border-right:1px solid var(--line);
  background:var(--bg-soft);
}
.toc h2{
  font-size:13px; letter-spacing:.14em; text-transform:uppercase; color:var(--muted);
  margin:0 0 14px; font-weight:700;
}
.toc ul{list-style:none; margin:0; padding-left:0; counter-reset:s}
.toc ul ul{padding-left:14px; border-left:1px solid var(--line); margin-top:4px}
.toc li{margin:2px 0}
.toc a{
  display:block; color:var(--muted); text-decoration:none; font-size:13.5px;
  padding:5px 9px; border-radius:6px; line-height:1.5;
}
.toc a:hover{color:var(--text); background:#e7ebf1}
.toc a.active{color:var(--accent); background:#e6f4ee; font-weight:600}
.toc .meta{font-size:12.5px; color:var(--muted); margin-top:18px; line-height:1.8}
.toc .meta b{color:var(--text); font-weight:600}
/* ---------- 正文 ---------- */
.main{flex:1; min-width:0; padding:44px 56px 120px}
header.doc{border-bottom:1px solid var(--line); padding-bottom:22px; margin-bottom:34px}
header.doc h1{font-size:31px; line-height:1.35; margin:0 0 14px; font-weight:700}
header.doc .sub{color:var(--muted); font-size:14px}
header.doc .tags{margin-top:14px}
header.doc .tags span{
  display:inline-block; margin:0 6px 6px 0; padding:2px 10px; border-radius:20px;
  background:#eef1f5; border:1px solid var(--line); color:var(--muted); font-size:12px;
}
h1,h2,h3,h4{line-height:1.4; scroll-margin-top:20px}
h2{
  font-size:23px; margin:52px 0 18px; padding-bottom:10px;
  border-bottom:1px solid var(--line); font-weight:700;
}
h2::before{content:"§ "; color:var(--blue); font-weight:400}
h3{font-size:18.5px; margin:34px 0 12px; color:#1d4fd8; font-weight:700}
h4{font-size:16px; margin:24px 0 10px; color:var(--muted)}
p{margin:14px 0}
a{color:var(--blue); text-decoration:none; border-bottom:1px dotted #b6c7e8}
a:hover{color:var(--accent); border-bottom-color:var(--accent)}
ul,ol{padding-left:26px}
li{margin:7px 0}
strong{color:#111827}
code{
  background:#eef1f5; color:#0b4fa5; padding:2px 6px; border-radius:4px;
  font-family:"Cascadia Mono",Consolas,monospace; font-size:13.2px;
}
pre{
  background:var(--code-bg); border:1px solid var(--line); border-radius:9px;
  padding:16px 18px; overflow-x:auto; margin:18px 0; line-height:1.62;
}
pre code{background:none; color:inherit; padding:0; font-size:13.1px}
blockquote{
  margin:20px 0; padding:12px 18px; border-left:3px solid var(--blue);
  background:#f0f4fb; border-radius:0 8px 8px 0; color:#3a4658;
}
blockquote p{margin:8px 0}
table{
  width:100%; border-collapse:collapse; margin:20px 0; font-size:13.8px;
  background:var(--panel); border:1px solid var(--line); border-radius:8px; overflow:hidden;
}
th{background:#eaeef4; color:#1f2937; text-align:left; font-weight:700}
th,td{padding:9px 13px; border-bottom:1px solid var(--line); vertical-align:top}
tr:last-child td{border-bottom:none}
tbody tr:hover{background:#f3f6fb}
img{
  max-width:100%; display:block; margin:22px auto; border-radius:10px;
  border:1px solid var(--line); background:#ffffff;
}
hr{border:none; border-top:1px solid var(--line); margin:38px 0}
.anchor{color:var(--muted); font-size:.72em; margin-left:.45em; opacity:0; transition:opacity .15s}
h2:hover .anchor,h3:hover .anchor{opacity:1}
footer.doc{margin-top:64px; padding-top:20px; border-top:1px solid var(--line); color:var(--muted); font-size:13px}
@media (max-width:960px){
  .layout{flex-direction:column}
  .toc{position:static; width:100%; flex:none; height:auto; border-right:none; border-bottom:1px solid var(--line)}
  .main{padding:26px 18px 80px}
  header.doc h1{font-size:25px}
}
@media print{
  body{background:#fff; color:#111}
  .toc{display:none}
  pre{background:#f4f6fa}
}
"""


def strip_front_matter(text: str) -> tuple[str, dict]:
    """拆出 YAML front matter。"""
    meta: dict = {}
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if m:
        for line in m.group(1).splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                v = v.strip().strip('"').strip("'")
                meta[k.strip()] = v
        text = text[m.end():]
    return text, meta


def inline_images(md_text: str, base: Path) -> str:
    """把本地图片替换成 base64 data URI，保证单文件自包含。"""

    def repl(match: re.Match) -> str:
        alt, src = match.group(1), match.group(2)
        if src.startswith(("http://", "https://", "data:")):
            return match.group(0)
        p = (base / src).resolve()
        if not p.exists():
            return match.group(0)
        mime = mimetypes.guess_type(p.name)[0] or "image/png"
        data = base64.b64encode(p.read_bytes()).decode("ascii")
        return f'![{alt}](data:{mime};base64,{data})'

    return re.sub(r"!\[([^\]]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)", repl, md_text)


def build(src: Path, dst: Path) -> None:
    raw = src.read_text(encoding="utf-8")
    text, meta = strip_front_matter(raw)
    # 从第一个 H1 提取标题，随后去掉它（页头已经渲染过一次）
    h1 = ""
    m1 = re.match(r"^\s*#\s+([^\n]+)", text)
    if m1:
        h1 = m1.group(1).strip()
    text = re.sub(r"^\s*#\s+[^\n]*\n+", "", text, count=1)
    text = inline_images(text, src.parent)

    extensions = ["extra", "tables", "fenced_code", "toc", "attr_list", "sane_lists"]
    extension_configs = {
        "toc": {"title": "", "permalink": "&#182;",
                "permalink_class": "anchor", "toc_depth": "2-3"},
    }
    if PYGMENTS:
        extensions.append("codehilite")
        extension_configs["codehilite"] = {"css_class": "codehilite",
                                            "guess_lang": False, "linenums": False}

    md = markdown.Markdown(extensions=extensions, extension_configs=extension_configs,
                            output_format="html5")
    body = md.convert(text)
    toc = md.toc

    pyg_css = ""
    if PYGMENTS:
        formatter = HtmlFormatter(style="friendly", noclasses=False)
        pyg_css = formatter.get_style_defs(".codehilite")

    title = meta.get("title", h1 or src.stem)
    subtitle = meta.get("description", "")
    date = meta.get("date", "")
    tags = [t.strip() for t in meta.get("tags", "").split(",") if t.strip()]

    tag_html = "".join(f"<span>{t}</span>" for t in tags)
    sub = subtitle or "技术文档"
    if date:
        sub += f"　·　{date}"

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>{CSS}\n{pyg_css}</style>
</head>
<body>
<div class="layout">
  <nav class="toc">
    <h2>目录</h2>
    {toc}
    <div class="meta">
      <b>Aperture</b><br>
      相机 RAW 批量转换器<br>
      源码 · 单文件 exe · 技术文档
    </div>
  </nav>
  <main class="main">
    <header class="doc">
      <h1>{title}</h1>
      <div class="sub">{sub}</div>
      <div class="tags">{tag_html}</div>
    </header>
    {body}
    <footer class="doc">
      Aperture · 技术文档 · 源码与单文件版见
      <a href="https://github.com/yosoroQ/Aperture">github.com/yosoroQ/Aperture</a>
    </footer>
  </main>
</div>
<script>
(function(){{
  var links=[].slice.call(document.querySelectorAll('.toc a'));
  var secs=[].slice.call(document.querySelectorAll('main h2, main h3'));
  function onScroll(){{
    var y=window.scrollY+120, cur=null;
    secs.forEach(function(s){{ if(s.offsetTop<=y) cur=s.id; }});
    links.forEach(function(a){{
      a.classList.toggle('active', a.getAttribute('href')==='#'+cur);
    }});
  }}
  window.addEventListener('scroll', onScroll, {{passive:true}});
  onScroll();
}})();
</script>
</body>
</html>
"""
    dst.write_text(html, encoding="utf-8")
    print(f"written: {dst}  {dst.stat().st_size/1024:.0f} KB")


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[2]
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else root / "BLOG.md"
    dst = Path(sys.argv[2]) if len(sys.argv) > 2 else root / "BLOG.html"
    build(src, dst)
