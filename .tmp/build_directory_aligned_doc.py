import json
import re
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Inches, Pt, RGBColor


ROOT = Path(r"D:\2")
TMP = ROOT / ".tmp"
OUT_DOCX = ROOT / "TalentMatch_项目说明书_目录对齐补全版.docx"
OUT_ASSIGN = ROOT / "TalentMatch_目录逐项分工与完成度.md"
OUT_AUDIT = TMP / "directory_aligned_build_audit.json"

BLUE = "245B78"
DARK = "17324D"
MUTED = "5D6B78"
LIGHT = "EEF4F7"
GOLD = "A66A00"
RED = "9B2C2C"
GREEN = "2E6B57"
INK = "1D2630"


def number_depth(number: str) -> int:
    return number.count(".") + 1


outline = json.loads((TMP / "outline.json").read_text(encoding="utf-8"))


def parse_sections(path: Path):
    lines = path.read_text(encoding="utf-8").splitlines()
    result = {}
    current = None
    for line in lines:
        match = re.match(r"^#{1,3}\s+(?:第)?(\d+(?:\.\d+){0,2})(?:章)?(?:\s+)(.+?)\s*$", line)
        if match:
            current = match.group(1)
            result.setdefault(current, [])
            continue
        if line.startswith("#") and current is not None:
            current = None
            continue
        if current is not None:
            result[current].append(line)
    return result


sections = {}
for source in (TMP / "draft_ch1_3.md", TMP / "draft_ch4_7.md"):
    sections.update(parse_sections(source))


def set_cell_shading(cell, fill):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), fill)


def set_cell_margins(cell, top=100, start=120, bottom=100, end=120):
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for edge, value in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        node = tc_mar.find(qn(f"w:{edge}"))
        if node is None:
            node = OxmlElement(f"w:{edge}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")


def set_table_geometry(table, widths_dxa):
    table.autofit = False
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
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
    tbl_ind.set(qn("w:w"), "120")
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
            cell.width = Inches(widths_dxa[idx] / 1440)
            tc_pr = cell._tc.get_or_add_tcPr()
            tc_w = tc_pr.find(qn("w:tcW"))
            if tc_w is None:
                tc_w = OxmlElement("w:tcW")
                tc_pr.append(tc_w)
            tc_w.set(qn("w:w"), str(widths_dxa[idx]))
            tc_w.set(qn("w:type"), "dxa")
            set_cell_margins(cell)
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER


def set_font(run, east="宋体", west="Times New Roman", size=10.5, bold=False, color=INK, italic=False):
    run.font.name = west
    run._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), east)
    run._element.get_or_add_rPr().rFonts.set(qn("w:ascii"), west)
    run._element.get_or_add_rPr().rFonts.set(qn("w:hAnsi"), west)
    run.font.size = Pt(size)
    run.bold = bold
    run.italic = italic
    run.font.color.rgb = RGBColor.from_string(color)


def add_inline(paragraph, text, *, size=10.5, color=INK):
    chunks = re.split(r"(\*\*.+?\*\*|`.+?`)", text)
    for chunk in chunks:
        if not chunk:
            continue
        if chunk.startswith("**") and chunk.endswith("**"):
            set_font(paragraph.add_run(chunk[2:-2]), size=size, bold=True, color=color)
        elif chunk.startswith("`") and chunk.endswith("`"):
            set_font(paragraph.add_run(chunk[1:-1]), east="等线", west="Consolas", size=size - 0.5, color=DARK)
        else:
            set_font(paragraph.add_run(chunk), size=size, color=color)


def configure_doc(doc):
    section = doc.sections[0]
    section.page_width = Inches(8.5)
    section.page_height = Inches(11)
    section.top_margin = Inches(0.82)
    section.bottom_margin = Inches(0.78)
    section.left_margin = Inches(0.9)
    section.right_margin = Inches(0.9)
    section.header_distance = Inches(0.35)
    section.footer_distance = Inches(0.35)

    normal = doc.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    normal.font.size = Pt(10.5)
    normal.font.color.rgb = RGBColor.from_string(INK)
    normal.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    normal.paragraph_format.line_spacing = 1.32
    normal.paragraph_format.space_after = Pt(5)

    configs = {
        "Heading 1": (16, DARK, 18, 9, "黑体"),
        "Heading 2": (13, BLUE, 13, 6, "黑体"),
        "Heading 3": (11, DARK, 9, 4, "黑体"),
    }
    for name, (size, color, before, after, east) in configs.items():
        style = doc.styles[name]
        style.font.name = "Arial"
        style._element.rPr.rFonts.set(qn("w:eastAsia"), east)
        style.font.size = Pt(size)
        style.font.bold = True
        style.font.color.rgb = RGBColor.from_string(color)
        style.paragraph_format.space_before = Pt(before)
        style.paragraph_format.space_after = Pt(after)
        style.paragraph_format.keep_with_next = True
        style.paragraph_format.line_spacing = 1.12
        if name == "Heading 1":
            style.paragraph_format.page_break_before = True

    for name in ("List Bullet", "List Number"):
        style = doc.styles[name]
        style.font.name = "Times New Roman"
        style._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
        style.font.size = Pt(10.5)
        style.paragraph_format.left_indent = Inches(0.5)
        style.paragraph_format.first_line_indent = Inches(-0.25)
        style.paragraph_format.space_after = Pt(4)
        style.paragraph_format.line_spacing = 1.22


def set_running_parts(section):
    header = section.header
    p = header.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(0)
    set_font(p.add_run("TalentMatch  项目说明书（目录对齐补全版）"), east="等线", west="Arial", size=8.5, color=MUTED)
    footer = section.footer
    p = footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(0)
    set_font(p.add_run("—  "), east="等线", west="Arial", size=8, color=MUTED)
    fld = OxmlElement("w:fldSimple")
    fld.set(qn("w:instr"), "PAGE")
    p._p.append(fld)
    set_font(p.add_run("  —"), east="等线", west="Arial", size=8, color=MUTED)


def add_body(doc, text, *, indent=True, note=False):
    p = doc.add_paragraph()
    p.paragraph_format.first_line_indent = Cm(0.74) if indent else None
    p.paragraph_format.keep_together = False
    if note:
        p.paragraph_format.left_indent = Cm(0.5)
        p.paragraph_format.right_indent = Cm(0.3)
        p.paragraph_format.first_line_indent = None
        p.paragraph_format.space_before = Pt(4)
        p.paragraph_format.space_after = Pt(7)
        p_pr = p._p.get_or_add_pPr()
        shd = OxmlElement("w:shd")
        shd.set(qn("w:fill"), "F5F1E6")
        p_pr.append(shd)
        add_inline(p, text, size=9.5, color="6E5200")
    else:
        add_inline(p, text)
    return p


def add_table(doc, rows):
    if not rows:
        return
    cols = max(len(r) for r in rows)
    rows = [r + [""] * (cols - len(r)) for r in rows]
    table = doc.add_table(rows=len(rows), cols=cols)
    table.style = "Table Grid"
    lengths = [max(4, max(len(r[i]) for r in rows)) for i in range(cols)]
    total = sum(lengths)
    widths = [max(950, int(9360 * n / total)) for n in lengths]
    delta = 9360 - sum(widths)
    widths[-1] += delta
    if widths[-1] < 950:
        deficit = 950 - widths[-1]
        donor = max(range(cols - 1), key=lambda i: widths[i]) if cols > 1 else 0
        widths[donor] -= deficit
        widths[-1] = 950
    set_table_geometry(table, widths)
    for r_idx, row in enumerate(rows):
        tr_pr = table.rows[r_idx]._tr.get_or_add_trPr()
        cant_split = OxmlElement("w:cantSplit")
        tr_pr.append(cant_split)
        if r_idx == 0:
            repeat = OxmlElement("w:tblHeader")
            repeat.set(qn("w:val"), "true")
            tr_pr.append(repeat)
        for c_idx, value in enumerate(row):
            cell = table.cell(r_idx, c_idx)
            if r_idx == 0:
                set_cell_shading(cell, LIGHT)
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.12
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if (r_idx == 0 or len(value) <= 12) else WD_ALIGN_PARAGRAPH.LEFT
            add_inline(p, value, size=8.8 if cols >= 4 else 9.2, color=DARK if r_idx == 0 else INK)
            for run in p.runs:
                run.bold = r_idx == 0
    after = doc.add_paragraph()
    after.paragraph_format.space_after = Pt(1)


def add_markdown_blocks(doc, lines):
    i = 0
    while i < len(lines):
        raw = lines[i].rstrip()
        line = raw.strip()
        if not line:
            i += 1
            continue
        if line.startswith("|") and line.endswith("|"):
            table_lines = []
            while i < len(lines) and lines[i].strip().startswith("|") and lines[i].strip().endswith("|"):
                table_lines.append(lines[i].strip())
                i += 1
            parsed = [[c.strip() for c in row.strip("|").split("|")] for row in table_lines]
            if len(parsed) >= 2 and all(re.fullmatch(r":?-{3,}:?", x) for x in parsed[1]):
                parsed.pop(1)
            add_table(doc, parsed)
            continue
        if line.startswith(">"):
            add_body(doc, line.lstrip("> "), indent=False, note=True)
        elif re.match(r"^[-*]\s+", line):
            p = doc.add_paragraph(style="List Bullet")
            add_inline(p, re.sub(r"^[-*]\s+", "", line))
        elif re.match(r"^\d+\.\s+", line):
            p = doc.add_paragraph(style="List Number")
            add_inline(p, re.sub(r"^\d+\.\s+", "", line))
        elif line.startswith("#"):
            level = len(line) - len(line.lstrip("#"))
            doc.add_heading(line[level:].strip(), level=min(3, level))
        else:
            add_body(doc, line)
        i += 1


def add_caption(doc, text):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(3)
    p.paragraph_format.space_after = Pt(8)
    set_font(p.add_run(text), east="宋体", west="Times New Roman", size=9, color=MUTED)


def add_figure(doc, path, caption, width=6.45):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.keep_with_next = True
    run = p.add_run()
    shape = run.add_picture(str(path), width=Inches(width))
    shape._inline.docPr.set("descr", caption)
    shape._inline.docPr.set("title", caption)
    add_caption(doc, caption)


def add_cover(doc):
    for _ in range(4):
        doc.add_paragraph()
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(10)
    set_font(p.add_run("TalentMatch"), east="等线", west="Arial", size=30, bold=True, color=DARK)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(12)
    set_font(p.add_run("岗位能力图谱与人才智能匹配平台"), east="黑体", west="Arial", size=20, bold=True, color=BLUE)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(35)
    set_font(p.add_run("项目说明书 · 目录对齐补全版"), east="等线", west="Arial", size=13, color=MUTED)
    table = doc.add_table(rows=5, cols=2)
    table.style = "Table Grid"
    set_table_geometry(table, [2300, 7060])
    metadata = [
        ("项目编号", "XH-202621"),
        ("当前展示口径", "546条在招岗位 · 156个标准岗位族 · 1130条图谱关系"),
        ("数据来源", "腾讯、美团、华为、百度4个官方招聘渠道"),
        ("文档状态", "按指定7章目录补写并统一事实边界"),
        ("编制日期", "2026年8月12日"),
    ]
    for i, (label, value) in enumerate(metadata):
        set_cell_shading(table.cell(i, 0), LIGHT)
        for j, text in enumerate((label, value)):
            p = table.cell(i, j).paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if j == 0 else WD_ALIGN_PARAGRAPH.LEFT
            set_font(p.add_run(text), east="等线", west="Arial", size=9.5, bold=(j == 0), color=DARK if j == 0 else INK)


def add_front_matter(doc):
    doc.add_heading("编写与事实口径说明", level=1)
    add_body(doc, "本说明书依据用户指定目录重组现有材料，并补写原稿中缺失或仅部分覆盖的内容。原盘点显示，84个三级标题中60个已有可迁移内容、22个仅部分完成、2个缺失；本版已为全部三级标题形成正文。对尚未完成的工程能力，不以文字补写替代真实实现或实测，而是明确写入当前边界、测试方案和待办。")
    add_table(doc, [
        ["口径类别", "统一表述", "禁止混写"],
        ["竞赛展示快照", "546条岗位、156个岗位族、1130条关系、4个官方渠道", "不得与历史累计ETL或旧图谱规模相加"],
        ["规则稳定性", "165条确定性回归", "不得表述为生产准确率"],
        ["小样本诊断", "24条单标注者holdout；技能F1=0.8125，岗位分类准确率=0.6667", "不得外推为正式效果结论"],
        ["当前未完成", "生产级RAG、扫描件OCR、评分校准、趋势预测、正式并发压测", "不得表述为已上线或已验证"],
    ])
    doc.add_heading("目录", level=1)
    for number, title in outline:
        depth = number_depth(number)
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Cm((depth - 1) * 0.65)
        p.paragraph_format.space_after = Pt(2 if depth == 3 else 4)
        p.paragraph_format.line_spacing = 1.0
        set_font(p.add_run(f"{number} {title}"), east="等线" if depth > 1 else "黑体", west="Arial", size={1: 10.5, 2: 9.5, 3: 8.5}[depth], bold=(depth < 3), color=DARK if depth < 3 else MUTED)
    for title in ("参考文献", "附录A 主张与证据对照", "附录B 核心指标定义", "附录C 技术组件审查与成熟度"):
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(3)
        set_font(p.add_run(title), east="黑体", west="Arial", size=10.5, bold=True, color=DARK)


def append_references_and_appendices(doc):
    lines = (TMP / "draft_references_appendices.md").read_text(encoding="utf-8").splitlines()
    current = []
    for line in lines:
        if line.startswith("# "):
            if current:
                add_markdown_blocks(doc, current)
                current = []
            doc.add_heading(line[2:].strip(), level=1)
        elif line.startswith("## "):
            if current:
                add_markdown_blocks(doc, current)
                current = []
            doc.add_heading(line[3:].strip(), level=2)
        else:
            current.append(line)
    if current:
        add_markdown_blocks(doc, current)


partial = {
    "1.1.1", "1.1.2", "1.1.3", "2.3.3", "2.5.1", "2.5.2", "2.5.3", "3.4.4",
    "4.4.1", "4.5.2", "5.1.3", "5.3.2", "5.5.1", "5.5.2", "6.1.4", "6.1.5",
    "6.3.2", "6.3.3", "6.4.1", "6.4.2", "6.4.3", "6.5.1",
}
missing = {"1.3.3", "6.5.2"}
gpt_owner = {
    "1.1.1", "1.1.2", "1.1.3", "1.2.1", "1.2.2", "1.2.3", "1.3.1", "1.3.3",
    "5.1.2", "5.1.3", "7.1", "7.2", "7.3",
}


def create_assignment_report():
    title_by_num = {n: t for n, t in outline}
    leaf_numbers = [n for n, _ in outline if number_depth(n) == 3]
    leaf_numbers += ["3.5", "7.1", "7.2", "7.3"]
    lines = [
        "# TalentMatch 目录逐项分工与完成度",
        "",
        "## 结论",
        "",
        "原始材料中84个三级标题的盘点结果为：完成60项、部分完成22项、缺失2项。本轮已将全部84个三级标题补齐成稿；另完成3.5、7.1—7.3、参考文献和附录A—C。‘补写完成’只代表文档正文完整，不代表生产级RAG、OCR、并发性能等工程事项已经真实实现或通过测试。",
        "",
        "## 主责边界",
        "",
        "- GPT：研究综述、痛点叙事、项目定位、竞品差异、总结与展望的初稿。",
        "- Codex：核心技术、架构、功能、创新、测试、参考文献、附录、仓库事实核验、口径统一、DOCX合并与版式校验。",
        "- 交叉复核：GPT草稿由Codex按仓库证据校正；Codex技术章节按可读性和目录一致性复核。",
        "",
        "## 逐项分工",
        "",
        "| 编号 | 标题 | 主责 | 原始状态 | 本轮结果 |",
        "|---|---|---|---|---|",
    ]
    for number in leaf_numbers:
        title = title_by_num[number]
        owner = "GPT主笔，Codex事实复核" if number in gpt_owner else "Codex主笔/统稿，GPT协作草拟"
        original = "缺失" if number in missing else ("部分完成" if number in partial else "完成")
        if original == "缺失":
            result = "已新写；未实测部分保留待测状态"
        elif original == "部分完成":
            result = "已补全；按已实现/部分实现/待验证分层"
        else:
            result = "已迁移、扩写并统一口径"
        lines.append(f"| {number} | {title} | {owner} | {original} | {result} |")
    lines += [
        "| 参考文献 | 文献格式与引用核验 | Codex主责 | 部分完成 | 已统一为16条；国内中文权威文献仍建议赛前补充 |",
        "| 附录A | 主张与证据对照 | Codex主责 | 完成 | 已扩写并按证据等级整理 |",
        "| 附录B | 核心指标定义 | Codex主责 | 完成 | 已统一数据、匹配、检索、RAG与系统指标 |",
        "| 附录C | 技术组件审查与成熟度 | Codex主责 | 完成 | 已按M0—M4成熟度重新审查 |",
        "",
        "## 仍不能写成‘已完成’的工程事项",
        "",
        "1. 生产级RAG及自动事实回查闭环。",
        "2. 扫描件OCR与复杂版式简历解析。",
        "3. 匹配分数校准、真实招聘结果关联和公平性评测。",
        "4. 双人独立标注、仲裁及正式检索/RAG指标。",
        "5. 系统性能与并发压测、生产级安全测试。",
        "6. 学习路径进度持久化与学习成效验证。",
        "7. 简历数据留存、删除、脱敏和审计闭环。",
    ]
    OUT_ASSIGN.write_text("\n".join(lines) + "\n", encoding="utf-8")


def build_doc():
    missing_content = []
    for number, _ in outline:
        if number_depth(number) == 3 or number in {"3.5", "7.1", "7.2", "7.3"}:
            chars = len("".join(sections.get(number, [])).strip())
            if chars < 40:
                missing_content.append({"number": number, "chars": chars})
    if missing_content:
        raise RuntimeError(f"Leaf sections lack content: {missing_content}")

    doc = Document()
    configure_doc(doc)
    set_running_parts(doc.sections[0])
    add_cover(doc)
    add_front_matter(doc)

    figures = {
        "1.3.2": (ROOT / "source_media" / "image2.png", "图1-1 TalentMatch主数据流示意图"),
        "2.2.2": (ROOT / "source_media" / "image3.png", "图2-1 岗位—技能—能力关系示意图"),
        "3.1.1": (ROOT / "source_media" / "image1.png", "图3-1 TalentMatch总体架构示意图"),
    }
    for number, title in outline:
        depth = number_depth(number)
        doc.add_heading(f"{number} {title}", level=depth)
        content = sections.get(number, [])
        if content:
            add_markdown_blocks(doc, content)
        if number in figures:
            add_figure(doc, *figures[number])

    append_references_and_appendices(doc)
    doc.core_properties.title = "TalentMatch 岗位能力图谱与人才智能匹配平台项目说明书"
    doc.core_properties.subject = "按指定目录补全的项目说明书"
    doc.core_properties.author = "TalentMatch项目团队"
    doc.core_properties.keywords = "岗位能力图谱, 人岗匹配, 动态演化, 数据治理, 证据约束"
    doc.save(OUT_DOCX)
    OUT_AUDIT.write_text(json.dumps({
        "outline_items": len(outline),
        "level_3_items": sum(1 for n, _ in outline if number_depth(n) == 3),
        "leaf_content_check": "pass",
        "output": str(OUT_DOCX),
        "assignment": str(OUT_ASSIGN),
    }, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    create_assignment_report()
    build_doc()
    print(OUT_DOCX)
    print(OUT_ASSIGN)
