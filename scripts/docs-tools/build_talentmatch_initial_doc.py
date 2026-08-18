from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "docs" / "drafts"
ASSET_DIR = OUT_DIR / "assets"
OUT_FILE = OUT_DIR / "TalentMatch项目说明书_初稿.docx"
ARCH_FILE = ASSET_DIR / "talentmatch_architecture.png"

BLUE = RGBColor(46, 116, 181)
DARK_BLUE = RGBColor(31, 77, 120)
INK = RGBColor(24, 39, 58)
MUTED = RGBColor(96, 105, 116)
LIGHT_FILL = "F4F6F9"
HEADER_FILL = "E8EEF5"
PALE_BLUE = "EAF2F8"
PALE_GOLD = "FFF5D8"
PALE_RED = "FDECEC"
WHITE = RGBColor(255, 255, 255)


def set_run_font(run, *, name="Calibri", east_asia="微软雅黑", size=None,
                 color=None, bold=None, italic=None):
    run.font.name = name
    rfonts = run._element.get_or_add_rPr().get_or_add_rFonts()
    rfonts.set(qn("w:ascii"), name)
    rfonts.set(qn("w:hAnsi"), name)
    rfonts.set(qn("w:eastAsia"), east_asia)
    if size is not None:
        run.font.size = Pt(size)
    if color is not None:
        run.font.color.rgb = color
    if bold is not None:
        run.bold = bold
    if italic is not None:
        run.italic = italic


def set_cell_shading(cell, fill: str):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), fill)


def set_cell_margins(cell, top=80, start=120, bottom=80, end=120):
    tc = cell._tc
    tc_pr = tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for m, value in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        node = tc_mar.find(qn(f"w:{m}"))
        if node is None:
            node = OxmlElement(f"w:{m}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")


def set_table_geometry(table, widths_dxa, indent_dxa=120):
    table.autofit = False
    table.alignment = WD_TABLE_ALIGNMENT.LEFT
    tbl_pr = table._tbl.tblPr
    tbl_w = tbl_pr.find(qn("w:tblW"))
    if tbl_w is None:
        tbl_w = OxmlElement("w:tblW")
        tbl_pr.append(tbl_w)
    tbl_w.set(qn("w:w"), str(sum(widths_dxa)))
    tbl_w.set(qn("w:type"), "dxa")
    tbl_ind = tbl_pr.find(qn("w:tblInd"))
    if tbl_ind is None:
        tbl_ind = OxmlElement("w:tblInd")
        tbl_pr.append(tbl_ind)
    tbl_ind.set(qn("w:w"), str(indent_dxa))
    tbl_ind.set(qn("w:type"), "dxa")
    grid = table._tbl.tblGrid
    for child in list(grid):
        grid.remove(child)
    for width in widths_dxa:
        col = OxmlElement("w:gridCol")
        col.set(qn("w:w"), str(width))
        grid.append(col)
    for row in table.rows:
        for idx, cell in enumerate(row.cells):
            width = widths_dxa[min(idx, len(widths_dxa) - 1)]
            tc_pr = cell._tc.get_or_add_tcPr()
            tc_w = tc_pr.find(qn("w:tcW"))
            if tc_w is None:
                tc_w = OxmlElement("w:tcW")
                tc_pr.append(tc_w)
            tc_w.set(qn("w:w"), str(width))
            tc_w.set(qn("w:type"), "dxa")
            cell.width = Inches(width / 1440)
            set_cell_margins(cell)


def set_repeat_table_header(row):
    tr_pr = row._tr.get_or_add_trPr()
    tbl_header = OxmlElement("w:tblHeader")
    tbl_header.set(qn("w:val"), "true")
    tr_pr.append(tbl_header)


def add_page_field(paragraph):
    paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    run = paragraph.add_run("第 ")
    set_run_font(run, size=9, color=MUTED)
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = " PAGE "
    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")
    text = OxmlElement("w:t")
    text.text = "1"
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    for node in (fld_begin, instr, fld_sep, text, fld_end):
        run._r.append(node)
    tail = paragraph.add_run(" 页")
    set_run_font(tail, size=9, color=MUTED)


def setup_styles(doc: Document):
    styles = doc.styles
    normal = styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(11)
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "微软雅黑")
    normal.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    normal.paragraph_format.space_before = Pt(0)
    normal.paragraph_format.space_after = Pt(8)
    normal.paragraph_format.line_spacing = 1.333

    for style_name, size, color, before, after in (
        ("Heading 1", 16, BLUE, 18, 10),
        ("Heading 2", 13, BLUE, 12, 6),
        ("Heading 3", 12, DARK_BLUE, 8, 4),
    ):
        style = styles[style_name]
        style.font.name = "Calibri"
        style.font.size = Pt(size)
        style.font.bold = True
        style.font.color.rgb = color
        style._element.rPr.rFonts.set(qn("w:eastAsia"), "微软雅黑")
        style.paragraph_format.space_before = Pt(before)
        style.paragraph_format.space_after = Pt(after)
        style.paragraph_format.keep_with_next = True

    for style_name in ("List Bullet", "List Number"):
        style = styles[style_name]
        style.font.name = "Calibri"
        style.font.size = Pt(11)
        style._element.rPr.rFonts.set(qn("w:eastAsia"), "微软雅黑")
        style.paragraph_format.left_indent = Inches(0.375)
        style.paragraph_format.first_line_indent = Inches(-0.194)
        style.paragraph_format.space_after = Pt(4)
        style.paragraph_format.line_spacing = 1.208

    if "Lead" not in styles:
        lead = styles.add_style("Lead", WD_STYLE_TYPE.PARAGRAPH)
    else:
        lead = styles["Lead"]
    lead.font.name = "Calibri"
    lead.font.size = Pt(12)
    lead.font.bold = True
    lead.font.color.rgb = INK
    lead._element.rPr.rFonts.set(qn("w:eastAsia"), "微软雅黑")
    lead.paragraph_format.space_before = Pt(4)
    lead.paragraph_format.space_after = Pt(10)
    lead.paragraph_format.line_spacing = 1.25

    if "Caption Custom" not in styles:
        caption = styles.add_style("Caption Custom", WD_STYLE_TYPE.PARAGRAPH)
    else:
        caption = styles["Caption Custom"]
    caption.font.name = "Calibri"
    caption.font.size = Pt(9)
    caption.font.color.rgb = MUTED
    caption._element.rPr.rFonts.set(qn("w:eastAsia"), "微软雅黑")
    caption.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    caption.paragraph_format.space_before = Pt(4)
    caption.paragraph_format.space_after = Pt(8)


def add_para(doc, text, *, style=None, bold_prefix=None, align=None, color=None):
    p = doc.add_paragraph(style=style)
    if align is not None:
        p.alignment = align
    if bold_prefix and text.startswith(bold_prefix):
        r1 = p.add_run(bold_prefix)
        set_run_font(r1, bold=True, color=color)
        r2 = p.add_run(text[len(bold_prefix):])
        set_run_font(r2, color=color)
    else:
        r = p.add_run(text)
        set_run_font(r, color=color)
    return p


def _new_decimal_num_instance(doc: Document) -> int:
    numbering = doc.part.numbering_part.element
    num_ids = [
        int(node.get(qn("w:numId")))
        for node in numbering.findall(qn("w:num"))
        if node.get(qn("w:numId")) is not None
    ]
    num_id = max(num_ids, default=0) + 1
    list_number_num_id = str(doc.styles["List Number"]._element.pPr.numPr.numId.val)
    base_num = next(
        node for node in numbering.findall(qn("w:num"))
        if node.get(qn("w:numId")) == list_number_num_id
    )
    abstract_id = base_num.find(qn("w:abstractNumId")).get(qn("w:val"))
    num = OxmlElement("w:num")
    num.set(qn("w:numId"), str(num_id))
    abstract_ref = OxmlElement("w:abstractNumId")
    abstract_ref.set(qn("w:val"), abstract_id)
    num.append(abstract_ref)
    level_override = OxmlElement("w:lvlOverride")
    level_override.set(qn("w:ilvl"), "0")
    start_override = OxmlElement("w:startOverride")
    start_override.set(qn("w:val"), "1")
    level_override.append(start_override)
    num.append(level_override)
    numbering.append(num)
    return num_id


def add_bullets(doc, items):
    for item in items:
        add_para(doc, item, style="List Bullet")


def add_numbers(doc, items):
    num_id = _new_decimal_num_instance(doc)
    for item in items:
        p = doc.add_paragraph(style="List Number")
        p_pr = p._p.get_or_add_pPr()
        num_pr = p_pr.get_or_add_numPr()
        level = num_pr.get_or_add_ilvl()
        level.set(qn("w:val"), "0")
        number = num_pr.get_or_add_numId()
        number.set(qn("w:val"), str(num_id))
        p.paragraph_format.left_indent = Inches(0.375)
        p.paragraph_format.first_line_indent = Inches(-0.194)
        p.paragraph_format.space_after = Pt(4)
        p.paragraph_format.line_spacing = 1.208
        run = p.add_run(item)
        set_run_font(run)


def add_table(doc, headers, rows, widths, *, note=None, header_fill=HEADER_FILL):
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    set_table_geometry(table, widths)
    hdr = table.rows[0]
    set_repeat_table_header(hdr)
    for idx, text in enumerate(headers):
        cell = hdr.cells[idx]
        set_cell_shading(cell, header_fill)
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(0)
        r = p.add_run(str(text))
        set_run_font(r, size=9.5, bold=True, color=INK)
    for row_idx, values in enumerate(rows):
        row = table.add_row()
        for idx, value in enumerate(values):
            cell = row.cells[idx]
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            if row_idx % 2 == 1:
                set_cell_shading(cell, "FAFBFC")
            p = cell.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.15
            if idx == 0 and len(headers) <= 4:
                p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            else:
                p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            r = p.add_run(str(value))
            set_run_font(r, size=9.2, color=INK)
    if note:
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(4)
        p.paragraph_format.space_after = Pt(8)
        r = p.add_run(note)
        set_run_font(r, size=8.5, italic=True, color=MUTED)
    return table


def add_callout(doc, label, text, fill=LIGHT_FILL):
    table = doc.add_table(rows=1, cols=1)
    table.style = "Table Grid"
    set_table_geometry(table, [9360])
    cell = table.cell(0, 0)
    set_cell_shading(cell, fill)
    cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
    p = cell.paragraphs[0]
    p.paragraph_format.space_after = Pt(0)
    r1 = p.add_run(f"{label}：")
    set_run_font(r1, bold=True, color=DARK_BLUE)
    r2 = p.add_run(text)
    set_run_font(r2, color=INK)
    doc.add_paragraph().paragraph_format.space_after = Pt(1)


def chapter(doc, title):
    if len(doc.paragraphs) > 0:
        doc.add_page_break()
    doc.add_heading(title, level=1)


def draw_architecture():
    ASSET_DIR.mkdir(parents=True, exist_ok=True)
    width, height = 1800, 1000
    img = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(img)
    font_path = r"C:\Windows\Fonts\msyh.ttc"
    bold_path = r"C:\Windows\Fonts\msyhbd.ttc"
    title_font = ImageFont.truetype(bold_path, 42)
    layer_font = ImageFont.truetype(bold_path, 26)
    item_font = ImageFont.truetype(font_path, 22)
    small_font = ImageFont.truetype(font_path, 18)
    draw.text((70, 34), "TalentMatch 当前工程总体架构", font=title_font, fill=(31, 77, 120))
    layers = [
        (110, "用户交互与网关层", (233, 242, 248), ["React 19 + TypeScript + Vite", "Express 网关 / 文件解析", "岗位、匹配、图谱、评估与趋势页面"]),
        (330, "业务与分析服务层", (235, 245, 242), ["FastAPI：认证、搜索、图谱、RAG、AI Hub", "Java JDK 21 HttpServer：规则匹配与分析", "可选外部模型：DeepSeek / OpenAI 兼容 / Gemini"]),
        (550, "数据服务层", (248, 242, 232), ["MySQL：岗位与业务数据", "Elasticsearch：检索与聚合", "Neo4j：岗位能力图谱", "Milvus：人才向量检索"]),
        (770, "数据生产与治理层", (244, 241, 249), ["多源采集适配器", "ETL 与质量评分", "技能归一、岗位消歧、图谱构建", "CSV/JSON 作为原型证据与审计产物"]),
    ]
    for top, label, fill, items in layers:
        draw.rounded_rectangle((60, top, 1740, top + 170), radius=24, fill=fill, outline=(190, 202, 214), width=3)
        draw.rounded_rectangle((90, top + 35, 390, top + 135), radius=18, fill=(31, 77, 120))
        bbox = draw.textbbox((0, 0), label, font=layer_font)
        draw.text((240 - (bbox[2] - bbox[0]) / 2, top + 85 - (bbox[3] - bbox[1]) / 2), label, font=layer_font, fill="white")
        start_x = 450
        available = 1240
        col_w = available / len(items)
        for idx, item in enumerate(items):
            x0 = start_x + idx * col_w + 12
            x1 = start_x + (idx + 1) * col_w - 12
            draw.rounded_rectangle((x0, top + 35, x1, top + 135), radius=14, fill="white", outline=(206, 214, 223), width=2)
            words = item.split("：", 1)
            lines = [words[0] + ("：" if len(words) > 1 else "")]
            if len(words) > 1:
                tail = words[1]
                midpoint = max(1, min(len(tail), 12))
                lines.extend([tail[:midpoint], tail[midpoint:]] if len(tail) > midpoint else [tail])
            else:
                if len(item) > 14:
                    lines = [item[:14], item[14:]]
            y = top + 56
            for line_no, line in enumerate([x for x in lines if x]):
                f = item_font if line_no == 0 else small_font
                bbox = draw.textbbox((0, 0), line, font=f)
                draw.text(((x0 + x1 - (bbox[2] - bbox[0])) / 2, y), line, font=f, fill=(34, 48, 64))
                y += 28
    for y in (292, 512, 732):
        draw.line((900, y - 8, 900, y + 22), fill=(90, 110, 130), width=5)
        draw.polygon([(890, y + 15), (910, y + 15), (900, y + 30)], fill=(90, 110, 130))
    img.save(ARCH_FILE, quality=95)


def build_document():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    draw_architecture()
    doc = Document()
    setup_styles(doc)
    section = doc.sections[0]
    section.page_width = Inches(8.5)
    section.page_height = Inches(11)
    section.top_margin = Inches(1)
    section.bottom_margin = Inches(1)
    section.left_margin = Inches(1)
    section.right_margin = Inches(1)
    section.header_distance = Inches(0.492)
    section.footer_distance = Inches(0.492)
    section.different_first_page_header_footer = True

    header = section.header
    hp = header.paragraphs[0]
    hp.paragraph_format.space_after = Pt(0)
    left = hp.add_run("TalentMatch 项目说明书（初稿）")
    set_run_font(left, size=9, color=MUTED, bold=True)
    hp.add_run("\t")
    right = hp.add_run("基于当前仓库与竞赛交付材料")
    set_run_font(right, size=9, color=MUTED)
    tabs = hp.paragraph_format.tab_stops
    tabs.add_tab_stop(Inches(6.5), WD_ALIGN_PARAGRAPH.RIGHT)
    add_page_field(section.footer.paragraphs[0])

    # Editorial cover
    for _ in range(4):
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(12)
    kicker = doc.add_paragraph()
    kicker.alignment = WD_ALIGN_PARAGRAPH.CENTER
    kicker.paragraph_format.space_after = Pt(18)
    r = kicker.add_run("项目说明书 · 初步版本")
    set_run_font(r, size=11, bold=True, color=BLUE)
    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.paragraph_format.space_after = Pt(10)
    r = title.add_run("TalentMatch 人岗匹配智能评估系统")
    set_run_font(r, size=28, bold=True, color=INK)
    subtitle = doc.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle.paragraph_format.space_after = Pt(24)
    r = subtitle.add_run("多源岗位数据、能力图谱与可解释匹配的一体化实践")
    set_run_font(r, size=14, color=DARK_BLUE)
    meta = doc.add_paragraph()
    meta.alignment = WD_ALIGN_PARAGRAPH.CENTER
    meta.paragraph_format.space_after = Pt(10)
    r = meta.add_run("项目编号：XH-202621  |  版本：V0.1  |  编制日期：2026年7月22日")
    set_run_font(r, size=10.5, color=MUTED)
    status = doc.add_paragraph()
    status.alignment = WD_ALIGN_PARAGRAPH.CENTER
    status.paragraph_format.space_before = Pt(52)
    status.paragraph_format.space_after = Pt(6)
    r = status.add_run("用途：竞赛材料整合、项目答辩准备与后续完善底稿")
    set_run_font(r, size=10.5, italic=True, color=MUTED)
    disclaimer = doc.add_paragraph()
    disclaimer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = disclaimer.add_run("本稿坚持以当前代码、数据清单和验收记录为依据，不将规划能力表述为已实现能力。")
    set_run_font(r, size=9.5, color=MUTED)

    doc.add_page_break()
    doc.add_heading("编制说明", level=1)
    add_para(doc, "本初稿依据用户提供的九章目录、competition-delivery 资料包、当前工作区源代码、数据清单、测试报告与部署脚本整理。原目录以“垂直领域个性化培训与多智能体资源生成”为主线，而当前真实工程的核心是招聘领域的人岗匹配、岗位能力图谱、新岗位发现、趋势分析与证据约束生成。为保证材料可复核，本稿保留原目录的九章叙事框架，但对角色、功能和技术栈进行了事实校准。", style="Lead")
    add_callout(doc, "状态口径", "“当前可验证”指本次直接从工作区代码、数据文件或构建命令获得；“历史已验证”指仓库内留存的验收报告或旧清单；“规划/待实现”指目录或材料提出，但当前没有完整运行证据。", PALE_BLUE)
    add_table(doc, ["目录设想", "当前真实工程", "本稿处理方式"], [
        ["Vue 3、Element Plus、Pinia", "React 19、TypeScript、Vite、Express", "按真实前端改写"],
        ["Spring Boot、MyBatis-Plus、Spring Security", "FastAPI 为主服务；Java 为 JDK HttpServer 规则分析服务", "按主辅服务关系改写"],
        ["Flask 多智能体服务", "FastAPI 服务化模块 + 可选外部模型提供方", "不宣称已形成多智能体编排"],
        ["BGE + ChromaDB", "Milvus 运行时向量检索；RAG 使用确定性哈希向量、证据文件与 Neo4j", "保留为后续优化方向"],
        ["讲义/PPT/题库/批改/数字人", "当前主要为岗位、候选人、匹配、图谱、趋势和审核", "列为场景扩展，不计入已完成功能"],
        ["Redis、应用级 MinIO 资源库", "Redis 未进入当前编排；MinIO 主要作为 Milvus 依赖", "不写成业务存储已落地"],
    ], [2350, 3520, 3490], note="表 1  原始目录与当前工程的主要差异")

    doc.add_heading("初稿目录", level=1)
    toc_items = [
        "第一章  项目概述",
        "第二章  项目需求分析",
        "第三章  系统总体设计",
        "第四章  核心技术与可信决策机制",
        "第五章  系统功能与交互设计",
        "第六章  系统工程实现",
        "第七章  系统测试与效果评价",
        "第八章  技术创新与应用价值",
        "第九章  总结与展望",
        "参考资料与附录",
    ]
    add_numbers(doc, toc_items)

    chapter(doc, "第一章  项目概述")
    doc.add_heading("1.1 项目背景", level=2)
    add_para(doc, "招聘与人才发展正在从“关键词筛选”转向“能力证据驱动”。岗位名称持续演化，同一技能存在中英文、缩写和别名，岗位要求还会随云原生、生成式人工智能和数据工程技术的普及而变化。企业需要更快地识别岗位能力结构和候选人差距，求职者也需要把简历经验转化为可解释的岗位能力画像。")
    add_para(doc, "TalentMatch 选择招聘这一垂直领域，构建“数据采集—治理—图谱—检索—匹配—审核—展示”的闭环。项目并非通用在线教育平台，但其岗位能力差距、学习建议与发展路径能力可为高校就业指导、企业转岗培训和个人技能提升提供数据基础。")
    doc.add_heading("1.1.1 垂直领域能力分析的发展需求", level=3)
    add_bullets(doc, [
        "岗位需求分散在企业官网、公共就业服务和招聘平台，字段结构与表达方式不统一。",
        "传统关键词命中难以区分必备技能、加分技能、能力维度和证据强弱。",
        "岗位能力随时间变化，需要通过版本快照和技能趋势展示动态演化，而不是维护一份静态岗位说明。",
        "简历与岗位信息包含个人信息和招聘决策信息，需要本地解析、权限控制和审计机制。",
    ])
    doc.add_heading("1.1.2 差异化候选人的个性化发展需求", level=3)
    add_para(doc, "候选人的技能组合、项目深度、工作年限和目标岗位不同，统一模板难以解释真实差距。当前系统通过技能归一、能力维度聚合和规则权重计算输出匹配得分、命中项、缺失项与发展建议；后续可在此基础上扩展为更细粒度的学习路径和企业内训方案。")
    doc.add_heading("1.1.3 大模型与智能体技术的发展机遇", level=3)
    add_para(doc, "大模型适合处理岗位文本、简历文本和自然语言解释，但它不是事实数据库。项目采用“本地规则可运行、外部模型可选增强”的原则：没有 API Key 时仍能完成确定性处理；启用模型时，使用证据检索、低置信度拦截、来源引用和人工复核降低幻觉风险。当前代码具备多个职责化服务模块，但尚未形成原目录设想的完整多智能体辩论与自动编排平台。")

    doc.add_heading("1.2 现有模式与痛点分析", level=2)
    add_table(doc, ["痛点", "传统表现", "TalentMatch 的对应机制"], [
        ["数据孤岛", "岗位数据格式不一、来源分散", "统一 Schema、来源登记、内容哈希和增量合并"],
        ["静态能力模型", "岗位要求更新依赖人工", "月度技能趋势、图谱版本和版本差异比较"],
        ["关键词匹配", "忽略同义词、权重和能力维度", "技能词典归一、规则权重、维度聚合与向量检索"],
        ["AI 幻觉", "生成结论无法回查", "证据检索、引用、审计轨迹、低置信度降级和人工审核"],
        ["决策不可解释", "只有得分，没有依据", "命中/缺失技能、来源、版本和审核记录"],
    ], [1600, 3100, 4660], note="表 2  项目针对的核心问题")

    doc.add_heading("1.3 项目定位与建设目标", level=2)
    add_para(doc, "项目定位为“多源异构岗位数据驱动的岗位能力图谱与人岗匹配智能评估系统”。系统面向企业招聘人员、候选人/求职者、就业指导与培训人员以及系统运营管理者，提供岗位数据治理、能力结构分析、候选人评估和决策证据展示。", style="Lead")
    add_table(doc, ["目标类型", "初步目标", "当前证据"], [
        ["业务闭环", "形成岗位采集、治理、检索、图谱、匹配、审核与展示链路", "代码与页面覆盖主要链路"],
        ["可解释性", "关键结论可回查到岗位来源、技能证据或审核记录", "RAG 审计、新岗位审核、来源字段已存在"],
        ["动态演化", "按岗位与技能查看时间趋势和版本差异", "22 个图谱版本、2,932 条趋势记录"],
        ["工程可用性", "支持 Windows/Linux 启动、容器化基础设施和健康检查", "start.ps1/start.sh、Compose 与健康接口"],
        ["效果评估", "建立独立人工标注、检索和匹配评价集", "框架已建，正式双人标注尚未完成"],
    ], [1800, 3600, 3960], note="表 3  建设目标与证据状态")

    doc.add_heading("1.4 应用场景与服务对象", level=2)
    add_bullets(doc, [
        "企业招聘：维护岗位、搜索候选人、执行匹配评估、跟进重点人才和安排面试。",
        "组织能力建设：根据岗位技能趋势更新岗位标准，为转岗培训和人才盘点提供参考。",
        "高校与职业教育：将岗位能力图谱用于专业方向分析、就业指导与课程能力对齐。",
        "个人发展：识别目标岗位技能缺口，理解岗位能力变化并形成阶段性提升建议。",
        "系统运营：管理数据源、ETL、质量报告、AI 提供方、模型配置和运行日志。",
    ])

    doc.add_heading("1.5 建设内容与当前成果", level=2)
    add_table(doc, ["建设内容", "当前实现状态", "说明"], [
        ["多源岗位数据采集", "当前可验证", "腾讯、华为、百度、美团四个活跃来源；546 条当前快照"],
        ["ETL 与质量治理", "当前可验证", "546 条统一岗位、1,527 条统一技能证据"],
        ["岗位能力图谱", "产物可验证", "907 节点、1,806 边、34,094 条岗位别名、22 个版本"],
        ["人岗匹配与评估", "当前可验证", "规则匹配、候选人评估、技能缺口与可选 AI 增强"],
        ["新岗位发现与审核", "当前可验证（原型）", "发现列表、人工审核、审核记录和版本比较"],
        ["证据约束生成/RAG", "部分实现", "确定性哈希向量、Milvus/Neo4j 检索、引用和审计"],
        ["个性化教学资源生成", "规划", "讲义、PPT、题库、代码评测和智能答疑尚非当前主链路"],
        ["多智能体自动编排", "规划", "当前为职责化模块和可选模型服务，未形成完整智能体网络"],
    ], [2400, 1900, 5060], note="表 4  项目建设内容状态总览")

    chapter(doc, "第二章  项目需求分析")
    doc.add_heading("2.1 作品完整性与评分维度", level=2)
    add_para(doc, "结合现有竞赛材料，项目应从完整性、创新性、用户体验和实用价值四个方向组织证据。完整性重在闭环和可运行；创新性重在动态岗位能力图谱、证据链和混合匹配；用户体验重在多角色页面、响应式交互与错误降级；实用价值重在招聘决策和人才发展落地。")
    add_table(doc, ["评分关注点", "对应功能/材料", "当前风险"], [
        ["完整性", "采集、ETL、图谱、检索、匹配、审核、部署", "部分数据产物时间口径不一致"],
        ["创新性", "岗位能力动态演化、混合匹配、证据约束生成", "多智能体协同仍处于规划"],
        ["用户体验", "七项主导航、岗位工作台、评估结果、趋势图、移动端适配", "主 JS 包较大，构建有分包提示"],
        ["实用价值", "企业招聘、岗位标准更新、候选人差距解释", "仍需真实用户试用和业务结果验证"],
    ], [1900, 4200, 3260])

    doc.add_heading("2.2 用户角色分析", level=2)
    add_table(doc, ["角色", "核心任务", "关键数据"], [
        ["招聘/HR 管理者", "岗位管理、候选人评估、重点关注、面试跟进", "岗位、候选人、评估、面试"],
        ["候选人/求职者", "查看目标岗位要求、能力缺口和发展建议", "简历解析、能力维度、技能差距"],
        ["岗位专家/审核员", "审核新岗位发现与 AI 生成结论", "来源证据、审核意见、版本差异"],
        ["系统管理员", "数据源、质量、模型提供方、日志和服务健康管理", "ETL 清单、质量报告、连接状态、审计日志"],
    ], [1900, 4200, 3260])

    doc.add_heading("2.3 核心业务闭环", level=2)
    add_numbers(doc, [
        "采集企业官网、公共就业服务或合法导入的岗位信息，并记录来源与时间。",
        "通过 ETL 统一岗位字段、清洗文本、识别技能、计算质量分并去重。",
        "将岗位、技能和能力维度写入图谱产物，生成岗位别名、趋势与版本快照。",
        "接收简历/候选人信息和目标岗位，执行技能归一、规则评分与可选向量/模型增强。",
        "输出匹配得分、命中与缺失技能、岗位证据、发展建议和审核状态。",
        "把人工审核和后续评估结果沉淀为可追溯记录，为模型与规则迭代提供依据。",
    ])

    doc.add_heading("2.4 功能需求", level=2)
    add_table(doc, ["模块", "主要需求", "优先级/状态"], [
        ["认证与角色入口", "登录、会话、当前用户、退出；后续细化角色权限", "P0 / 已有基础"],
        ["岗位管理", "查询、筛选、详情、新增、采集刷新、来源链接", "P0 / 已实现"],
        ["候选人与面试", "候选人列表、简历解析、面试安排和跟进", "P0 / 已实现基础"],
        ["人岗匹配", "岗位选择、技能命中、维度评分、差距和建议", "P0 / 已实现"],
        ["能力图谱", "岗位/技能关系、候选人能力图、版本和趋势", "P0 / 已实现"],
        ["新岗位发现", "发现、审核、审核历史、版本差异", "P1 / 原型已实现"],
        ["证据/RAG", "来源检索、引用、低置信度拦截、审计", "P1 / 部分实现"],
        ["AI Hub", "提供方、模型配置、连接测试和聊天接口", "P1 / 已实现"],
        ["管理后台", "日志、数据质量、ETL、样例与健康状态", "P1 / 已实现"],
        ["培训资源生成", "讲义、PPT、题库、代码练习和智能答疑", "P2 / 规划"],
    ], [1900, 5000, 2460])

    doc.add_heading("2.5 非功能需求", level=2)
    add_bullets(doc, [
        "准确性：匹配与分类指标必须区分回归测试、诊断留出集和正式人工标注集。",
        "可解释性：输出需要包含技能证据、数据来源、版本、置信度或审核记录。",
        "可靠性：外部模型不可用时应降级为本地规则；存储服务提供独立健康检查。",
        "性能：搜索、图谱和向量检索由专用存储承载；前端需继续进行代码分包。",
        "可扩展性：采集适配器、数据 Schema、技能词典和 AI 提供方均采用模块化设计。",
        "安全与隐私：密钥不入库，简历优先本地解析，密码哈希与 JWT 认证已提供基础能力。",
    ])

    chapter(doc, "第三章  系统总体设计")
    doc.add_heading("3.1 系统设计原则", level=2)
    add_table(doc, ["原则", "具体含义"], [
        ["证据优先", "结论与岗位来源、技能证据、图谱关系或审核记录关联。"],
        ["先闭环后智能", "无外部模型时仍能完成采集、治理、检索和规则评估。"],
        ["主辅服务清晰", "FastAPI 承担主要数据与业务 API，Java 服务承担轻量规则分析和兼容接口。"],
        ["存储按职责拆分", "MySQL、Elasticsearch、Neo4j、Milvus 分别承担事务、搜索、图关系和向量检索。"],
        ["可降级与可迁移", "CSV/JSON 保留原型证据，运行时存储不可用时明确返回状态，不伪造成功。"],
    ], [2100, 7260])

    doc.add_heading("3.2 系统总体架构", level=2)
    doc.add_picture(str(ARCH_FILE), width=Inches(6.45))
    cap = doc.add_paragraph("图 1  TalentMatch 当前工程总体架构", style="Caption Custom")
    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    add_para(doc, "总体架构由四层构成：React/Express 用户交互与网关层；FastAPI 与 Java 业务分析层；MySQL、Elasticsearch、Neo4j、Milvus 数据服务层；采集、ETL、质量治理与图谱构建的数据生产层。外部大模型属于可选增强，系统核心闭环不依赖其可用性。")

    doc.add_heading("3.3 职责化智能模块设计", level=2)
    add_para(doc, "原目录采用“多智能体体系”表述。结合当前代码，更准确的描述是“职责化智能模块”：岗位发现模块、匹配分析模块、证据/RAG 模块、公司评估提供方、AI Hub 和人工审核模块通过清晰接口协作。它们具备未来封装为智能体的基础，但当前没有通用任务编排器、智能体消息总线或多智能体辩论状态机。")
    add_table(doc, ["职责模块", "输入", "输出", "实现状态"], [
        ["岗位发现", "岗位样例、规则/外部模型结果", "候选新岗位、理由、证据", "原型已实现"],
        ["匹配分析", "简历文本、目标岗位、技能权重", "得分、命中/缺失、发展建议", "已实现"],
        ["证据检索", "待验证主张、岗位或技能术语", "证据片段、来源、置信度", "部分实现"],
        ["审核纠偏", "发现或生成结果、证据", "批准/驳回、意见、审核轨迹", "已实现"],
        ["公司评估提供方", "候选人和岗位上下文", "结构化评估摘要", "可选外部服务"],
        ["AI Hub", "提供方与模型配置、对话请求", "模型调用与健康状态", "已实现"],
    ], [2000, 2700, 3000, 1660])

    doc.add_heading("3.4 系统功能架构", level=2)
    add_bullets(doc, [
        "招聘业务子系统：岗位、候选人、面试、特别关注和评估结果。",
        "岗位智能子系统：新岗位发现、岗位能力版本、趋势与全景数据。",
        "能力分析子系统：Java 规则匹配、技能维度聚合、学习/发展建议。",
        "可信生成子系统：证据检索、引用、审计轨迹、低置信度拦截。",
        "数据治理子系统：采集适配器、ETL、质量规则、同步和数据报告。",
        "平台管理子系统：认证、AI Hub、日志、设置和服务健康。",
    ])

    doc.add_heading("3.5 数据架构", level=2)
    add_table(doc, ["数据域", "核心内容", "主要载体"], [
        ["岗位业务数据", "岗位标题、企业、城市、职责、要求、来源、时间", "CSV 原型 / MySQL"],
        ["搜索索引", "岗位全文、技能、分类、聚合字段", "Elasticsearch"],
        ["能力图谱", "岗位、技能、能力维度及 requires/bonus/belongs_to/part_of 关系", "CSV 产物 / Neo4j"],
        ["向量数据", "候选人画像与证据文本向量", "Milvus"],
        ["审计数据", "新岗位审核、证据生成审计、模型与运行日志", "JSON/数据库/日志"],
        ["配置数据", "用户、AI 提供方、模型和运行设置", "MySQL / 环境变量"],
    ], [1900, 4800, 2660])

    doc.add_heading("3.6 通信链路与数据流", level=2)
    add_para(doc, "浏览器访问 3000 端口的 Express 网关；网关把数据与智能接口分别转发到 FastAPI 8080 和 Java 8081。FastAPI 访问 MySQL、Elasticsearch、Neo4j 和 Milvus，Java 服务读取数据产物并提供规则匹配、图谱摘要、演化等接口。当前主要采用 REST/JSON 通信，原目录中的 WebSocket 流式状态推送尚未成为核心运行链路。")

    chapter(doc, "第四章  核心技术与可信决策机制")
    doc.add_heading("4.1 多源岗位数据采集与治理", level=2)
    add_para(doc, "采集层通过适配器封装不同来源，支持请求限速、重试、运行清单、原始响应保存和离线防护。当前采集快照包含腾讯 250 条、美团 250 条、华为 36 条、百度 10 条，共 546 条中国地区岗位；采集目标 1,000 条，当前差额 454 条，清单明确禁止通过复制记录凑数。")
    add_table(doc, ["治理环节", "实现机制", "审计证据"], [
        ["来源登记", "source_registry 统一记录来源类型、状态和入口", "17 个登记来源、4 个当前活跃来源"],
        ["增量与去重", "来源 ID、岗位内容与哈希结合", "collection_report 与采集清单"],
        ["字段统一", "ETL 统一岗位、技能、来源、质量与评价字段", "unified_jobs / unified_job_skills"],
        ["质量评分", "100 分扣分制，覆盖缺失、过短、重复和未知来源", "data_quality_report"],
        ["技能标准化", "别名词典、能力维度映射和岗位分类", "skill_aliases、job_taxonomy"],
    ], [1900, 4700, 2760])

    doc.add_heading("4.2 岗位能力图谱与动态演化", level=2)
    add_para(doc, "图谱构建脚本将岗位、技能和能力维度组织为节点，并推断 requires、bonus、belongs_to 和 part_of 关系。岗位标题先去除招聘修饰词和级别词，再通过岗位别名映射到规范岗位。时间维度优先使用发布时间，缺失时回退到采集时间，形成月度趋势与版本快照。")
    add_callout(doc, "口径提醒", "当前工作区的图谱产物由 2026-07-15 的 55,110 条历史 ETL 输入生成，而 2026-07-20 的当前 ETL 快照为 546 条。提交最终材料前应选定统一基线并重新生成图谱、趋势、仓储导出和所有计数。", PALE_GOLD)
    add_table(doc, ["图谱指标", "当前文件值", "说明"], [
        ["节点", "907", "岗位、技能与能力维度"],
        ["关系边", "1,806", "岗位—技能与技能—能力关系"],
        ["岗位别名", "34,094", "用于岗位消歧与规范化"],
        ["趋势记录", "2,932", "按岗位/技能/月度聚合"],
        ["版本快照", "22", "支持岗位能力演化比较"],
    ], [2300, 1800, 5260])

    doc.add_heading("4.3 人岗匹配与可解释评分", level=2)
    add_para(doc, "匹配主链路以规则为基础：加载目标岗位技能及权重，展开技能同义词，对简历文本做归一化匹配，按权重计算总分，并按能力维度聚合。系统进一步输出缺失技能、匹配亮点和阶段性发展建议。可选 AI 模型用于改善语言解释，不替代基础得分计算。")
    add_callout(doc, "初步评分表达", "相对能力得分可综合技能匹配 45%、能力维度 20%、经验 20%、学历 10% 和岗位数据质量 5%；该公式用于原型比较，不应直接解释为录用概率。", PALE_BLUE)
    add_bullets(doc, [
        "同义词归一：处理 Java 后台/Java 后端、缩写和大小写差异。",
        "证据分解：展示命中与缺失技能，而不是只展示总分。",
        "维度聚合：将零散技能归入工程、数据、云原生、协作等能力维度。",
        "本地兜底：外部模型关闭或失败时仍返回规则结果。",
        "待校准：历史材料曾识别空输入评分偏高风险，需以独立标注集继续校准。",
    ])

    doc.add_heading("4.4 证据约束生成与 RAG", level=2)
    add_para(doc, "当前 RAG 服务不是原目录中的 BGE + ChromaDB 方案。实现以证据文件、岗位技能 CSV、Neo4j 相关子图和 Milvus 检索为数据源，使用确定性哈希向量和余弦相似度完成可复现的证据召回，并记录生成审计。仓库虽能导出 Chroma 文档格式，但 ChromaDB 不是当前运行时主向量库。")
    add_numbers(doc, [
        "接收待生成或待核验主张。",
        "从本地证据、统一技能数据、Milvus 和 Neo4j 中检索相关条目。",
        "构造包含来源、置信度和事实边界的回答。",
        "对证据不足或冲突情况进行不确定性提示或拒答。",
        "写入审计轨迹，供人工复核和后续规则优化。",
    ])

    doc.add_heading("4.5 新岗位发现、审核与版本决策", level=2)
    add_para(doc, "新岗位发现模块保存候选岗位、证据和发现理由，审核接口支持批准/驳回和审核历史；岗位版本接口支持查看版本列表和差异。当前发现机制以样例和规则为主，外部模型仅作为可选增强，不宜表述为已经完成大规模自动发现。")

    doc.add_heading("4.6 幻觉防控与内容安全", level=2)
    add_table(doc, ["风险", "控制措施", "当前成熟度"], [
        ["无来源结论", "强制关联 evidence_sources、岗位来源或图谱关系", "已具备基础"],
        ["证据不足", "低置信度拦截、拒答或降级为规则结果", "已实现部分"],
        ["模型服务异常", "关闭提供方、本地兜底、超时与错误映射", "已实现"],
        ["事实冲突", "审核记录、版本比较和人工复核", "已具备流程"],
        ["敏感信息泄露", "密钥脱敏、简历本地解析、日志约束", "已具备基础，需生产加固"],
        ["偏见与不公平", "目前缺少系统化公平性指标与多群体评估", "待建设"],
    ], [1800, 4700, 2860])

    chapter(doc, "第五章  系统功能与交互设计")
    doc.add_heading("5.1 主界面与导航", level=2)
    add_para(doc, "当前 React 前端围绕招聘业务组织七项主导航：主页、岗位管理、人岗匹配、岗位能力图谱、评估结果、特别关注和招聘趋势。岗位管理内部进一步提供全部岗位、新岗位发现和岗位能力管理入口。页面在服务不可用时显示明确告警，并尽量保留仍可使用的本地数据。")
    add_table(doc, ["页面", "主要交互", "输出"], [
        ["岗位管理", "搜索、分页、详情、新增、采集刷新", "岗位列表、来源与技能标签"],
        ["人岗匹配", "上传/输入简历、选择岗位、发起评估", "得分、技能缺口、亮点与建议"],
        ["岗位能力图谱", "选择岗位/候选人、查看节点关系", "能力结构、关系提示和可视化"],
        ["评估结果", "按全部/优秀/待复核筛选", "候选人评估明细与跟进入口"],
        ["特别关注", "收藏/取消候选人、查看联系方式", "重点人才清单"],
        ["招聘趋势", "选择岗位、技能和时间范围", "月度需求折线和来源数量"],
    ], [1800, 3900, 3660])

    doc.add_heading("5.2 招聘管理与候选人协同", level=2)
    add_bullets(doc, [
        "岗位详情展示职责、任职要求、技能、薪资、更新时间和原始来源。",
        "候选人评估记录与岗位、得分、技能缺口和匹配亮点关联。",
        "面试工作台支持候选人、岗位、时间、面试官、地点/链接、标签和备注。",
        "特别关注清单用于集中跟进重点候选人，并可直接进入人才能力图谱。",
    ])

    doc.add_heading("5.3 管理后台与可运维性", level=2)
    add_para(doc, "FastAPI 内置管理页面覆盖运行日志、数据质量、ETL、样例数据、AI Hub 和系统设置。接口同时提供完整健康检查、字段覆盖率、质量规则和同步操作。该管理后台更偏开发与竞赛演示环境，正式生产仍需完善角色授权、审计留存和操作确认。")

    doc.add_heading("5.4 可视化与可解释报告", level=2)
    add_para(doc, "系统通过岗位能力图、技能趋势、评估得分、技能标签、版本差异和审核历史形成多层解释。当前图表主要由 React 组件与 SVG/CSS 绘制，并未使用原目录列出的 ECharts 或 Three.js。后续可增加能力雷达图、匹配置信区间、趋势显著性和证据覆盖率等指标。")

    doc.add_heading("5.5 体验现状与改进点", level=2)
    add_table(doc, ["体验项", "现状", "建议"], [
        ["响应式", "已有移动端适配和历史验收", "补充最新多尺寸截图与自动化回归"],
        ["错误提示", "部分接口异常可降级显示", "统一错误码、重试入口与服务状态说明"],
        ["性能", "本次生产构建通过", "主 JS 约 800.56 kB，建议路由级动态分包"],
        ["无障碍", "图谱组件有部分键盘支持", "补充系统性 WCAG 检查与屏幕阅读器测试"],
        ["证据展示", "RAG 和审核记录已有基础", "统一来源卡片、置信度和时间口径"],
    ], [1800, 3500, 4060])

    chapter(doc, "第六章  系统工程实现")
    doc.add_heading("6.1 前端工程实现", level=2)
    add_para(doc, "正式前端位于 talentmatch-frontend，技术栈为 React 19、TypeScript 5.8、Vite 6 和 Express 4。Express 既提供开发/生产入口，也承担 API 网关、简历文件上传及 PDF/DOCX/OCR 解析辅助。前端使用 GSAP、Motion 和 Lucide React 完成交互与图标，未采用 Vue、Element Plus 或 Pinia。")
    add_table(doc, ["工程项", "实现"], [
        ["构建", "Vite 构建浏览器资源，esbuild 打包 server.ts 为 CommonJS 服务"],
        ["类型检查", "tsc --noEmit"],
        ["网关", "Express 转发 FastAPI 与 Java API"],
        ["文件解析", "mammoth、pdf-parse、tesseract.js"],
        ["页面组织", "App.tsx 主导航 + PlatformPages + 竞赛功能组件"],
        ["部署", "3000 端口，支持 npm run dev / build / start"],
    ], [2200, 7160])

    doc.add_heading("6.2 Python 主服务实现", level=2)
    add_para(doc, "Python 服务采用 FastAPI，而非原目录中的 Flask。路由覆盖认证、岗位存储、Elasticsearch 搜索、技能与趋势分析、Milvus 向量检索、竞赛核心、新岗位审核、RAG、公司评估提供方和 AI Hub。SQLAlchemy/PyMySQL、Neo4j 驱动、Elasticsearch 客户端和 PyMilvus 分别连接不同数据服务。")
    add_bullets(doc, [
        "认证：登录、当前用户、退出和演示账号初始化；使用密码哈希与 JWT。",
        "存储：MySQL 岗位查询、Neo4j 子图和摘要、Elasticsearch 搜索与聚合。",
        "向量：Milvus 人才画像 upsert、向量搜索与混合搜索。",
        "竞赛能力：岗位发现、审核、版本差异、全景、证据生成和审计。",
        "平台能力：AI 提供方/模型管理、聊天转发、管理后台与完整健康检查。",
    ])

    doc.add_heading("6.3 Java 分析服务实现", level=2)
    add_para(doc, "Java 服务使用 JDK 21 自带 HttpServer，不是 Spring Boot 工程。App.java 注册健康、岗位、图谱、演化、数据质量、ETL 摘要、知识图谱摘要、样例、真实岗位、匹配、AI 洞察和岗位发现等接口；KnowledgeService 与 CSV 数据产物交互，MatchAiAnalyzer 提供禁用模式和 OpenAI 兼容模式。该实现轻量、依赖少，但在路由治理、并发、鉴权和可观测性方面不等同于企业级 Spring 体系。")

    doc.add_heading("6.4 数据存储与基础设施", level=2)
    add_table(doc, ["组件", "版本/端口", "职责", "当前说明"], [
        ["MySQL", "8.4 / 3307", "岗位与业务数据", "运行时主事务存储"],
        ["Elasticsearch", "8.13.4 / 9200", "岗位全文检索与聚合", "支持分页、预览和全量接口"],
        ["Neo4j", "5.26 / 7474,7687", "岗位能力图谱", "KgNode + KG_RELATION"],
        ["Milvus", "2.6.19 / 19530", "人才与证据向量检索", "依赖 etcd 与 MinIO"],
        ["MinIO", "Milvus 依赖", "对象存储", "尚非应用级学习资源库"],
        ["Redis", "未配置", "缓存/状态", "原目录规划，当前未落地"],
    ], [1500, 1800, 2800, 3260])

    doc.add_heading("6.5 大模型与外部服务集成", level=2)
    add_para(doc, "系统支持 Gemini，以及 DeepSeek/OpenAI 兼容 API。模型调用通过环境变量和 AI Hub 配置，真实密钥应保存在本地配置并被 Git 忽略。没有密钥时，DeepSeek 抽取脚本进入 rule_based/dry_run 模式，匹配与核心数据流程仍可运行。当前 OCR 优先本地处理；语音识别、TTS 和数字人服务尚未进入主工程。")

    doc.add_heading("6.6 部署与运维", level=2)
    add_numbers(doc, [
        "Docker Compose 启动 MySQL、Neo4j、Elasticsearch、Milvus、etcd 和 MinIO。",
        "执行 bootstrap_storage.py 和 sync_mysql_to_es.py 初始化并同步数据。",
        "编译并启动 Java 8081，启动 FastAPI 8080，再启动前端 3000。",
        "通过 /api/health、容器健康状态、前端网关健康接口和存储计数脚本验证。",
        "Windows 推荐 start.ps1，Linux/macOS 可使用 start.sh；竞赛部署另有 deploy 目录。",
    ])

    doc.add_heading("6.7 安全与隐私", level=2)
    add_bullets(doc, [
        "密码使用 bcrypt，接口使用 JWT 认证基础；后续需完成更细粒度 RBAC。",
        "密钥、生产密码、简历和候选人数据禁止提交仓库；示例配置与真实配置分离。",
        "简历文本、DOCX 和 PDF 支持本地解析，避免默认发送给外部模型。",
        "公司评估提供方对密钥和错误内容进行脱敏，外部请求配置超时和错误映射。",
        "开发环境默认账号与无鉴权基础设施不能直接暴露公网，生产部署必须更换凭据并启用网络隔离。",
    ])

    chapter(doc, "第七章  系统测试与效果评价")
    doc.add_heading("7.1 测试体系", level=2)
    add_para(doc, "仓库包含 41 个 Python 测试文件，覆盖 API、认证、安全、采集适配器、ETL、存储、搜索、Milvus、竞赛核心、RAG、公司评估、准确率与迁移等。前端提供 TypeScript 类型检查、生产构建、Playwright 冒烟和响应式检查脚本。测试结果必须按“本次直接验证”和“历史报告”分开描述。")

    doc.add_heading("7.2 本次直接验证结果（2026-07-22）", level=2)
    add_table(doc, ["验证项", "结果", "说明"], [
        ["前端 TypeScript 检查", "通过", "npm run lint（tsc --noEmit）"],
        ["前端生产构建", "通过", "Vite 处理 2,142 个模块，esbuild 服务端打包完成"],
        ["构建体积", "有警告", "主 JS 800.56 kB，gzip 250.20 kB，建议代码分包"],
        ["Python 全量测试", "未重跑", "当前 .venv 与文档运行时均未安装 pytest"],
        ["当前数据计数", "已核对", "546 岗位、1,527 技能证据；图谱产物计数另见 7.4"],
    ], [2200, 1800, 5360])
    add_callout(doc, "说明", "本次未为撰写文档临时安装测试依赖，因此不把仓库历史“322 passed”当作本次运行结果。", PALE_GOLD)

    doc.add_heading("7.3 历史验收与基准结果", level=2)
    add_table(doc, ["证据", "结果", "适用边界"], [
        ["历史项目验收报告", "322 passed，覆盖率 67.65%", "历史环境结果，需在最终提交基线复跑"],
        ["确定性 MVP 回归集", "165 例，六项指标均为 1.0", "策划样例，不代表生产准确率"],
        ["岗位文本人工固定留出集", "24 例；技能 P=0.7647、R=0.8667、F1=0.8125；分类准确率 0.6667", "单一审核者、小样本诊断；非简历评测"],
        ["检索 qrels", "4 个查询；MRR@10=1.0，NDCG@10=0.9315", "查询量很小，需扩充池化与双人标注"],
        ["竞赛正式标注框架", "JD 200、简历 30、人岗 600，当前均 0 标注", "尚不能形成正式竞赛准确率"],
    ], [2200, 3300, 3860])

    doc.add_heading("7.4 数据与指标一致性检查", level=2)
    add_table(doc, ["数据口径", "时间", "岗位/技能规模", "结论"], [
        ["历史流水线清单", "2026-07-15", "55,110 岗位 / 69,291 技能证据", "用于生成当前留存图谱产物"],
        ["当前采集与 ETL 清单", "2026-07-20", "546 岗位 / 1,527 技能证据", "当前直接可复现快照"],
        ["图谱清单", "2026-07-15", "907 节点 / 1,806 边", "与当前 ETL 时间口径不一致"],
    ], [2100, 1600, 3000, 2660])
    add_para(doc, "最终提交前应执行一次“冻结数据—全流水线重跑—存储同步—测试—截图—文档更新”的发布流程。所有页面数字、PPT 数字、演示视频和文档表格必须来自同一个冻结版本。")

    doc.add_heading("7.5 后续验收计划", level=2)
    add_numbers(doc, [
        "为 .venv 安装 requirements-dev.txt 并连续执行全量 pytest；保存机器、版本、耗时和覆盖率。",
        "完成两名独立标注者对 200 条 JD、30 份简历和 600 个人岗对的标注，计算一致性。",
        "扩大检索查询和候选池，报告 MRR、NDCG、Recall@K 与来源覆盖率。",
        "按不同岗位族、经验层级和简历格式分层报告匹配误差，不只给总体平均。",
        "补充性能、并发、长期稳定、安全、隐私和公平性测试。",
        "固定竞赛发布数据并重新生成图谱、趋势、仓储产物、演示截图和所有计数。",
    ])

    chapter(doc, "第八章  技术创新与应用价值")
    doc.add_heading("8.1 技术创新点", level=2)
    add_table(doc, ["创新点", "项目体现", "边界说明"], [
        ["动态岗位能力图谱", "岗位、技能、能力维度、月度趋势和版本差异统一表达", "当前以历史趋势展示为主，未做预测模型"],
        ["混合可解释匹配", "规则权重、技能别名、维度聚合、向量检索和可选模型解释", "评分仍需独立标注集校准"],
        ["证据约束生成", "生成前检索、来源引用、低置信度拦截和审计轨迹", "不是完整生产级知识问答平台"],
        ["人机审核闭环", "新岗位发现、审核意见、审核历史和版本比较", "大规模审核效率尚未验证"],
        ["离线可运行架构", "无 API Key 时使用规则和 dry-run 结果保持核心闭环", "复杂语义解释能力会下降"],
    ], [2100, 4400, 2860])

    doc.add_heading("8.2 与传统招聘系统的对比", level=2)
    add_table(doc, ["维度", "传统模式", "TalentMatch"], [
        ["岗位模型", "静态岗位模板", "带版本和时间趋势的岗位能力图谱"],
        ["匹配方式", "关键词计数", "别名归一、权重、维度和证据的混合评估"],
        ["输出形式", "排名或单一得分", "得分、命中/缺失、来源、建议和审核状态"],
        ["AI 使用", "直接生成文本", "可选增强，证据检索和本地规则兜底"],
        ["数据治理", "来源和质量不可见", "来源登记、内容哈希、质量扣分和运行清单"],
    ], [1800, 3500, 4060])

    doc.add_heading("8.3 应用价值", level=2)
    add_bullets(doc, [
        "企业招聘：减少岗位和简历表达差异造成的漏筛，为复核提供结构化证据。",
        "岗位标准：利用技能趋势和版本差异更新岗位说明与能力模型。",
        "人才培养：把技能缺口转化为阶段性发展建议，为转岗和内训提供依据。",
        "高校就业：将真实岗位能力变化用于课程对齐和就业指导。",
        "数据运营：通过质量报告、来源登记和审计轨迹提高数据可治理性。",
    ])

    doc.add_heading("8.4 项目局限与风险控制", level=2)
    add_table(doc, ["局限/风险", "影响", "控制方向"], [
        ["当前采集量与历史产物不一致", "展示数字可能自相矛盾", "冻结基线并全链路重跑"],
        ["正式人工标注未完成", "不能宣称达到生产准确率", "双人标注、一致性与分层指标"],
        ["外部模型不稳定", "解释质量和可用性波动", "超时、降级、本地规则与审计"],
        ["岗位数据偏差", "特定企业/城市过度代表", "扩大合法来源并报告分布"],
        ["隐私与公平风险", "候选人权益受影响", "数据最小化、人工复核、公平性评估"],
        ["工程复杂度", "多存储部署成本较高", "提供轻量模式与一键健康检查"],
    ], [2100, 3200, 4060])

    chapter(doc, "第九章  总结与展望")
    doc.add_heading("9.1 项目成果总结", level=2)
    add_para(doc, "TalentMatch 已形成一个可展示、可扩展的人岗匹配与岗位能力分析原型：前端覆盖招聘核心页面，FastAPI 提供数据、检索、向量、审核和 AI 管理能力，Java 服务提供轻量规则匹配和分析接口，多存储基础设施支撑事务、搜索、图谱和向量场景，数据生产链路保留来源、质量和版本证据。")
    add_para(doc, "项目最有价值的部分不是单次模型调用，而是把岗位数据治理、能力图谱、可解释匹配和人工审核组织在同一闭环中。与此同时，当前材料存在数据基线不统一、正式标注未完成、多智能体培训功能尚未落地等问题。本初稿已将这些边界显式化，便于下一阶段集中补齐。")

    doc.add_heading("9.2 当前完成情况", level=2)
    add_table(doc, ["维度", "初步判断", "依据"], [
        ["工程闭环", "较完整", "采集、ETL、图谱、检索、匹配、审核、展示和部署均有代码/材料"],
        ["技术创新", "有亮点", "动态能力图谱、混合匹配、证据约束和离线兜底"],
        ["用户体验", "基础较好", "多角色页面、响应式设计、错误降级；仍需性能优化"],
        ["实用价值", "方向明确", "企业招聘、岗位标准、人才发展和就业指导"],
        ["量化证据", "不足", "当前基线不一致，正式双人标注为 0"],
        ["多智能体培训", "未完成", "应作为后续扩展，不纳入当前完成率"],
    ], [1900, 1800, 5660])

    doc.add_heading("9.3 后续优化路线", level=2)
    add_table(doc, ["阶段", "重点任务", "验收产物"], [
        ["阶段一：发布基线", "冻结数据、全流水线重跑、复测、统一数字", "发布清单、测试报告、截图和演示包"],
        ["阶段二：准确率", "双人标注、评分校准、检索扩测、错误分析", "正式指标、混淆矩阵和误差案例"],
        ["阶段三：可信智能", "更强向量模型、混合召回、重排序、证据覆盖率", "RAG 评估与审计报告"],
        ["阶段四：智能体协同", "任务编排、职责协议、冲突消解与可视化", "可复现实验和协同轨迹"],
        ["阶段五：培训扩展", "岗位能力到课程资源、练习、评估和路径更新", "企业内训/高校试点与用户反馈"],
    ], [2000, 4700, 2660])

    chapter(doc, "参考资料与附录")
    doc.add_heading("参考资料（项目内）", level=2)
    add_bullets(doc, [
        "README.md：当前技术栈、启动方式、服务端口与项目结构。",
        "competition-delivery/01—08、11：设计实现、架构、治理、审核、测试、案例、部署与检查清单。",
        "docs/architecture.md、docs/mvp-scope.md：架构边界与 MVP 范围。",
        "docs/reports/：项目完成审计、交付验证和前端验收记录。",
        "data/collection_report.json、data/etl/etl_manifest.json、data/kg/kg_manifest.json：当前与历史数据清单。",
        "data/benchmarks/*.json：回归集、人工留出集、检索 qrels 与竞赛标注状态。",
        "app/、backend/、talentmatch-frontend/、scripts/、deploy/：实际工程源代码与部署脚本。",
    ])

    doc.add_heading("附录 A：当前关键数据口径", level=2)
    add_table(doc, ["指标", "数值", "来源/时间"], [
        ["当前采集岗位", "546", "collection_report，2026-07-20"],
        ["当前统一技能证据", "1,527", "etl_manifest，2026-07-20"],
        ["当前活跃采集来源", "4", "腾讯、华为、百度、美团"],
        ["图谱节点", "907", "kg_manifest，2026-07-15"],
        ["图谱关系", "1,806", "kg_manifest，2026-07-15"],
        ["岗位别名", "34,094", "kg_manifest，2026-07-15"],
        ["技能趋势记录", "2,932", "kg_manifest，2026-07-15"],
        ["图谱版本", "22", "kg_manifest，2026-07-15"],
    ], [3000, 1800, 4560])

    doc.add_heading("附录 B：核心服务与端口", level=2)
    add_table(doc, ["服务", "端口/地址", "用途"], [
        ["TalentMatch Web", "3000", "React 前端与 Express 网关"],
        ["FastAPI", "8080", "数据、搜索、认证、图谱、RAG 与管理 API"],
        ["Java 分析服务", "8081", "规则匹配、演化与兼容分析接口"],
        ["MySQL", "3307", "业务数据"],
        ["Elasticsearch", "9200", "搜索与聚合"],
        ["Neo4j", "7474 / 7687", "能力图谱"],
        ["Milvus", "19530 / 9091", "向量检索与管理界面"],
    ], [2600, 2200, 4560])

    doc.add_heading("附录 C：最终版待补材料清单", level=2)
    add_bullets(doc, [
        "统一发布基线后的数据规模、来源分布、质量等级和图谱计数。",
        "最新的全量 Python 测试、前端 E2E、性能、安全和稳定性报告。",
        "两名以上标注者完成的 JD、简历、人岗匹配和检索评估结果。",
        "系统关键页面截图、架构部署图、完整业务流程图和异常降级截图。",
        "典型案例：至少三组差异化候选人输入、匹配过程、证据和结果。",
        "正式 API 清单、数据库表结构、Neo4j Schema 和环境变量说明。",
        "数据合规、隐私、偏见控制与人工复核制度。",
        "十分钟演示视频、PPT 与本文档数字一致性检查。",
    ])

    # Metadata and save.
    props = doc.core_properties
    props.title = "TalentMatch 人岗匹配智能评估系统项目说明书（初稿）"
    props.subject = "竞赛项目初步说明文档"
    props.author = "TalentMatch 项目组"
    props.keywords = "TalentMatch, 人岗匹配, 岗位能力图谱, 可解释AI, 初稿"
    props.comments = "基于 2026-07-22 当前仓库与 competition-delivery 材料整理"
    doc.save(OUT_FILE)
    print(OUT_FILE)


if __name__ == "__main__":
    build_document()
