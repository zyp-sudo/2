from pathlib import Path
from html import escape
import re

from docx import Document
from docx.oxml.ns import qn


DOCX = Path(r"D:\2\TalentMatch2_仅第六章测试内容版_正文及图片优化定稿版.docx")
OUT_DIR = Path(r"D:\2\.tmp\chapter6_polish\html-preview")
OUT_DIR.mkdir(parents=True, exist_ok=True)

doc = Document(DOCX)
shape_sizes = [(s.width / 914400, s.height / 914400) for s in doc.inline_shapes]
shape_cursor = 0
body = []

for paragraph in doc.paragraphs:
    text = paragraph.text.strip()
    blips = paragraph._element.xpath(".//a:blip")
    if blips:
        items = []
        for blip in blips:
            rid = blip.get(qn("r:embed"))
            part = doc.part.related_parts[rid]
            ext = part.content_type.split("/")[-1].replace("jpeg", "jpg")
            filename = f"image-{shape_cursor + 1:02d}.{ext}"
            (OUT_DIR / filename).write_bytes(part.blob)
            width, height = shape_sizes[shape_cursor]
            items.append(
                f'<img src="{filename}" style="width:{width:.3f}in;height:{height:.3f}in" alt="测试证据图">'
            )
            shape_cursor += 1
        body.append(f'<div class="figures figures-{len(items)}">' + "".join(items) + "</div>")
        continue
    if not text:
        continue
    if re.match(r"^6(?:\.\d+)*\s+", text):
        level = min(text.count(".") + 1, 4)
        body.append(f'<h{level}>{escape(text)}</h{level}>')
    elif text.startswith("图 6-"):
        body.append(f'<p class="caption">{escape(text)}</p>')
    else:
        body.append(f'<p>{escape(text)}</p>')

html = f'''<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<style>
@page {{ size: Letter; margin: 0.85in 1.02in 0.85in 1.10in; }}
* {{ box-sizing: border-box; }}
body {{ margin: 0; color: #111; font-family: "Times New Roman", "SimSun", serif; font-size: 12pt; }}
p {{ margin: 0; text-align: justify; text-indent: 2em; line-height: 1.5; orphans: 2; widows: 2; }}
h1, h2, h3, h4 {{ font-family: "Times New Roman", "SimHei", sans-serif; font-size: 12pt; font-weight: 700; margin: 6pt 0 3pt; break-after: avoid; }}
h1 {{ text-align: center; margin-top: 0; }}
.caption {{ text-align: center; text-indent: 0; margin: 3pt 0 6pt; line-height: 1.3; break-before: avoid; }}
.figures {{ text-align: center; margin: 6pt 0; break-inside: avoid; line-height: 0; }}
.figures img {{ object-fit: contain; display: inline-block; vertical-align: top; max-width: 100%; }}
.figures-3 {{ display: grid; grid-template-columns: 1.60in 4.35in; gap: 0.08in; justify-content: center; align-items: start; }}
.figures-3 img:nth-child(3) {{ grid-column: 1 / span 2; justify-self: center; margin-top: 0.08in; }}
.figures-2 img {{ display: block; margin: 0.04in auto; }}
</style>
</head>
<body>{''.join(body)}</body>
</html>'''

(OUT_DIR / "preview.html").write_text(html, encoding="utf-8")
print(OUT_DIR / "preview.html")
