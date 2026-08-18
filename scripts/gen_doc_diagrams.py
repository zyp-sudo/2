# -*- coding: utf-8 -*-
from pathlib import Path
import math
from PIL import Image, ImageDraw, ImageFont

out = Path(r"C:\Users\34254\Desktop\talentmatch_总文档_assets\diagrams")
edit = Path(r"C:\Users\34254\Desktop\talentmatch_总文档_assets\editable")
out.mkdir(parents=True, exist_ok=True)
edit.mkdir(parents=True, exist_ok=True)

font_paths = [
    r"C:\Windows\Fonts\simhei.ttf",
    r"C:\Windows\Fonts\msyh.ttc",
    r"C:\Windows\Fonts\simsun.ttc",
]
fp = next((p for p in font_paths if Path(p).exists()), None)


def font(size: int):
    if fp:
        return ImageFont.truetype(fp, size)
    return ImageFont.load_default()


def box(draw, xy, text, fill="#FFFFFF", outline="#1A1A1A"):
    x1, y1, x2, y2 = xy
    draw.rectangle(xy, fill=fill, outline=outline, width=2)
    f = font(18)
    lines = text.split("\n")
    total_h = len(lines) * 24
    ty = y1 + (y2 - y1 - total_h) // 2
    for i, line in enumerate(lines):
        bbox = draw.textbbox((0, 0), line, font=f)
        w = bbox[2] - bbox[0]
        tx = x1 + (x2 - x1 - w) // 2
        draw.text((tx, ty + i * 24), line, fill="#111111", font=f)


def arrow(draw, start, end):
    draw.line([start, end], fill="#333333", width=2)
    x1, y1 = start
    x2, y2 = end
    ang = math.atan2(y2 - y1, x2 - x1)
    for da in (2.5, -2.5):
        ax = x2 - 12 * math.cos(ang + da * 0.25)
        ay = y2 - 12 * math.sin(ang + da * 0.25)
        draw.line([(x2, y2), (ax, ay)], fill="#333333", width=2)


# 1 Architecture
W, H = 1400, 900
img = Image.new("RGB", (W, H), "#FAFAFA")
d = ImageDraw.Draw(img)
d.text((40, 30), "TalentMatch 总体架构示意图", fill="#111", font=font(28))
d.text((40, 70), "示意用途 · 便于后续修改", fill="#555", font=font(16))
layers = [
    (100, 120, 1300, 220, "用户交互与可视化层\nReact 19 + TypeScript + Vite"),
    (100, 260, 1300, 360, "API 网关与文件解析层\nExpress（端口 3000）"),
    (100, 400, 640, 520, "业务服务层\nFastAPI（端口 8080）"),
    (760, 400, 1300, 520, "分析服务层\nJDK 21 Java（端口 8081）"),
    (100, 560, 1300, 700, "多模存储层\nMySQL · Elasticsearch · Neo4j · Milvus"),
    (100, 740, 1300, 850, "数据生产与离线计算\n采集 / ETL / 图谱构建 / 评测脚本"),
]
for item in layers:
    box(d, item[:4], item[4])
for y in (240, 380, 540, 720):
    arrow(d, (700, y - 20), (700, y))
img.save(out / "architecture.png")
(edit / "architecture.svg").write_text(
    """<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="1400" height="900" viewBox="0 0 1400 900">
  <rect width="1400" height="900" fill="#FAFAFA"/>
  <text x="40" y="50" font-size="28" fill="#111" font-family="SimHei, Microsoft YaHei, sans-serif">TalentMatch 总体架构示意图</text>
  <text x="40" y="78" font-size="16" fill="#555" font-family="SimHei, Microsoft YaHei, sans-serif">示意用途 · 可直接用矢量软件编辑</text>
  <rect x="100" y="120" width="1200" height="100" fill="#fff" stroke="#1A1A1A" stroke-width="2"/>
  <text x="700" y="175" text-anchor="middle" font-size="20" font-family="SimHei, Microsoft YaHei, sans-serif">用户交互与可视化层 · React 19 + TypeScript + Vite</text>
  <rect x="100" y="260" width="1200" height="100" fill="#fff" stroke="#1A1A1A" stroke-width="2"/>
  <text x="700" y="315" text-anchor="middle" font-size="20" font-family="SimHei, Microsoft YaHei, sans-serif">API 网关与文件解析层 · Express（端口 3000）</text>
  <rect x="100" y="400" width="540" height="120" fill="#fff" stroke="#1A1A1A" stroke-width="2"/>
  <text x="370" y="465" text-anchor="middle" font-size="20" font-family="SimHei, Microsoft YaHei, sans-serif">FastAPI 业务服务（8080）</text>
  <rect x="760" y="400" width="540" height="120" fill="#fff" stroke="#1A1A1A" stroke-width="2"/>
  <text x="1030" y="465" text-anchor="middle" font-size="20" font-family="SimHei, Microsoft YaHei, sans-serif">Java 分析服务（8081）</text>
  <rect x="100" y="560" width="1200" height="140" fill="#fff" stroke="#1A1A1A" stroke-width="2"/>
  <text x="700" y="635" text-anchor="middle" font-size="20" font-family="SimHei, Microsoft YaHei, sans-serif">MySQL · Elasticsearch · Neo4j · Milvus</text>
  <rect x="100" y="740" width="1200" height="110" fill="#fff" stroke="#1A1A1A" stroke-width="2"/>
  <text x="700" y="800" text-anchor="middle" font-size="20" font-family="SimHei, Microsoft YaHei, sans-serif">采集 / ETL / 图谱构建 / 评测脚本</text>
  <line x1="700" y1="220" x2="700" y2="260" stroke="#333" stroke-width="2"/>
  <line x1="700" y1="360" x2="700" y2="400" stroke="#333" stroke-width="2"/>
  <line x1="700" y1="520" x2="700" y2="560" stroke="#333" stroke-width="2"/>
  <line x1="700" y1="700" x2="700" y2="740" stroke="#333" stroke-width="2"/>
</svg>
""",
    encoding="utf-8",
)

# 2 Data flow
img2 = Image.new("RGB", (1400, 700), "#FAFAFA")
d2 = ImageDraw.Draw(img2)
d2.text((40, 30), "TalentMatch 主数据流示意图", fill="#111", font=font(28))
steps = [
    (60, 180, 260, 320, "多源采集"),
    (320, 180, 520, 320, "ETL清洗\n质量评分"),
    (580, 180, 780, 320, "岗位归一\n技能抽取"),
    (840, 180, 1040, 320, "图谱构建\n版本产物"),
    (1100, 180, 1340, 320, "在线检索\n匹配评估"),
]
for s in steps:
    box(d2, s[:4], s[4])
for i in range(4):
    arrow(d2, (steps[i][2] + 5, 250), (steps[i + 1][0] - 5, 250))
stores = [
    (200, 420, 450, 560, "MySQL\n业务数据"),
    (500, 420, 750, 560, "Elasticsearch\n检索聚合"),
    (800, 420, 1050, 560, "Neo4j\n能力图谱"),
    (1100, 420, 1340, 560, "Milvus\n向量检索"),
]
for s in stores:
    box(d2, s[:4], s[4], fill="#F5F5F5")
arrow(d2, (720, 320), (325, 420))
arrow(d2, (720, 320), (625, 420))
arrow(d2, (720, 320), (925, 420))
arrow(d2, (1220, 320), (1220, 420))
img2.save(out / "data_pipeline.png")
(edit / "data_pipeline.svg").write_text(
    """<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="1400" height="700" viewBox="0 0 1400 700">
  <rect width="1400" height="700" fill="#FAFAFA"/>
  <text x="40" y="50" font-size="28" fill="#111" font-family="SimHei, Microsoft YaHei, sans-serif">TalentMatch 主数据流示意图</text>
  <rect x="60" y="180" width="200" height="140" fill="#fff" stroke="#1A1A1A" stroke-width="2"/>
  <text x="160" y="255" text-anchor="middle" font-size="20" font-family="SimHei, Microsoft YaHei, sans-serif">多源采集</text>
  <rect x="320" y="180" width="200" height="140" fill="#fff" stroke="#1A1A1A" stroke-width="2"/>
  <text x="420" y="245" text-anchor="middle" font-size="18" font-family="SimHei, Microsoft YaHei, sans-serif">ETL清洗</text>
  <text x="420" y="275" text-anchor="middle" font-size="18" font-family="SimHei, Microsoft YaHei, sans-serif">质量评分</text>
  <rect x="580" y="180" width="200" height="140" fill="#fff" stroke="#1A1A1A" stroke-width="2"/>
  <text x="680" y="245" text-anchor="middle" font-size="18" font-family="SimHei, Microsoft YaHei, sans-serif">岗位归一</text>
  <text x="680" y="275" text-anchor="middle" font-size="18" font-family="SimHei, Microsoft YaHei, sans-serif">技能抽取</text>
  <rect x="840" y="180" width="200" height="140" fill="#fff" stroke="#1A1A1A" stroke-width="2"/>
  <text x="940" y="245" text-anchor="middle" font-size="18" font-family="SimHei, Microsoft YaHei, sans-serif">图谱构建</text>
  <text x="940" y="275" text-anchor="middle" font-size="18" font-family="SimHei, Microsoft YaHei, sans-serif">版本产物</text>
  <rect x="1100" y="180" width="240" height="140" fill="#fff" stroke="#1A1A1A" stroke-width="2"/>
  <text x="1220" y="245" text-anchor="middle" font-size="18" font-family="SimHei, Microsoft YaHei, sans-serif">在线检索</text>
  <text x="1220" y="275" text-anchor="middle" font-size="18" font-family="SimHei, Microsoft YaHei, sans-serif">匹配评估</text>
  <line x1="260" y1="250" x2="320" y2="250" stroke="#333" stroke-width="2"/>
  <line x1="520" y1="250" x2="580" y2="250" stroke="#333" stroke-width="2"/>
  <line x1="780" y1="250" x2="840" y2="250" stroke="#333" stroke-width="2"/>
  <line x1="1040" y1="250" x2="1100" y2="250" stroke="#333" stroke-width="2"/>
  <rect x="200" y="420" width="250" height="140" fill="#F5F5F5" stroke="#1A1A1A" stroke-width="2"/>
  <text x="325" y="490" text-anchor="middle" font-size="18" font-family="SimHei, Microsoft YaHei, sans-serif">MySQL</text>
  <rect x="500" y="420" width="250" height="140" fill="#F5F5F5" stroke="#1A1A1A" stroke-width="2"/>
  <text x="625" y="490" text-anchor="middle" font-size="18" font-family="SimHei, Microsoft YaHei, sans-serif">Elasticsearch</text>
  <rect x="800" y="420" width="250" height="140" fill="#F5F5F5" stroke="#1A1A1A" stroke-width="2"/>
  <text x="925" y="490" text-anchor="middle" font-size="18" font-family="SimHei, Microsoft YaHei, sans-serif">Neo4j</text>
  <rect x="1100" y="420" width="240" height="140" fill="#F5F5F5" stroke="#1A1A1A" stroke-width="2"/>
  <text x="1220" y="490" text-anchor="middle" font-size="18" font-family="SimHei, Microsoft YaHei, sans-serif">Milvus</text>
</svg>
""",
    encoding="utf-8",
)

# 3 Match flow
img3 = Image.new("RGB", (1200, 800), "#FAFAFA")
d3 = ImageDraw.Draw(img3)
d3.text((40, 30), "人岗匹配与证据约束流程示意图", fill="#111", font=font(28))
boxes = [
    (400, 80, 800, 160, "上传简历 / 选择目标岗位"),
    (400, 200, 800, 280, "解析简历要素\n（PDF/Word/文本）"),
    (400, 320, 800, 400, "规则评分 + 可选模型增强"),
    (150, 460, 450, 560, "输出匹配分\n优势与缺口"),
    (750, 460, 1050, 560, "证据绑定\n低置信度拦截"),
    (400, 620, 800, 720, "人工复核 / 评估历史"),
]
for b in boxes:
    box(d3, b[:4], b[4])
arrow(d3, (600, 160), (600, 200))
arrow(d3, (600, 280), (600, 320))
arrow(d3, (500, 400), (300, 460))
arrow(d3, (700, 400), (900, 460))
arrow(d3, (300, 560), (600, 620))
arrow(d3, (900, 560), (600, 620))
img3.save(out / "match_flow.png")
(edit / "match_flow.svg").write_text(
    """<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="800" viewBox="0 0 1200 800">
  <rect width="1200" height="800" fill="#FAFAFA"/>
  <text x="40" y="50" font-size="28" fill="#111" font-family="SimHei, Microsoft YaHei, sans-serif">人岗匹配与证据约束流程示意图</text>
  <rect x="400" y="80" width="400" height="80" fill="#fff" stroke="#1A1A1A" stroke-width="2"/>
  <text x="600" y="128" text-anchor="middle" font-size="18" font-family="SimHei, Microsoft YaHei, sans-serif">上传简历 / 选择目标岗位</text>
  <rect x="400" y="200" width="400" height="80" fill="#fff" stroke="#1A1A1A" stroke-width="2"/>
  <text x="600" y="248" text-anchor="middle" font-size="18" font-family="SimHei, Microsoft YaHei, sans-serif">解析简历要素（PDF/Word/文本）</text>
  <rect x="400" y="320" width="400" height="80" fill="#fff" stroke="#1A1A1A" stroke-width="2"/>
  <text x="600" y="368" text-anchor="middle" font-size="18" font-family="SimHei, Microsoft YaHei, sans-serif">规则评分 + 可选模型增强</text>
  <rect x="150" y="460" width="300" height="100" fill="#fff" stroke="#1A1A1A" stroke-width="2"/>
  <text x="300" y="515" text-anchor="middle" font-size="18" font-family="SimHei, Microsoft YaHei, sans-serif">匹配分 / 优势与缺口</text>
  <rect x="750" y="460" width="300" height="100" fill="#fff" stroke="#1A1A1A" stroke-width="2"/>
  <text x="900" y="515" text-anchor="middle" font-size="18" font-family="SimHei, Microsoft YaHei, sans-serif">证据绑定 / 低置信度拦截</text>
  <rect x="400" y="620" width="400" height="100" fill="#fff" stroke="#1A1A1A" stroke-width="2"/>
  <text x="600" y="675" text-anchor="middle" font-size="18" font-family="SimHei, Microsoft YaHei, sans-serif">人工复核 / 评估历史</text>
  <line x1="600" y1="160" x2="600" y2="200" stroke="#333" stroke-width="2"/>
  <line x1="600" y1="280" x2="600" y2="320" stroke="#333" stroke-width="2"/>
  <line x1="500" y1="400" x2="300" y2="460" stroke="#333" stroke-width="2"/>
  <line x1="700" y1="400" x2="900" y2="460" stroke="#333" stroke-width="2"/>
  <line x1="300" y1="560" x2="600" y2="620" stroke="#333" stroke-width="2"/>
  <line x1="900" y1="560" x2="600" y2="620" stroke="#333" stroke-width="2"/>
</svg>
""",
    encoding="utf-8",
)

# 4 KG relations
img4 = Image.new("RGB", (1100, 700), "#FAFAFA")
d4 = ImageDraw.Draw(img4)
d4.text((40, 30), "岗位能力图谱关系示意", fill="#111", font=font(28))
box(d4, (400, 80, 700, 180), "岗位 Role")
box(d4, (100, 320, 400, 420), "技能 Skill")
box(d4, (700, 320, 1000, 420), "能力维度\nCapability")
box(d4, (400, 520, 700, 620), "更细能力层级\nPART_OF")
arrow(d4, (450, 180), (300, 320))
d4.text((280, 240), "REQUIRES", fill="#111", font=font(16))
arrow(d4, (650, 180), (850, 320))
arrow(d4, (400, 370), (700, 370))
d4.text((500, 340), "BELONGS_TO", fill="#111", font=font(16))
arrow(d4, (850, 420), (600, 520))
img4.save(out / "kg_relations.png")
(edit / "kg_relations.svg").write_text(
    """<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="1100" height="700" viewBox="0 0 1100 700">
  <rect width="1100" height="700" fill="#FAFAFA"/>
  <text x="40" y="50" font-size="28" fill="#111" font-family="SimHei, Microsoft YaHei, sans-serif">岗位能力图谱关系示意</text>
  <rect x="400" y="80" width="300" height="100" fill="#fff" stroke="#1A1A1A" stroke-width="2"/>
  <text x="550" y="140" text-anchor="middle" font-size="20" font-family="SimHei, Microsoft YaHei, sans-serif">岗位 Role</text>
  <rect x="100" y="320" width="300" height="100" fill="#fff" stroke="#1A1A1A" stroke-width="2"/>
  <text x="250" y="380" text-anchor="middle" font-size="20" font-family="SimHei, Microsoft YaHei, sans-serif">技能 Skill</text>
  <rect x="700" y="320" width="300" height="100" fill="#fff" stroke="#1A1A1A" stroke-width="2"/>
  <text x="850" y="380" text-anchor="middle" font-size="20" font-family="SimHei, Microsoft YaHei, sans-serif">能力维度 Capability</text>
  <rect x="400" y="520" width="300" height="100" fill="#fff" stroke="#1A1A1A" stroke-width="2"/>
  <text x="550" y="580" text-anchor="middle" font-size="20" font-family="SimHei, Microsoft YaHei, sans-serif">PART_OF 层级</text>
  <line x1="450" y1="180" x2="300" y2="320" stroke="#333" stroke-width="2"/>
  <text x="280" y="250" font-size="16" font-family="SimHei, Microsoft YaHei, sans-serif">REQUIRES</text>
  <line x1="650" y1="180" x2="850" y2="320" stroke="#333" stroke-width="2"/>
  <line x1="400" y1="370" x2="700" y2="370" stroke="#333" stroke-width="2"/>
  <text x="480" y="355" font-size="16" font-family="SimHei, Microsoft YaHei, sans-serif">BELONGS_TO</text>
  <line x1="850" y1="420" x2="600" y2="520" stroke="#333" stroke-width="2"/>
</svg>
""",
    encoding="utf-8",
)

print("OK", sorted(p.name for p in out.glob("*.png")))
print("SVG", sorted(p.name for p in edit.glob("*.svg")))
