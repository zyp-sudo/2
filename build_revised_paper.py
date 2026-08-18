from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.section import WD_SECTION
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.enum.style import WD_STYLE_TYPE
from pathlib import Path

OUT = Path(r"D:\2\TalentMatch_参赛论文重构版.docx")
MEDIA = Path(r"D:\2\source_media")
BLUE = "1F4E79"
LIGHT = "EAF1F8"
GRAY = "666666"
INK = "1F1F1F"


def font(run, name="宋体", size=10.5, bold=False, color=INK, italic=False):
    run.font.name = name
    run._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), name)
    run._element.get_or_add_rPr().rFonts.set(qn("w:ascii"), "Times New Roman")
    run._element.get_or_add_rPr().rFonts.set(qn("w:hAnsi"), "Times New Roman")
    run.font.size = Pt(size)
    run.bold = bold
    run.italic = italic
    run.font.color.rgb = RGBColor.from_string(color)
    return run


def shade(cell, fill):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = tcPr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tcPr.append(shd)
    shd.set(qn("w:fill"), fill)


def set_cell_margins(cell, top=80, start=120, bottom=80, end=120):
    tc = cell._tc
    tcPr = tc.get_or_add_tcPr()
    tcMar = tcPr.first_child_found_in("w:tcMar")
    if tcMar is None:
        tcMar = OxmlElement("w:tcMar")
        tcPr.append(tcMar)
    for m, v in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        node = tcMar.find(qn("w:" + m))
        if node is None:
            node = OxmlElement("w:" + m)
            tcMar.append(node)
        node.set(qn("w:w"), str(v))
        node.set(qn("w:type"), "dxa")


def set_repeat_table_header(row):
    trPr = row._tr.get_or_add_trPr()
    tblHeader = OxmlElement("w:tblHeader")
    tblHeader.set(qn("w:val"), "true")
    trPr.append(tblHeader)


def set_table_widths(table, widths):
    table.autofit = False
    tblPr = table._tbl.tblPr
    tblW = tblPr.first_child_found_in("w:tblW")
    if tblW is None:
        tblW = OxmlElement("w:tblW")
        tblPr.append(tblW)
    total = sum(widths)
    tblW.set(qn("w:w"), str(total))
    tblW.set(qn("w:type"), "dxa")
    grid = table._tbl.tblGrid
    for child in list(grid):
        grid.remove(child)
    for w in widths:
        col = OxmlElement("w:gridCol")
        col.set(qn("w:w"), str(w))
        grid.append(col)
    for row in table.rows:
        for i, cell in enumerate(row.cells):
            tcW = cell._tc.get_or_add_tcPr().first_child_found_in("w:tcW")
            if tcW is None:
                tcW = OxmlElement("w:tcW")
                cell._tc.get_or_add_tcPr().append(tcW)
            tcW.set(qn("w:w"), str(widths[i]))
            tcW.set(qn("w:type"), "dxa")
            set_cell_margins(cell)
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER


def add_table(doc, headers, rows, widths):
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, h in enumerate(headers):
        c = t.rows[0].cells[i]
        shade(c, LIGHT)
        p = c.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        font(p.add_run(h), "黑体", 9.5, True, BLUE)
    set_repeat_table_header(t.rows[0])
    for row in rows:
        cells = t.add_row().cells
        for i, value in enumerate(row):
            p = cells[i].paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if i == 0 or len(value) < 12 else WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.space_after = Pt(0)
            font(p.add_run(str(value)), "宋体", 9)
    set_table_widths(t, widths)
    doc.add_paragraph().paragraph_format.space_after = Pt(0)
    return t


def p(doc, text="", bold_lead=None, style=None, center=False, small=False):
    para = doc.add_paragraph(style=style)
    para.alignment = WD_ALIGN_PARAGRAPH.CENTER if center else WD_ALIGN_PARAGRAPH.JUSTIFY
    para.paragraph_format.first_line_indent = Pt(21) if not center and style is None else None
    para.paragraph_format.space_after = Pt(6)
    para.paragraph_format.line_spacing = 1.35
    if bold_lead and text.startswith(bold_lead):
        font(para.add_run(bold_lead), "黑体", 9.5 if small else 10.5, True)
        font(para.add_run(text[len(bold_lead):]), "宋体", 9.5 if small else 10.5)
    else:
        font(para.add_run(text), "宋体", 9.5 if small else 10.5)
    return para


def heading(doc, text, level=1):
    return doc.add_heading(text, level=level)


def figure(doc, filename, caption, width=6.2):
    path = MEDIA / filename
    if path.exists():
        q = doc.add_paragraph()
        q.alignment = WD_ALIGN_PARAGRAPH.CENTER
        q.paragraph_format.keep_with_next = True
        q.add_run().add_picture(str(path), width=Inches(width))
        cap = doc.add_paragraph()
        cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
        cap.paragraph_format.space_after = Pt(8)
        font(cap.add_run(caption), "宋体", 9, False, GRAY)


def page_break(doc):
    doc.add_page_break()


def add_toc(doc):
    para = doc.add_paragraph()
    para.paragraph_format.space_after = Pt(6)
    run = para.add_run()
    fld = OxmlElement("w:fldSimple")
    fld.set(qn("w:instr"), 'TOC \\o "1-3" \\h \\z \\u')
    placeholder = OxmlElement("w:r")
    text = OxmlElement("w:t")
    text.text = "请在Word中更新目录"
    placeholder.append(text)
    fld.append(placeholder)
    run._r.addnext(fld)


doc = Document()
sec = doc.sections[0]
sec.page_width = Inches(8.27)
sec.page_height = Inches(11.69)
sec.top_margin = Inches(0.9)
sec.bottom_margin = Inches(0.85)
sec.left_margin = Inches(1.0)
sec.right_margin = Inches(0.9)
sec.header_distance = Inches(0.45)
sec.footer_distance = Inches(0.45)

styles = doc.styles
normal = styles["Normal"]
normal.font.name = "Times New Roman"
normal._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
normal.font.size = Pt(10.5)
normal.paragraph_format.space_after = Pt(6)
normal.paragraph_format.line_spacing = 1.35
for name, size, before, after, color in [
    ("Heading 1", 16, 16, 9, BLUE),
    ("Heading 2", 13, 12, 6, BLUE),
    ("Heading 3", 11, 8, 4, "244062"),
]:
    st = styles[name]
    st.font.name = "黑体"
    st._element.rPr.rFonts.set(qn("w:eastAsia"), "黑体")
    st.font.size = Pt(size)
    st.font.bold = True
    st.font.color.rgb = RGBColor.from_string(color)
    st.paragraph_format.space_before = Pt(before)
    st.paragraph_format.space_after = Pt(after)
    st.paragraph_format.keep_with_next = True

caption_style = styles.add_style("Academic Caption", WD_STYLE_TYPE.PARAGRAPH)
caption_style.font.name = "宋体"
caption_style._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
caption_style.font.size = Pt(9)
caption_style.font.color.rgb = RGBColor.from_string(GRAY)

# running header and footer
h = sec.header.paragraphs[0]
h.alignment = WD_ALIGN_PARAGRAPH.RIGHT
font(h.add_run("TalentMatch 参赛论文重构版"), "宋体", 8.5, False, "777777")
f = sec.footer.paragraphs[0]
f.alignment = WD_ALIGN_PARAGRAPH.CENTER
font(f.add_run("TalentMatch · XH-202621"), "宋体", 8.5, False, "777777")

# Cover: editorial cover override for Chinese academic report
sp = doc.add_paragraph(); sp.paragraph_format.space_after = Pt(70)
q = doc.add_paragraph(); q.alignment = WD_ALIGN_PARAGRAPH.CENTER
font(q.add_run("大学生科技创新类比赛参赛论文"), "黑体", 12, True, BLUE)
q.paragraph_format.space_after = Pt(20)
q = doc.add_paragraph(); q.alignment = WD_ALIGN_PARAGRAPH.CENTER
font(q.add_run("多源异构数据驱动的岗位能力图谱\n与证据约束人岗匹配平台"), "黑体", 24, True, "17365D")
q.paragraph_format.space_after = Pt(14)
q = doc.add_paragraph(); q.alignment = WD_ALIGN_PARAGRAPH.CENTER
font(q.add_run("TalentMatch: A Multi-source Job Capability Graph and Evidence-grounded Person-Job Matching Platform"), "Times New Roman", 12, False, GRAY)
q.paragraph_format.space_after = Pt(34)
meta = [
    ("赛题编号", "XH-202621"),
    ("参赛单位", "____________________________"),
    ("团队成员", "____________________________"),
    ("指导教师", "____________________________"),
    ("提交日期", "2026年____月____日"),
]
for k, v in meta:
    q = doc.add_paragraph(); q.alignment = WD_ALIGN_PARAGRAPH.CENTER
    font(q.add_run(f"{k}："), "黑体", 11, True)
    font(q.add_run(v), "宋体", 11)
page_break(doc)

heading(doc, "摘要", 1)
p(doc, "公开招聘信息来源分散、岗位名称不统一，且岗位技能要求会随时间变化。仅依靠关键词匹配，难以区分技能是否真正具备，也难以说明匹配结果的依据。本文围绕赛题“多源异构数据驱动岗位和能力图谱构建与动态演化分析研究”，设计并实现 TalentMatch 平台。系统将公开招聘数据采集、质量治理、岗位归一、技能抽取、岗位能力图谱、简历解析、人岗匹配和证据约束解释组织为一条可运行链路。岗位能力图谱以岗位、技能和能力维度为核心实体，保留来源与时间信息；人岗匹配采用可复现的规则评分，并将命中证据、能力缺口和低置信度状态一并输出。当前网站口径包含546条在招岗位、156个标准岗位族和1130条图谱关系，接入4个官方招聘渠道。工程验证包括165条确定性回归；24条单标注者holdout上，岗位文本技能抽取F1为0.8125，岗位分类准确率为0.6667。上述结果仅用于诊断，尚不能替代双人标注和扩大样本后的正式评测。平台已支持岗位检索、图谱浏览、文本与扫描简历解析、简历评估、历史趋势、未来3至6个月的短期趋势预测、技能分布漂移检测和人工复核等主流程。短期预测提供预测区间并对稀疏序列停止外推，但受历史窗口较短限制，尚未完成独立回测。本文最后给出基线对比、消融实验和双人标注的补充方案，并明确OCR正式评测、分数校准、预测回测和生产级检索增强生成仍属于后续工作。")
p(doc, "关键词：岗位能力图谱；技能抽取；人岗匹配；多源数据治理；动态演化；证据约束", center=False)
heading(doc, "Abstract", 1)
p(doc, "Public job postings are distributed across heterogeneous sources, use inconsistent job titles, and change over time. Keyword matching alone cannot reliably distinguish mentioned skills from demonstrated capability or explain why a candidate fits a position. This paper presents TalentMatch, a runnable platform that connects multi-source job collection, data quality control, job normalization, skill extraction, capability graph construction, resume parsing, person-job matching, and evidence-grounded explanation. The deployed demonstration contains 546 active postings, 156 normalized job families, and 1,130 graph relations from four official recruitment channels. The engineering evaluation includes 165 deterministic regression cases. On a 24-item single-annotator holdout set, skill extraction reaches an F1 score of 0.8125 and job classification reaches an accuracy of 0.6667. These numbers are diagnostic rather than production-level claims. The system supports job search, graph exploration, resume assessment, historical trend analysis, and manual review. We also specify the additional baselines, ablations, and double-annotation protocol required before stronger accuracy claims can be made.")
p(doc, "Keywords: job capability graph; skill extraction; person-job matching; multi-source data governance; temporal evolution; evidence grounding")
page_break(doc)

heading(doc, "目录", 1)
add_toc(doc)
page_break(doc)

heading(doc, "1 绪论", 1)
heading(doc, "1.1 研究背景与问题", 2)
p(doc, "在线招聘信息能够反映岗位职责和技能需求，但这些信息并不能直接用于人才评价。不同企业对相近岗位使用不同名称，招聘文本的字段和表达方式也不一致。同一技能有时是硬性要求，有时只出现在业务背景描述中。数据一旦脱离来源和时间，岗位画像很快会失去解释力。")
p(doc, "现有招聘检索常把岗位文本和简历文本压缩成一个相似度分数。该做法适合快速排序，却无法回答三个实际问题：候选人的哪些经历支持这个分数，哪些必备能力尚未出现，岗位要求在近期是否发生变化。招聘决策需要的不只是一个排名，还需要可核对的证据和明确的适用边界。")
p(doc, "本文研究的具体问题是：在公开招聘数据规模有限、来源结构不均衡且标注资源不足的条件下，如何构建可持续更新的岗位能力表示，并据此生成可复现、可解释且保留人工复核入口的人岗匹配结果。")

heading(doc, "1.2 研究目标与技术挑战", 2)
p(doc, "第一个挑战是多源岗位数据的异构性。字段命名、城市写法、薪资单位和技能表达不一致，直接合并会造成重复记录和岗位族碎片。第二个挑战是岗位能力的时变性。静态岗位模板无法说明技能需求在不同月份的增减。第三个挑战是匹配解释的可信度。大模型可以组织语言，但如果没有岗位事实和简历证据约束，解释内容可能超出输入材料。")
p(doc, "针对这些问题，TalentMatch采用结构化治理、图谱表示和证据约束三层处理。系统先统一数据结构并记录来源，再将岗位、技能、能力维度及其时间信息写入图谱，最后根据岗位要求和候选人证据生成维度分数、缺口和可核对依据。外部模型不可用时，核心链路仍按规则运行。")

heading(doc, "1.3 本文贡献", 2)
add_table(doc, ["贡献", "方法内容", "现有证据"], [
    ("C1", "构建多源岗位治理流程，统一字段、岗位别名、质量门槛与来源口径。", "4个官方渠道，546条当前在招岗位"),
    ("C2", "用岗位、技能、能力维度和时间信息表示岗位能力结构，并提供版本与历史趋势查询。", "156个岗位族，1130条关系，历史月份聚合可查询"),
    ("C3", "将匹配分数与简历证据、岗位依据、能力缺口和人工复核状态一起输出。", "165条规则回归，24条诊断样本，8次演示评估"),
], [900, 4100, 2700])
p(doc, "本文不把尚未完成的生产级RAG、正式双人标注、分数校准和预测回测写成既有成果。短期趋势预测仅按可运行基线陈述，不报告未经独立回测的预测准确率。")

heading(doc, "1.4 论文结构", 2)
p(doc, "第2章讨论技能抽取、知识图谱、人岗匹配和证据约束生成的相关工作。第3至第5章给出问题定义、图谱构建与匹配方法。第6章说明系统实现。第7章报告现有实验并列出补充实验方案。第8至第10章讨论竞赛成果、风险、局限和结论。")

heading(doc, "2 相关工作", 1)
heading(doc, "2.1 招聘文本中的技能抽取", 2)
p(doc, "招聘文本分析通常将技能识别建模为序列标注、短语抽取或多标签分类任务。Senger等系统梳理了深度学习驱动的岗位技能抽取方法、公开数据集和术语差异，指出技能定义与数据口径不一致仍是该方向的重要困难[1]。Gnehm等利用预训练语言模型和ESCO本体处理德语招聘广告中的细粒度技能要求，说明上下文和标准技能体系有助于减少表面词形差异[2]。TalentMatch目前采用规则与标准词表保证本地可运行，并为后续模型替换保留接口。")
heading(doc, "2.2 知识图谱与岗位标准化", 2)
p(doc, "知识图谱能够把岗位、技能和能力维度组织成可查询关系。Kavas等将招聘岗位和求职者技能映射到ESCO标准标签，并利用图谱关系支持多语言匹配[3]。HRGraph也尝试利用大模型构建人力资源知识图谱，用于员工检索与匹配[4]。这些工作说明，标准化技能标签和层级关系能够缓解关键词同义表达问题。TalentMatch的区别在于强调公开招聘来源、质量门槛和时间聚合，并将图谱与比赛现场可演示的检索、评估流程连接起来。")
heading(doc, "2.3 动态与时序知识图谱", 2)
p(doc, "静态图谱默认关系长期不变，但岗位技能需求具有明显时间属性。Cai等总结了时序知识图谱补全方法，说明时间戳可以用于学习关系变化[5]；Jiang等进一步区分静态、动态、时序和事件知识图谱[6]。TalentMatch实现了历史月份需求聚合、版本差异查询、未来3至6个月的线性趋势预测和基于Jensen–Shannon距离的技能分布漂移检测。预测同时输出区间，稀疏序列停止外推；由于历史窗口较短，本文将其定位为候选发现基线，而非已经验证准确率的市场预测模型。")
heading(doc, "2.4 人岗匹配与可信生成", 2)
p(doc, "人岗匹配可结合关键词检索、语义向量、知识图谱和多因素重排。近期系统工作表明，技能图谱与语义检索可以用于解释技能适配情况[7]。另一方面，检索增强生成并不能自动消除无依据内容。相关研究通常分别评价检索质量、事实正确性和对证据的忠实程度[8-10]。TalentMatch因此不让生成模块独立决定匹配结论，而是先由规则和检索产生结构化依据，再允许模型对已有依据进行表述增强。")

heading(doc, "3 问题定义与总体方法", 1)
heading(doc, "3.1 任务定义", 2)
p(doc, "设岗位集合为 J，候选人集合为 C，标准技能集合为 S，能力维度集合为 A，时间窗口集合为 T。系统接收来自不同招聘渠道的原始岗位文本，输出标准岗位族、技能集合、能力维度、来源和时间信息；接收候选人简历与目标岗位后，输出匹配分、分维度结果、支持证据、缺口以及复核状态。")
p(doc, "对岗位 j，能力图谱可写为 G_j=(V_j,E_j,T_j)，其中节点包含岗位、技能和能力维度，边表示岗位需要技能、技能属于能力维度以及能力层级关系，T_j记录关系的时间或版本。该表示不要求所有技能在每个时间窗口出现，而是保留可用数据下的观察结果。")
heading(doc, "3.2 总体流程", 2)
figure(doc, "image2.png", "图3-1 TalentMatch主数据流", 6.35)
p(doc, "系统首先采集公开招聘信息并保存来源，随后完成字段统一、去重、岗位归一和技能抽取。治理后的数据进入业务库、检索索引和能力图谱。在线阶段，用户检索目标岗位、上传简历并发起评估，系统返回匹配结果和证据。历史趋势由带时间信息的岗位样本按月聚合得到。")
heading(doc, "3.3 已实现边界", 2)
add_table(doc, ["能力", "状态", "论文中的表述"], [
    ("岗位检索、图谱浏览、文本简历解析、规则匹配", "已实现", "可运行、可演示"),
    ("历史月份趋势", "已实现", "按岗位族和技能聚合"),
    ("扫描件OCR与字段证据链", "已实现", "内置中英文模型；支持扫描/混合PDF、质量门禁和行号/字符偏移；正式人工准确率待测"),
    ("未来3至6个月预测", "已实现基线", "含预测区间、漂移检测和稀疏数据阻断；尚未独立回测"),
    ("生产级RAG与系统级分数校准", "待完善", "只报告已有确定性证据链与规则结果"),
], [1900, 1200, 4600])

heading(doc, "4 多源岗位数据治理与能力图谱构建", 1)
heading(doc, "4.1 数据来源与统一结构", 2)
p(doc, "当前网站展示的546条在招岗位来自4个官方招聘渠道，其中美团250条、腾讯250条、华为36条、百度10条。由于来源分布明显不均衡，本文只将这些数据用于系统能力验证和当前样本内统计，不将结果外推为整个就业市场的总体趋势。")
add_table(doc, ["来源", "岗位数", "占比", "说明"], [
    ("Meituan Careers", "250", "45.8%", "官方招聘渠道"),
    ("Tencent Careers", "250", "45.8%", "官方招聘渠道"),
    ("Huawei Careers", "36", "6.6%", "官方招聘渠道"),
    ("Baidu Careers", "10", "1.8%", "官方招聘渠道"),
], [2300, 1100, 1100, 3200])
p(doc, "统一结构至少保存来源、岗位标题、地点、职责、要求、技能、采集时间和质量状态。不同来源的字段先映射到统一Schema，再进入去重和岗位归一环节。")
heading(doc, "4.2 清洗、去重与质量门槛", 2)
p(doc, "清洗过程处理空值、时间格式、城市写法、薪资单位和技能分隔符。去重同时使用来源标识与内容特征，避免同一岗位重复进入统计。网站显示的“高质量数据占比100%”是指进入当前展示库的546条数据全部通过系统设置的质量门槛，并不表示原始采集数据没有缺失或噪声。正式提交时还应补充过滤前样本量、淘汰数量和质量评分公式。")
heading(doc, "4.3 岗位归一与技能抽取", 2)
p(doc, "岗位归一以标准岗位族和别名表为基础。系统先规范岗位名称，再结合职责与技能信息处理名称相同但技术方向不同的情况。技能抽取目前以规则、词表和文本模式为主，以保证无外部模型时仍能复现。该方法的优点是结果可检查，局限是对新术语、隐式技能和上下文否定处理不足。")
heading(doc, "4.4 图谱模型与历史演化", 2)
figure(doc, "image3.png", "图4-1 岗位能力图谱关系模型", 5.8)
p(doc, "图谱以Role、Skill和Capability为主要节点，REQUIRES、BELONGS_TO和PART_OF表示岗位要求、技能归属和能力层级。来源、版本与时间信息作为关系或快照属性保存。对技能s和月份t，可用当月包含该技能的岗位数量d(s,t)描述需求强度，并用相邻窗口差值Δd(s,t)=d(s,t)-d(s,t-1)表示样本内变化。该量只反映当前数据源结构下的历史变化。")

heading(doc, "5 证据约束的人岗匹配方法", 1)
heading(doc, "5.1 候选人证据表示", 2)
p(doc, "系统从文本型PDF、DOCX、录入文本、图片及扫描PDF中解析候选人的技能、项目、经历和教育信息。扫描件由内置中英文Tesseract模型识别，混合PDF按页选择文本层或OCR结果；每个页面记录解析来源、质量分、版式和告警。结构化字段同时保留原始片段、行号和字符偏移，无法定位的模型字段会被过滤或标记为待复核，而不会被当作候选人事实。")
heading(doc, "5.2 可复现评分框架", 2)
p(doc, "设岗位j在能力维度a上的要求集合为R(j,a)，候选人c的证据集合为E(c,a)。维度匹配分可抽象表示为 m_a(c,j)=Match(E(c,a),R(j,a))。综合分为各维度得分的加权组合，并对缺失的必备技能施加惩罚：M(c,j)=Σ_a w_a m_a(c,j)-λP_miss。权重w_a、惩罚系数λ和阈值由系统配置控制。本文不给出未经代码与校准报告确认的具体数值。")
p(doc, "规则评分的作用是保证相同输入得到相同结果，并使每个分项可以回到岗位要求或简历证据。若后续接入语义模型，模型分数应作为一个可替换分量，而不是绕过必备技能和人工复核逻辑。")
heading(doc, "5.3 证据约束与复核状态", 2)
figure(doc, "image4.png", "图5-1 人岗匹配与证据约束流程", 5.7)
p(doc, "匹配结果包括总分、能力维度、命中依据、能力缺口和建议状态。系统只允许解释模块使用结构化匹配结果与已绑定证据。证据不足、解析失败或分数接近决策阈值时，结果进入待复核状态。最终录用决定仍由招聘人员作出。")
heading(doc, "5.4 方法特点与限制", 2)
p(doc, "该方法的主要特点是可复现和可追溯，适合比赛现场的离线演示，也便于发现规则回退。它并不等同于已经训练完成的高精度推荐模型。词表覆盖、岗位权重和分数校准仍会影响结果，需要通过更大的独立标注集、强基线对比和消融实验验证。")

heading(doc, "6 系统设计与实现", 1)
heading(doc, "6.1 系统架构", 2)
figure(doc, "image1.png", "图6-1 TalentMatch总体架构", 6.1)
p(doc, "浏览器端使用React 19、TypeScript和Vite；Express网关负责接口转发与文件解析；FastAPI负责认证、检索、业务存储和竞赛核心接口；JDK 21 Java服务承担规则匹配与演化分析。MySQL、Elasticsearch、Neo4j和Milvus分别保存业务数据、检索索引、图谱关系和人才向量。")
heading(doc, "6.2 数据流与一致性", 2)
p(doc, "MySQL与Elasticsearch之间采用增量同步与哈希对账。图谱输入变化时允许全量重建，避免把仅追加写入误认为已经具备一致性保证。候选人和部分评估状态仍存在轻量状态文件中，服务重启可能影响演示记录，比赛现场需要预先固化演示数据和恢复脚本。")
heading(doc, "6.3 主要功能", 2)
figure(doc, "image6.png", "图6-2 岗位管理与当前数据口径", 6.25)
figure(doc, "image9.png", "图6-3 岗位能力图谱可视化", 6.25)
figure(doc, "image8.png", "图6-4 候选人评估结果与能力缺口", 6.25)
figure(doc, "image10.png", "图6-5 历史招聘趋势页面", 6.25)
p(doc, "系统已形成登录、岗位检索、图谱浏览、简历上传、规则评估、结果解释、面试与关注、历史趋势和人才培养入口等主流程。页面中的统计数字必须与当前数据库和评估记录保持一致，不能使用写死的展示常数替代真实聚合结果。")
heading(doc, "6.4 异常处理与降级", 2)
p(doc, "数据库或索引不可用时，接口返回明确错误；模型密钥缺失时，匹配退回规则路径；趋势样本不足时，页面提示不可外推；文件解析失败时，页面说明文件类型或文本层问题。降级路径使系统在无网络和无外部模型条件下仍能完成核心演示。")

heading(doc, "7 实验设计与结果分析", 1)
heading(doc, "7.1 研究问题", 2)
add_table(doc, ["研究问题", "需要验证的主张", "对应实验"], [
    ("RQ1", "岗位与简历中的技能能否被稳定抽取和归一？", "技能抽取与岗位分类标注集"),
    ("RQ2", "图谱与能力权重是否改善人岗排序和解释？", "关键词、BM25、向量、完整方法对比"),
    ("RQ3", "各模块对最终结果有什么贡献？", "岗位归一、图谱、权重、证据约束消融"),
    ("RQ4", "系统在异常输入和缺失依赖下是否可靠？", "空输入、扫描件、断库、无密钥压力测试"),
], [1000, 3600, 3100])
heading(doc, "7.2 现有评测设置", 2)
p(doc, "现有评测分为工程可运行性、确定性规则回归和小样本holdout诊断。165条固定案例用于检查规则修改后是否发生回退。24条holdout由单名标注者完成，用于观察技能抽取和岗位分类的初步表现。两类测试目的不同，不能合并为一个准确率结论。")
heading(doc, "7.3 现有结果", 2)
add_table(doc, ["测试", "样本", "指标", "结果", "可支持的结论"], [
    ("确定性回归", "165", "规则通过率", "1.0000", "当前固定规则未发生回退"),
    ("岗位文本技能抽取holdout", "24", "F1", "0.8125", "小样本下具备初步识别能力；非简历评测"),
    ("岗位分类holdout", "24", "Accuracy", "0.6667", "分类仍需扩样本和方法改进"),
], [1800, 900, 1300, 1100, 2600])
p(doc, "岗位文本技能抽取F1为0.8125，说明规则与词表已经覆盖一部分常见技能，但还不能证明对新岗位、隐式技能和跨行业文本有效，也不能作为简历抽取指标。岗位分类准确率0.6667表明岗位归一仍是当前薄弱环节。由于holdout只有24条且缺少第二名标注者，这些数字不支持生产准确率或显著优于基线的结论。")
heading(doc, "7.4 提交前必须补充的对比实验", 2)
add_table(doc, ["方法", "技能信息", "图谱", "证据输出", "建议指标"], [
    ("关键词/Jaccard", "精确词命中", "否", "命中词", "F1、MRR、NDCG@10"),
    ("TF-IDF或BM25", "词项权重", "否", "高权重词项", "MRR、NDCG@10"),
    ("语义向量", "句向量", "否", "相似片段", "Recall@K、NDCG@10"),
    ("TalentMatch完整方法", "归一技能与维度", "是", "证据与缺口", "以上指标+解释正确率"),
], [1800, 1700, 900, 1600, 1700])
p(doc, "所有基线必须使用相同训练/测试划分、相同岗位集合和相同候选人集合。建议至少准备200条岗位文本、100份脱敏简历和100至300组岗位与简历相关性标注。两名标注者独立标注，发生分歧时由第三人或共同讨论仲裁，并报告Cohen's kappa或Krippendorff's alpha。")
heading(doc, "7.5 消融与误差分析方案", 2)
add_table(doc, ["消融版本", "移除内容", "预期观察"], [
    ("w/o Normalization", "岗位别名与技能归一", "同义表达和岗位族碎片对结果的影响"),
    ("w/o Graph", "图谱层级与跨节点关系", "能力维度聚合是否真正贡献"),
    ("w/o Required-skill Penalty", "必备技能缺失惩罚", "高总分掩盖关键缺口的程度"),
    ("w/o Evidence Gate", "证据不足拦截", "无依据解释和错误建议的变化"),
], [2200, 2600, 2900])
p(doc, "误差分析至少按技能漏检、技能误检、岗位族混淆、否定表达、扫描件解析失败、分数偏高和证据不一致分类。每一类选择代表案例，说明输入、系统输出、人工标签和可能原因。只有在这些实验完成后，摘要和创新点中才能加入“优于基线”或“显著提升”等结论。")
heading(doc, "7.6 工程与部署验证", 2)
p(doc, "现有材料表明登录、主页聚合、岗位列表、图谱、匹配、评估结果和历史趋势等页面能够返回数据；四类存储可由Docker Compose拉起；外部模型不可用时核心链路仍可按规则运行。正式提交还应附上测试日期、环境配置、接口成功率、响应时间分位数和连续运行时长。")

heading(doc, "8 竞赛成果、应用价值与风险控制", 1)
heading(doc, "8.1 赛题要求与成果对应", 2)
add_table(doc, ["赛题关注点", "当前成果", "演示证据", "边界"], [
    ("多源异构数据", "4个官方渠道，统一Schema与质量门槛", "岗位管理与来源统计", "来源分布不均衡"),
    ("岗位能力图谱", "156个岗位族，1130条关系", "图谱筛选与关系浏览", "规模仍有限"),
    ("动态演化", "历史月份技能需求聚合", "招聘趋势页面", "不是未来预测"),
    ("人岗匹配", "规则评分、证据与缺口", "简历上传和评估结果", "尚未系统校准"),
    ("可信生成", "多阶段检索、证据绑定、阻断与审计闭环", "结果依据与待复核状态", "正式双人标注指标待完成"),
], [1700, 2600, 2100, 1300])
heading(doc, "8.2 应用价值", 2)
p(doc, "企业招聘人员可以使用岗位归一结果讨论岗位标准，并利用能力缺口准备面试问题。高校就业指导人员可以用岗位与技能关系解释课程能力和市场要求的差距。求职者可以查看目标岗位要求及个人证据缺口。系统提供辅助信息，不替代背景调查、业务面试和正式录用决策。")
heading(doc, "8.3 风险与治理", 2)
p(doc, "数据风险主要来自来源偏差、岗位过期和字段缺失；算法风险包括分数误读、技能词表偏差和缺少校准；生成风险是解释超出证据；隐私风险来自简历保存和展示。对应控制包括注明统计口径、保留来源与时间、人工终审、低置信度拦截、本地解析优先以及最小化保存候选人敏感信息。公平性方面，当前材料只能说明未主动把敏感属性纳入排序，不能据此宣称系统已经通过公平性评测。")
heading(doc, "8.4 答辩演示主线", 2)
p(doc, "建议按五步完成现场演示：先展示数据来源和当前口径，再检索一个目标岗位；随后打开岗位能力图谱，上传一份脱敏简历并发起评估；最后展示匹配依据、能力缺口和历史趋势，同时主动说明样本限制与待完成实验。该顺序能让评委看到数据、方法、结果和边界之间的对应关系。")

heading(doc, "9 局限与后续工作", 1)
heading(doc, "9.1 数据与标注局限", 2)
p(doc, "当前数据主要来自美团和腾讯，行业与地域覆盖不足。24条holdout样本规模过小且只有一名标注者，无法估计标注一致性。下一步应扩大分层样本，加入不同岗位族、不同文本长度和困难样本，并建立双人标注和仲裁流程。")
heading(doc, "9.2 方法局限", 2)
p(doc, "规则和词表已对中英文否定表达、学习意向、求职意向及英文子串误命中增加阻断，但对新技能和复杂隐式表达的适应能力仍有限。匹配模块已完成必备技能与加分技能分离、规则分锁定、12类困难样本回归以及招聘结果校准工具；由于尚无真实招聘结果样本，覆盖分仍不能解释为录用概率。趋势预测虽已提供线性基线、预测区间和漂移检测，但历史趋势只有少量有效月份，尚不足以评价未来预测准确率；当前结果只用于候选发现。")
heading(doc, "9.3 工程局限", 2)
p(doc, "扫描件OCR工程链已实现，但真实脱敏扫描简历的双人标注正式评测仍待扩充；生产级RAG、企业级细粒度权限和审计也有待完善。部分候选人和评估状态依赖轻量状态文件，服务重启可能改变演示记录。后续工作应优先完成状态持久化、监控告警、无网络恢复和隐私清理，再扩展模型能力。")
heading(doc, "9.4 工作优先级", 2)
add_table(doc, ["优先级", "任务", "完成标准"], [
    ("P0", "修复统计口径、状态持久化和演示恢复", "现场重启后数据与页面一致"),
    ("P0", "双人标注、基线对比与消融实验", "结果可复现，摘要主张有证据"),
    ("P1", "积累真实招聘结果并扩展困难样本", "在冻结评分版本上报告Brier/ECE/AUC并分析失败模式"),
    ("P1", "OCR正式评测与隐私处理", "真实脱敏扫描件完成双人标注并报告分层指标"),
    ("P2", "生产级RAG与趋势预测回测", "扩充历史窗口并通过滚动回测后再报告预测准确率"),
], [1000, 3300, 3400])

heading(doc, "10 结论", 1)
p(doc, "本文围绕多源招聘数据难以统一、岗位技能需求随时间变化以及人岗匹配缺少证据三个问题，设计并实现TalentMatch平台。系统将数据治理、岗位能力图谱、文本与扫描简历解析、规则匹配和证据约束解释连接为可运行流程。当前演示数据包含546条岗位、156个岗位族和1130条图谱关系。165条确定性回归验证了固定规则链路的稳定性；24条岗位文本单标注者holdout上的技能抽取F1为0.8125，岗位分类准确率为0.6667，该指标不属于简历抽取评测。")
p(doc, "现有结果足以说明系统具备比赛演示和进一步实验的工程基础，但不足以支持生产准确率或优于强基线的结论。学习路径已实现前置依赖排序、基础—实践—复评三阶段、资源检索、进度持久化和个体基线—复评记录，但仍需长期真实培养样本验证效果。后续工作应先完成双人标注、基线对比、消融实验和真实结果校准，再扩展OCR正式评测与生产级RAG，并通过更长历史窗口对趋势预测进行滚动回测和模型选择。该顺序能够使论文中的每项主张都对应可检查的实验或系统证据。")

heading(doc, "参考文献", 1)
refs = [
    "[1] Senger E, Zhang M, van der Goot R, et al. Deep Learning-based Computational Job Market Analysis: A Survey on Skill Extraction and Classification from Job Postings. NLP4HR, 2024: 1-15. DOI: 10.18653/v1/2024.nlp4hr-1.1.",
    "[2] Gnehm A, Bühlmann E, Buchs H, et al. Fine-Grained Extraction and Classification of Skill Requirements in German-Speaking Job Ads. NLP+CSS, 2022.",
    "[3] Kavas H, Serra-Vidal M, Wanner L. Multilingual Skill Extraction for Job Vacancy-Job Seeker Matching in Knowledge Graphs. GenAIK, 2025: 146-155.",
    "[4] Wasi A T. HRGraph: Leveraging LLMs for HR Data Knowledge Graphs with Information Propagation-based Job Recommendation. KaLLM Workshop, 2024: 56-62.",
    "[5] Cai B, Xiang Y, Gao L, et al. Temporal Knowledge Graph Completion: A Survey. arXiv:2201.08236, 2022.",
    "[6] Jiang X, Xu C, Shen Y, et al. On the Evolution of Knowledge Graphs: A Survey and Perspective. arXiv:2310.04835, 2023.",
    "[7] Vyas M, Chakraborty A, Gupta V. JobMatchAI: An Intelligent Job Matching Platform Using Knowledge Graphs, Semantic Search and Explainable AI. ACL System Demonstrations, 2026: 526-535. DOI: 10.18653/v1/2026.acl-demo.52.",
    "[8] Lewis P, Perez E, Piktus A, et al. Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks. NeurIPS, 2020.",
    "[9] Krishna S, Krishna K, Mohananey A, et al. Fact, Fetch, and Reason: A Unified Evaluation of Retrieval-Augmented Generation. NAACL, 2025.",
    "[10] Li C, Flanigan J. RAC: Efficient LLM Factuality Correction with Retrieval Augmentation. Findings of EMNLP, 2025.",
    "[11] FastAPI Documentation. https://fastapi.tiangolo.com/.",
    "[12] Neo4j Documentation. https://neo4j.com/docs/.",
    "[13] Elasticsearch Reference. https://www.elastic.co/guide/en/elasticsearch/reference/.",
    "[14] Milvus Documentation. https://milvus.io/docs/.",
    "[15] Docker Compose Documentation. https://docs.docker.com/compose/.",
]
for r in refs:
    para = doc.add_paragraph()
    para.paragraph_format.left_indent = Pt(18)
    para.paragraph_format.first_line_indent = Pt(-18)
    para.paragraph_format.space_after = Pt(4)
    font(para.add_run(r), "宋体", 9)

heading(doc, "附录A 竞赛提交前证据清单", 1)
add_table(doc, ["证据项", "当前状态", "提交前动作"], [
    ("网站统计口径", "已有", "记录统计时间并核对546、156、1130等数字"),
    ("回归测试报告", "已有165条", "保存运行命令、环境与完整输出"),
    ("双人标注集", "未完成", "补标注协议、一致性和仲裁记录"),
    ("基线与消融", "未完成", "按第7章统一划分完成实验"),
    ("性能与稳定性", "部分完成", "补响应时间、错误率和连续运行时长"),
    ("隐私与授权", "需确认", "使用脱敏简历并保存数据来源说明"),
], [2500, 1700, 3500])

heading(doc, "附录B 主张与证据对照", 1)
add_table(doc, ["论文主张", "证据", "状态"], [
    ("系统形成多源数据到匹配解释的可运行链路", "架构、页面截图、健康检查与主路径演示", "已支持"),
    ("当前展示库包含546条在招岗位", "岗位管理聚合页面", "已支持，需注明时间"),
    ("岗位文本技能抽取具备初步有效性", "24条holdout，F1=0.8125；非简历评测", "有限支持"),
    ("岗位分类达到生产水平", "当前Accuracy=0.6667且样本过小", "不支持，已删除该表述"),
    ("方法优于关键词和向量基线", "尚无公平对比", "需要新实验"),
    ("历史趋势可以预测未来", "当前只有历史聚合", "不支持，已删除该表述"),
], [3900, 2800, 1000])

heading(doc, "附录C 五维自审记录", 1)
add_table(doc, ["审查维度", "审查问题与判断", "状态"], [
    ("贡献", "是否给出可核对的新内容？已形成数据治理、时序图谱与证据约束匹配的完整工程链路，但算法新颖性仍需对比实验支持。", "部分通过"),
    ("写作清晰度", "研究问题、术语、方法流程和边界是否一致？重构后已统一，并删除机械重复和无证据宣传。", "通过"),
    ("实验强度", "现有结果能否支持较强准确率结论？24条单标注样本不能支持，论文已主动弱化相关主张。", "需要新实验"),
    ("评测完整性", "是否包含强基线、消融、双人标注和困难样本？已补12类困难样本回归，但独立标注、强基线与真实结果样本仍缺失。", "需要新实验"),
    ("方法合理性", "规则评分、证据绑定和人工复核是否符合辅助招聘场景？工程计分已阻断无证据高分，但权重与阈值仍需真实招聘结果校准。", "部分通过"),
], [1500, 5100, 1100])

# document properties
doc.core_properties.title = "多源异构数据驱动的岗位能力图谱与证据约束人岗匹配平台"
doc.core_properties.subject = "TalentMatch 竞赛参赛论文重构版"
doc.core_properties.author = "参赛团队"
doc.core_properties.keywords = "岗位能力图谱, 人岗匹配, 技能抽取, 证据约束"
doc.save(OUT)
print(OUT)
