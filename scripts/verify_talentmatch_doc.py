# -*- coding: utf-8 -*-
from docx import Document
from pathlib import Path

p = Path(r"C:\Users\34254\Desktop\talentmatch_总文档.docx")
print("exists", p.exists(), "size_kb", round(p.stat().st_size / 1024, 1) if p.exists() else 0)
d = Document(str(p))
texts = [x.text for x in d.paragraphs if x.text.strip()]
print("paragraphs", len(d.paragraphs), "nonempty", len(texts))
print("tables", len(d.tables))
print("inline_shapes", len(d.inline_shapes))
blob = "\n".join(texts)
for k in ["546", "67%", "XH-202621", "[规划中]", "已知局限", "0.8125", "Meituan Careers", "摘要", "Abstract", "87%"]:
    print(("OK" if k in blob else "MISS"), k)
print("headings:")
for t in texts:
    if t.startswith("第") and "章" in t[:6]:
        print(" -", t)
    if t.startswith("附录") and len(t) < 40:
        print(" -", t)
print("em", blob.count("—"), "en", blob.count("–"))
print("chars", sum(len(t) for t in texts))
# section margins
sec = d.sections[0]
print("margins_cm", round(sec.top_margin.cm, 2), round(sec.bottom_margin.cm, 2), round(sec.left_margin.cm, 2), round(sec.right_margin.cm, 2))
