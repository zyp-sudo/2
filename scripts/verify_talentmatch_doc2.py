# -*- coding: utf-8 -*-
from collections import Counter
from docx import Document
from pathlib import Path

p = Path(r"C:\Users\34254\Desktop\talentmatch_总文档.docx")
d = Document(str(p))
texts = [x.text.strip() for x in d.paragraphs if x.text.strip()]
blob = "\n".join(texts)

checks = ["546", "67%", "XH-202621", "[规划中]", "[待开发]", "已知局限", "0.8125", "Meituan Careers", "摘要", "Abstract", "87%", "图3-1", "图5-1"]
for k in checks:
    print(f"{'OK' if k in blob else 'MISS'}\t{k}")

chap = [t for t in texts if t.startswith("第") and "章" in t[:8] and len(t) < 40]
print("chapter_headings_count", len(chap))
print(Counter(chap))

# style spot-check first body-like paragraph after 摘要
for i, t in enumerate(texts[:80]):
    if "本文面向" in t or "TalentMatch" in t and "平台" in t:
        print("sample_body", t[:60])
        break

print("tables", len(d.tables), "images", len(d.inline_shapes), "chars", len(blob))
print("has_duplicate_ch1", chap.count("第1章 项目概述") if chap else "n/a")
