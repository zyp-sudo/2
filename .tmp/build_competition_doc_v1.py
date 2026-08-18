# -*- coding: utf-8 -*-
"""Build TalentMatch competition document (first draft) as DOCX."""
from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

OUT = Path(r"D:\2\TalentMatch_项目说明书_第四章起重写版.docx")
FUNCTION_FIGURE = Path(r"D:\2\.tmp\TalentMatch_项目功能全景图_黑白_预览.png")
RED = RGBColor(0xC0, 0x00, 0x00)
BLACK = RGBColor(0x00, 0x00, 0x00)


def set_run_font(run, size=12, bold=False, color=BLACK, name="宋体"):
    run.bold = bold
    run.font.size = Pt(size)
    run.font.color.rgb = color
    run.font.name = name
    r = run._element
    rPr = r.get_or_add_rPr()
    rFonts = rPr.get_or_add_rFonts()
    rFonts.set(qn("w:eastAsia"), name)
    rFonts.set(qn("w:ascii"), "Times New Roman")
    rFonts.set(qn("w:hAnsi"), "Times New Roman")


def add_para(doc, text="", *, size=12, bold=False, first_line=True, space_after=6, align="left"):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.space_before = Pt(0)
    pf.space_after = Pt(space_after)
    pf.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE
    if first_line and text and not text.startswith("【"):
        pf.first_line_indent = Cm(0.74)
    if align == "center":
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    elif align == "right":
        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    else:
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    if text:
        # Support inline 【未完成】 in red
        parts = text.split("【未完成】")
        for i, part in enumerate(parts):
            if part:
                run = p.add_run(part)
                set_run_font(run, size=size, bold=bold, color=BLACK)
            if i < len(parts) - 1:
                run = p.add_run("【未完成】")
                set_run_font(run, size=size, bold=True, color=RED)
    return p


def add_incomplete(doc, note: str):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.space_after = Pt(6)
    pf.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE
    pf.first_line_indent = Cm(0.74)
    run = p.add_run("【未完成】")
    set_run_font(run, size=12, bold=True, color=RED)
    run2 = p.add_run(note)
    set_run_font(run2, size=12, bold=False, color=RED)
    return p


def add_heading_cn(doc, text, level):
    # Custom headings for Chinese academic look
    sizes = {0: 22, 1: 16, 2: 14, 3: 12}
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.space_before = Pt(12 if level <= 1 else 8)
    pf.space_after = Pt(8)
    pf.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE
    if level == 0:
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run(text)
    set_run_font(run, size=sizes.get(level, 12), bold=True, color=BLACK, name="黑体")
    return p


def add_bullets(doc, items):
    for it in items:
        p = doc.add_paragraph(style=None)
        pf = p.paragraph_format
        pf.left_indent = Cm(0.74)
        pf.space_after = Pt(3)
        pf.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE
        run = p.add_run("• " + it)
        set_run_font(run, size=12)


def add_table(doc, headers, rows):
    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    table.style = "Table Grid"
    for i, h in enumerate(headers):
        cell = table.rows[0].cells[i]
        cell.text = ""
        p = cell.paragraphs[0]
        run = p.add_run(h)
        set_run_font(run, size=10.5, bold=True)
    for r_i, row in enumerate(rows):
        for c_i, val in enumerate(row):
            cell = table.rows[r_i + 1].cells[c_i]
            cell.text = ""
            p = cell.paragraphs[0]
            # keep red marker if present
            if "【未完成】" in str(val):
                parts = str(val).split("【未完成】")
                for j, part in enumerate(parts):
                    if part:
                        run = p.add_run(part)
                        set_run_font(run, size=10.5)
                    if j < len(parts) - 1:
                        run = p.add_run("【未完成】")
                        set_run_font(run, size=10.5, bold=True, color=RED)
            else:
                run = p.add_run(str(val))
                set_run_font(run, size=10.5)
    doc.add_paragraph()


def add_figure(doc, image_path: Path, caption: str, width_cm: float = 16.0):
    if not image_path.exists():
        raise FileNotFoundError(f"Figure not found: {image_path}")
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.space_after = Pt(3)
    run = p.add_run()
    run.add_picture(str(image_path), width=Cm(width_cm))
    cap = doc.add_paragraph()
    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cap.paragraph_format.space_after = Pt(8)
    cap.paragraph_format.keep_with_next = True
    cap_run = cap.add_run(caption)
    set_run_font(cap_run, size=10.5)
    return p


def build():
    doc = Document()
    for section in doc.sections:
        section.top_margin = Cm(2.54)
        section.bottom_margin = Cm(2.54)
        section.left_margin = Cm(2.8)
        section.right_margin = Cm(2.6)

    # Cover
    add_heading_cn(doc, "TalentMatch", 0)
    add_heading_cn(doc, "岗位能力图谱与人才智能匹配平台", 0)
    add_para(doc, "项目说明书（第四章起重写版）", size=16, bold=True, first_line=False, align="center")
    add_para(doc, "赛题方向：多源异构数据驱动岗位和能力图谱构建与动态演化分析研究", first_line=False, align="center")
    add_para(doc, "文档版本：V0.2（第四章起按当前项目功能重新编写）", first_line=False, align="center")
    add_para(doc, "编写说明：正文只写仓库与运行证据可核对的事实；比赛目标值、未实测指标与规划能力不写成已完成成果。", first_line=False, align="center")
    doc.add_page_break()

    # TOC page (plain text outline)
    add_heading_cn(doc, "目录", 0)
    toc_lines = [
        "1 项目背景",
        "　1.1 国内外研究现状",
        "　　1.1.1 国内研究现状",
        "　　1.1.2 国外研究现状",
        "　　1.1.3 现有方案不足与本文切入点",
        "　1.2 痛点分析",
        "　　1.2.1 新兴岗位识别滞后",
        "　　1.2.2 既有岗位能力漂移",
        "　　1.2.3 人岗匹配缺少可解释证据",
        "　1.3 项目定位",
        "　　1.3.1 建设目标与服务对象",
        "　　1.3.2 总体技术路线",
        "　　1.3.3 文档组织说明",
        "2 核心技术",
        "　2.1—2.5 （数据采集、图谱、演化、匹配、RAG）",
        "3 架构设计",
        "　3.1—3.5 （整体架构、前端、后端、智能服务、技术栈）",
        "4 功能介绍",
        "　4.1—4.7",
        "5 项目创新点",
        "　5.1—5.5",
        "6 项目测试",
        "　6.1—6.5",
        "7 总结展望",
        "参考文献",
        "附录A 主张与证据对照",
        "附录B 核心指标定义",
        "附录C 技术组件审查与成熟度",
    ]
    for line in toc_lines:
        add_para(doc, line, first_line=False, space_after=2)
    doc.add_page_break()

    # ========== Chapter 1 ==========
    add_heading_cn(doc, "1 项目背景", 1)

    add_para(
        doc,
        "数字经济与就业结构正在同步变化。人工智能、大数据、云计算等技术进入业务后，岗位名称、职责边界和技能组合更新更快，企业招聘、高校培养和求职者学习都面临“岗位定义跟不上、能力要求说不清、匹配结果难核对”的压力。国务院印发的《“十四五”数字经济发展规划》（国发〔2021〕29号）指出，数字经济正推动生产方式、生活方式和治理方式深刻变革，并明确“十四五”时期数字经济转向深化应用、规范发展、普惠共享的新阶段。规划原文见中国政府网：https://www.gov.cn/zhengce/zhengceku/2022-01/12/content_5667817.htm。",
    )
    add_para(
        doc,
        "在人才供给侧，人力资源社会保障部等九部门印发《加快数字人才培育支撑数字经济发展行动方案（2024—2026年）》（人社部发〔2024〕37号），提出用三年左右时间开展数字人才育、引、留、用专项行动，并推进数字技能提升、数字职业标准开发、产教融合和数字职业技能等级认定等任务。通知与行动方案原文见：https://www.gov.cn/zhengce/zhengceku/202404/content_6945920.htm。该文件强调紧贴数字产业化和产业数字化需要增加数字人才有效供给，这与本项目关注的岗位能力结构化、技能差距诊断和学习路径建议直接相关。",
    )
    add_para(
        doc,
        "在技能培训侧，人力资源社会保障部、教育部、发展改革委、财政部印发的《“十四五”职业技能培训规划》（人社部发〔2021〕102号）把大规模职业技能培训作为缓解结构性就业矛盾的重要举措，并明确要适应数字经济发展、加快培养全民数字技能，加大人工智能、云计算、大数据等新技术培训力度。原文见：https://www.gov.cn/zhengce/zhengceku/2021-12/17/content_5661662.htm。更早的《关于发展数字经济稳定并扩大就业的指导意见》也提出加强数字技能培训、完善适应新就业形态的就业服务等问题，原文见：https://www.gov.cn/zhengce/zhengceku/2018-12/31/content_5435095.htm。",
    )
    add_para(
        doc,
        "上述政策共同指向一个工程问题：如何把分散、异构、持续变化的招聘事实组织成可查询、可解释、可更新的岗位能力知识，并在人岗匹配中给出可回查证据。TalentMatch 据此建设“多源招聘数据治理—岗位能力图谱—历史演化—可解释匹配—证据约束解释”的闭环系统，服务企业岗位定义更新、求职者能力诊断和高校/培训机构观察技能需求变化。当前竞赛演示快照为 4 个官方渠道、546 条在招岗位、156 个标准岗位族、1130 条图谱关系；该规模用于证明主流程可运行，不代表全国全行业总体样本。",
    )

    add_heading_cn(doc, "1.1 国内外研究现状", 2)
    add_heading_cn(doc, "1.1.1 国内研究现状", 3)
    add_para(
        doc,
        "国内面向招聘文本分析与人才智能匹配的研究和工程实践，已从岗位关键词检索、简历筛选和规则推荐，转向“自然语言处理＋知识组织＋语义匹配”的综合路线。常见流程是从职位描述和简历中抽取岗位名称、技能、学历、工作年限等要素，再通过标准词表、表示学习或知识图谱缓解同义表达带来的匹配偏差。产业侧更重视大规模检索、排序效率和业务转化，技术上常见倒排检索、语义向量、学习排序、标签体系与推荐系统。大模型普及后，岗位定义生成、简历摘要、面试问题生成和职业建议等功能开始出现，但公开材料通常难以完整披露训练数据、标注协议、权重口径和错误边界。",
    )
    add_para(
        doc,
        "政策与标准层面，国家持续发布数字职业相关导向，并推动职业标准、培训包和技能等级认定建设。对企业和高校而言，难点往往不在“有没有智能推荐”，而在岗位口径是否统一、能力项是否可追溯、历史要求是否可更新。竞赛型与教学型项目更现实的路径，是先建立统一 Schema、岗位族和技能别名体系，把每次抽取和匹配的依据保留下来，再逐步引入语义模型。本文据此把可复核数据治理和证据链作为系统底座，而不是把大模型生成结果直接视为事实。",
    )
    add_incomplete(
        doc,
        "国内中文核心论文、国家职业分类/职业标准条目与权威行业报告清单仍需赛前逐条核对后补入参考文献，本节暂不虚构国内作者、题名或平台指标。",
    )

    add_heading_cn(doc, "1.1.2 国外研究现状", 3)
    add_para(
        doc,
        "国外在人岗匹配方面已形成从信息检索到深度表示学习、再到知识增强匹配的发展路径。招聘文本技能抽取综述把技能抽取与分类视为计算就业市场分析的核心任务，并指出数据集、术语与技能定义缺乏统一仍是重要困难[1]；细粒度抽取研究表明，上下文表示与职业技能本体有助于降低词形差异带来的偏差[2]。多语言技能图谱和可解释混合检索系统进一步利用技能关系、语义信号与结构化重排缩小简历和职位描述之间的语义差距[3][7]。",
    )
    add_para(
        doc,
        "在职业知识组织方面，ESCO 等体系将职业、技能与能力分层描述，为跨岗位比较和技能标准化提供了可复用框架。相关研究把招聘岗位和求职者技能映射到标准标签或知识图谱，并用于技能型匹配、员工推荐和能力差距分析[3][4]。动态图表示和时序知识图谱研究则提出用时间戳、事件序列或关系版本刻画图结构变化，为岗位能力的历史演化表达提供了方法基础[5][6]。",
    )
    add_para(
        doc,
        "在可信生成方面，RAG 通过先检索外部材料、再基于检索结果生成答案，为知识密集型任务提供了事实约束路径[8]。RAG 评测研究进一步把检索相关性、答案忠实度、事实正确性与推理能力拆开评价，说明“检索到材料”并不自动等于“生成结论可靠”[9][10]；检索增强纠错研究也强调应把生成主张拆成可核查事实后再校验[11]。这为本文采用“结构化事实先行、生成表达后置”的设计提供了依据。",
    )

    add_heading_cn(doc, "1.1.3 现有方案不足与本文切入点", 3)
    add_para(
        doc,
        "现有方案的第一类不足是数据口径与结果口径脱节。多源招聘信息中的字段命名、岗位标题、城市写法、发布时间和技能表达均不一致，如果只把数据拼接后直接训练或统计，会把重复记录、来源偏差和标题碎片误当作真实规律。仅报告数据规模而不公开来源、门禁和过滤规则，也无法判断结论的适用范围。",
    )
    add_para(
        doc,
        "第二类不足是匹配结果可解释性有限。纯关键词方法忽略技能同义关系和重要性差异；纯向量方法虽能提供相似度排序，却通常不能说明哪些必备技能已命中、哪些仍是缺口；端到端模型若缺少标注集和校准，还容易让分数被误解为录用概率。",
    )
    add_para(
        doc,
        "第三类不足是动态性和可信生成容易被过度表述。历史月份的技能频次变化可以说明样本内演化，却不能直接等同于未来预测；RAG 的概念设计也不能替代已验证的生产链。本文的切入点不是提出新的深度图神经网络，而是把多源治理、岗位—技能—能力图谱、历史演化、权重匹配和证据审核组成可运行闭环，并明确区分当前实现、诊断结果与后续规划。",
    )

    add_heading_cn(doc, "1.2 痛点分析", 2)
    add_heading_cn(doc, "1.2.1 新兴岗位识别滞后", 3)
    add_para(
        doc,
        "新技术进入业务后，企业往往先在招聘描述中出现新的职责组合，随后才形成稳定岗位名称。相同职责可能被命名为“AI 应用工程师”“智能体平台研发”或“LLM 应用开发”，传统岗位目录依赖人工维护，更新周期长，容易把新职责拆散到既有岗位中，导致企业难以及时形成统一岗位定义，高校和求职者也难以及时调整培养目标。",
    )
    add_para(
        doc,
        "新岗位发现不能仅依赖单个新词。可靠候选至少应同时考察标题或职责组合的重复出现、跨来源证据、发布时间、与既有岗位族的差异以及样本规模。当前系统提供新岗位候选、岗位定义和人工审核入口，但持续自动聚类、在线监控与置信度校准尚未完整实现，因此正文只将该能力表述为“候选发现与辅助定义”。",
    )
    add_incomplete(doc, "大规模时序聚类自动发现、稳定性验证与专家一致性评测尚未完成。")

    add_heading_cn(doc, "1.2.2 既有岗位能力漂移", 3)
    add_para(
        doc,
        "即使岗位名称保持不变，其能力要求也会随技术架构、业务模式和工具生态变化。例如同为后端开发岗位，不同阶段对容器化、云原生、向量检索或大模型接口集成的要求可能发生增减。静态岗位模板只能说明某一时点的要求，无法回答技能何时出现、热度如何变化以及能力结构是否需要更新。",
    )
    add_para(
        doc,
        "岗位能力漂移还受到来源分布和时间字段质量的影响。若某个月只有少量岗位，或样本主要来自少数企业，频次上升可能只是采样变化而非行业趋势。因此本项目把发布时间、采集时间、来源数量和岗位族归一作为演化分析的前置条件，并将结果限定为历史样本内的需求变化观察；未来三至六个月预测不在当前已实现成果范围内。",
    )
    add_incomplete(doc, "趋势预测模型、时间回测与误差指标尚未完成，正文不报告预测准确率。")

    add_heading_cn(doc, "1.2.3 人岗匹配缺少可解释证据", 3)
    add_para(
        doc,
        "招聘方和求职者不仅关心“匹配多少分”，还关心分数由哪些事实构成。若系统只输出一个相似度，用户无法判断是核心技能命中、项目经历相关，还是文本中偶然出现了相同词语；若大模型直接生成优势与建议，还可能把岗位要求写成候选人已经具备的经历，形成能力幻觉。",
    )
    add_para(
        doc,
        "本项目把匹配结论拆为目标岗位要求、候选人证据、命中技能、缺失技能、维度覆盖与来源回查六类对象。规则分负责给出可复现的覆盖结果，检索和图谱负责提供事实依据，生成模块只对已有依据进行组织，不得改写业务分数。低置信或无来源的能力项进入待审核状态，使系统保留人工复核入口。",
    )

    add_heading_cn(doc, "1.3 项目定位", 2)
    add_heading_cn(doc, "1.3.1 建设目标与服务对象", 3)
    add_para(
        doc,
        "TalentMatch 定位为“多源异构数据驱动的岗位能力图谱与人才智能匹配平台”，不是单纯岗位列表，也不是仅用于展示的知识图谱。平台以公开招聘信息为数据入口，连接采集治理、岗位归一、能力图谱、历史演化、简历解析、人岗匹配和学习路径建议，形成从岗位事实到人才决策辅助的闭环。",
    )
    add_para(
        doc,
        "服务对象包括三类：企业招聘与人才发展人员可用于查看岗位能力结构、辅助更新岗位定义和复核候选人差距；求职者可用于理解目标岗位、核对自身技能证据并制定补齐顺序；高校、培训机构和研究人员可在明确样本边界的前提下观察技能需求变化。系统输出均为辅助决策信息，不替代企业录用决定或个人职业判断。",
    )
    add_para(
        doc,
        "当前网站展示口径为 546 条在招岗位、156 个标准岗位族、1130 条图谱关系，数据来自腾讯、美团、华为、百度 4 个官方招聘渠道。该规模用于证明主流程和交互可运行，不代表全国全行业总体样本，也不与历史仓库的其他快照混用。",
    )

    add_heading_cn(doc, "1.3.2 总体技术路线", 3)
    add_para(
        doc,
        "总体技术路线可概括为：多源官方招聘数据接入→统一 Schema 与字段规范化→去重和质量门禁→岗位族与技能别名归一→岗位、技能、能力维度关系构建→按历史时间窗口聚合演化→简历要素抽取→权重匹配与差距诊断→证据约束解释及人工审核。各环节共享来源标识、时间和标准技能词表，避免不同页面采用互不一致的事实口径。",
    )
    add_para(
        doc,
        "系统采用三层全栈架构。展示层由 React 19、TypeScript、Vite 与 Express 网关构成；服务层由 FastAPI 业务 API 和 JDK 21 Java 分析服务协同；数据层使用 MySQL、Elasticsearch、Neo4j 和 Milvus 分别承担结构化业务数据、全文检索与聚合、图关系、人才向量。复杂模型或外部大模型不可用时，核心流程可以退回确定性规则路径，以保证本地演示和结果复现。",
    )
    add_para(
        doc,
        "该路线遵循“先事实、后计算、再生成”的顺序：先治理岗位事实，再计算匹配和演化，最后生成解释文本。生产级 LangChain/完整向量 RAG 尚未作为既有成果；当前已落地的是确定性证据检索、图谱事实回查、来源引用、低置信拦截和审计入口。",
    )

    add_heading_cn(doc, "1.3.3 文档组织说明", 3)
    add_para(
        doc,
        "第1章说明研究现状、业务痛点与项目定位；第2章按五条核心能力链介绍数据治理、图谱、演化、匹配与证据约束技术；第3章给出系统总体架构、前端界面、后端集成、智能服务和技术栈；第4—6章分别说明功能、创新点与测试；第7章总结展望；附录维护主张—证据对照、指标定义和组件成熟度。",
    )
    add_para(
        doc,
        "全文采用统一事实分级：能够由当前网站、数据库、代码或测试记录核对的内容写为“已实现”；已有接口或基础链路但尚未形成完整生产能力的内容写为“部分实现”；尚需模型训练、扩样评测或外部配置的内容写为“规划中/待验证”，并在正文用红色【未完成】标出。比赛目标值不得写成当前实测成绩，历史演化不得写成未来预测。",
    )

    # ========== Chapter 2 ==========
    add_heading_cn(doc, "2 核心技术", 1)
    add_heading_cn(doc, "2.1 多源异构数据采集与质量门禁", 2)
    add_heading_cn(doc, "2.1.1 内容概述", 3)
    add_para(
        doc,
        "多源采集层负责把不同官方招聘渠道的岗位信息转换为可审计的原始记录。目前接入腾讯、美团、华为和百度 4 个官方招聘渠道，当前展示库共 546 条在招岗位。各适配器只处理其来源协议差异，并统一输出来源标识、原始岗位 ID、来源 URL、岗位名称、职责、要求、地点、发布时间和采集时间等字段。采集后的数据不直接进入图谱和匹配，而要经过统一 Schema、文本规范化、去重、质量评分和门禁。",
    )
    add_heading_cn(doc, "2.1.2 核心技术", 3)
    add_para(
        doc,
        "第一项技术是适配器与统一契约分离。不同来源负责请求、分页、限速、重试和字段映射，统一契约负责验证必填字段与来源类型。该设计将“网站协议变化”限制在单个适配器内部，减少采集修改对 ETL 和业务服务的影响。采集失败应记录运行清单和错误原因，不用演示数据静默补齐真实岗位数。",
    )
    add_para(
        doc,
        "第二项技术是双重去重与质量评分。标识去重以来源和岗位 ID 为主，内容去重可对规范化后的标题、公司、地点、职责和要求计算哈希。质量分从 100 分起，根据缺岗位名、缺来源 URL、缺时间字段、正文过短、未抽取技能、内容重复和未知来源等缺陷扣分，形成 quality_score、quality_level 与问题标志。A/B 级进入展示与分析，C/D 级进入问题池或人工复核。可形式化为 Q(x)=max(0,100-Σ_k p_k·I_k(x))，其中 I_k(x) 表示是否存在第 k 类缺陷，p_k 为对应扣分。",
    )
    add_heading_cn(doc, "2.1.3 创新点与优势", 3)
    add_para(
        doc,
        "本项目的优势不是采集数量最大，而是把来源真实性、字段完整性、去重和下游可用性放在同一门禁中。发布时间缺失会直接削弱历史演化，技能为空会导致匹配分母失效，来源 URL 缺失会破坏证据回查，因此质量规则围绕图谱、趋势和匹配任务设计。另一项优势是口径隔离：当前 546 条在招岗位与历史仓库快照用途不同，正文和展示统一采用当前数据库口径。",
    )

    add_heading_cn(doc, "2.2 岗位—技能—能力知识图谱构建", 2)
    add_heading_cn(doc, "2.2.1 内容概述", 3)
    add_para(
        doc,
        "知识图谱把分散在职位描述中的能力要求组织为可查询的关系结构。核心节点包括标准岗位、技能和能力维度；核心关系包括岗位 REQUIRES 技能、技能 BELONGS_TO 能力维度，以及必要的层级归属关系。当前网站展示 156 个标准岗位族和 1130 条图谱关系。图谱不是独立于业务的可视化数据，而是匹配、差距诊断和证据回查的共享事实层。",
    )
    add_heading_cn(doc, "2.2.2 核心技术", 3)
    add_para(
        doc,
        "岗位归一首先清除职级、业务线和括号修饰等噪声，再通过角色规则与别名表映射到标准岗位族；无法可靠归一的标题进入待审核类别。技能抽取采用标准词表、同义词归一和文本命中，例如将缩写和中英文变体映射到同一技能实体，再归并到工程研发、数据、基础设施、智能技术等能力维度。该方案优先保证结果可复现，并为后续替换为统计或预训练模型保留接口。",
    )
    add_para(
        doc,
        "图谱关系可表示为五元组 e=(role, relation, skill, attributes, provenance)，其中 attributes 可包含权重、是否必备、首次/末次出现时间和版本，provenance 保存来源岗位或来源集合。Neo4j 负责运行时图关系查询，图构建脚本负责将统一岗位与技能证据转换为节点、边及版本产物；写入前执行实体 ID 稳定化和关系去重。",
    )
    add_heading_cn(doc, "2.2.3 创新点与优势", 3)
    add_para(
        doc,
        "图谱设计把岗位定义、能力层级、历史时间和来源证据放在同一关系模型中，既支持按岗位查看技能全景，也能沿岗位—技能路径解释匹配结果，并可按版本或时间窗口比较能力结构。用户在图谱界面选择某一技能后，可以回到关联岗位和来源；匹配结果中的命中或缺失项也能对应到相同技能实体。",
    )

    add_heading_cn(doc, "2.3 岗位能力动态演化分析", 2)
    add_heading_cn(doc, "2.3.1 内容概述", 3)
    add_para(
        doc,
        "动态演化分析用于回答“某类岗位在不同历史时间段要求了哪些技能，以及这些要求如何变化”。系统按标准岗位族归并多源标题，以月度等时间窗口聚合技能需求次数、来源数和能力维度，再在界面中展示技能曲线、阶段对比和版本差异。本文所称“动态”是历史演化，不是未来预测。",
    )
    add_heading_cn(doc, "2.3.2 核心技术", 3)
    add_para(
        doc,
        "设岗位族 r、技能 s、时间窗口 t 内的有效岗位集合为 D(r,t)，技能需求频次可定义为 d(r,s,t)=Σ_{x∈D(r,t)} I(s∈skills(x))。为降低样本总量变化的影响，还可报告支持率 p(r,s,t)=d(r,s,t)/|D(r,t)|，并同步给出来源数和样本数。岗位能力版本通过稳定岗位族 ID 关联不同时间段的技能集合，比较新增、退出与共同技能的权重和支持率。",
    )
    add_heading_cn(doc, "2.3.3 创新点与优势", 3)
    add_para(
        doc,
        "本项目将“动态图谱”落到可执行的时间聚合、版本差异和证据回查，而不是仅在边上增加一个时间字段。演化结果可以反向触发岗位定义复核：当某技能在多个来源和连续时间窗口稳定出现时，可作为能力更新候选；证据不足时则保持观察状态。",
    )
    add_incomplete(doc, "未来 3—6 个月预测模型、置信区间与概念漂移检测尚未实现。")

    add_heading_cn(doc, "2.4 可解释人岗匹配与差距诊断", 2)
    add_heading_cn(doc, "2.4.1 内容概述", 3)
    add_para(
        doc,
        "人岗匹配模块以目标岗位的必备技能和候选人简历证据为输入，输出匹配分、命中技能、缺失技能、能力维度覆盖、相关经历摘要及改进建议。系统强调“总分＋明细＋证据”同时呈现。简历解析支持文本型 PDF、DOCX 和直接文本等主路径，并抽取姓名、联系方式、教育、经历、技能和项目线索。",
    )
    add_incomplete(doc, "扫描件 OCR 与复杂版式解析准确率尚需扩大评测，不得写成全格式无损解析。")
    add_heading_cn(doc, "2.4.2 核心技术", 3)
    add_para(
        doc,
        "设岗位 j 的必备技能集合为 R(j)，技能 s 的权重为 w_s；候选人 c 的简历经别名归一后若存在可定位证据，则 I_s(c)=1，否则为 0。规则覆盖分定义为 Score(c,j)=round(100×Σ_{s∈R(j)} w_s·I_s(c)/Σ_{s∈R(j)} w_s)。当必备集合为空时分数置 0 并标记配置异常。该分数表示当前词表和权重下的必备技能覆盖率，不是录用概率。",
    )
    add_para(
        doc,
        "差距诊断以 Gap(j,c)=R(j)-S(c) 得到缺失技能集合，再按能力维度、前置关系、重要权重和学习依赖排序。每个命中项应附简历片段或结构化字段位置，每个岗位要求应附图谱关系或来源岗位。模型可将这些结构化结果改写成自然语言，但不能新增候选人经历，也不能修改确定性分数。",
    )
    add_heading_cn(doc, "2.4.3 创新点与优势", 3)
    add_para(
        doc,
        "相较纯关键词，本方法增加技能别名、必备权重和能力维度；相较纯向量相似度，本方法强制公开命中与缺口；相较端到端生成，本方法把分数与事实计算置于模型表达之前。差距结果还能直接衔接学习路径：优先补齐高权重必备技能，再补齐其前置能力和实践证据。",
    )
    add_incomplete(doc, "匹配分数校准、与真实招聘结果关联及公平性评测尚未完成。")

    add_heading_cn(doc, "2.5 图谱增强检索与幻觉防控（RAG）", 2)
    add_heading_cn(doc, "2.5.1 内容概述", 3)
    add_para(
        doc,
        "本项目采用图谱增强的证据约束思路：用户提出岗位定义、匹配解释或学习建议请求后，系统先从结构化岗位、图谱关系和候选人材料中检索相关事实，再依据事实组织答案，并保存引用和审核状态。当前已实现 Neo4j 查询扩展、Elasticsearch BM25、独立 Milvus 证据向量召回、RRF 融合、来源引用、低置信拦截、审计记录和索引生命周期管理。",
    )
    add_para(doc, "现已实现多阶段证据 RAG 工程链路：Neo4j 查询扩展、Elasticsearch BM25、Milvus 证据向量召回、RRF 融合、结构化引用、无据阻断和审计记录；召回与忠实度评测脚本同步输出 Recall@K、MRR、nDCG、引用覆盖率和拒答指标。当前随库数据仍是合成回归，正式双人标注结论待真实 qrels 完成后报告。")
    add_heading_cn(doc, "2.5.2 核心技术", 3)
    add_para(
        doc,
        "证据链可分为五步：查询解析→结构化过滤/关键词或向量召回→图谱子图扩展→证据排序与阈值判断→受约束生成。生成前构造“允许事实集合” E，生成后的每个关键主张 c_i 均应能映射到一个或多个证据。若无法映射，则删除该主张、降低置信度或标记“待人工审核”。对于候选人技能，证据必须来自简历文本或结构化解析结果，岗位图谱只能证明岗位需要该技能，不能反向证明候选人具备该技能。",
    )
    add_heading_cn(doc, "2.5.3 创新点与优势", 3)
    add_para(
        doc,
        "本项目将图谱事实、原始来源和候选人证据分开建模，再在解释阶段汇合，避免“岗位需要 Kubernetes 等于候选人具备 Kubernetes”这类逻辑错误。与“只在提示词中要求不要幻觉”相比，检索、阈值、引用、审计和人工审核构成多层防线。该机制只能降低风险，不能宣称彻底消除幻觉。",
    )

    # ========== Chapter 3 ==========
    add_heading_cn(doc, "3 架构设计", 1)
    add_heading_cn(doc, "3.1 项目整体架构", 2)
    add_heading_cn(doc, "3.1.1 三层全栈与数据闭环", 3)
    add_para(
        doc,
        "系统整体划分为展示层、服务层和数据层。展示层由 React 19、TypeScript、Vite 与 Express 网关组成；服务层由 FastAPI 和 JDK 21 Java 分析服务组成；数据层由 MySQL、Elasticsearch、Neo4j 和 Milvus 组成。三层通过统一 API 和稳定实体 ID 形成数据闭环：采集记录经 ETL 进入结构化存储和检索索引，岗位—技能关系进入图谱，用户简历经解析形成候选人证据，匹配结果和复核反馈再沉淀为评估记录。浏览器不直接访问数据库。",
    )
    add_heading_cn(doc, "3.1.2 前后端分离设计", 3)
    add_para(
        doc,
        "前端负责状态呈现与交互编排，不在浏览器中保存数据库凭据或承担核心评分真值。所有岗位、图谱、评估和用户数据经 Express 网关访问后端；网关处理统一路径、认证转发、文件上传和部分格式解析，FastAPI 与 Java 服务对外提供稳定 JSON 契约。",
    )
    add_heading_cn(doc, "3.1.3 模块化组件集成", 3)
    add_para(
        doc,
        "系统按职责拆分为采集适配器、ETL 与质量门禁、岗位归一与技能抽取、图谱构建、检索服务、简历解析、匹配诊断、历史演化、证据生成、认证与管理等模块。组件集成遵循可降级原则：外部模型不可用时保留规则结果，向量检索不可用时不影响结构化岗位浏览；降级必须显式提示能力受限。",
    )

    add_heading_cn(doc, "3.2 前端界面", 2)
    add_heading_cn(doc, "3.2.1 前端架构与技术选型", 3)
    add_para(
        doc,
        "正式前端位于 talentmatch-frontend/，采用 React 19、TypeScript、Vite 与 Express。React 负责组件化界面，TypeScript 约束接口数据类型，Vite 提供开发构建，Express 同时承担服务端入口与 API 网关。前端按页面、业务组件、数据请求和通用状态分层。",
    )
    add_heading_cn(doc, "3.2.2 图谱可视化与匹配诊断界面", 3)
    add_para(
        doc,
        "图谱界面以岗位、技能和能力维度为不同视觉类型，支持缩放、拖拽、适应画布、节点选择以及筛选。匹配诊断界面组织为“简历输入—目标岗位—评估执行—结果解释”主路径，结果页同时展示总分、命中技能、缺失技能、能力维度、证据片段和建议。",
    )
    add_heading_cn(doc, "3.2.3 演化分析、岗位浏览与管理端界面", 3)
    add_para(
        doc,
        "演化分析界面支持选择标准岗位族和历史时间段，展示技能需求序列、阶段差异、来源覆盖和样本提示。岗位浏览界面提供关键词、城市、来源、岗位族等筛选；管理端用于查看数据质量、组件连接、用户与审核状态。界面文案统一使用“历史变化”“样本内趋势”，不使用预测性表达。",
    )
    add_heading_cn(doc, "3.2.4 交互设计要点", 3)
    add_para(
        doc,
        "交互设计以可理解、可恢复和可核对为原则。长流程采用分步提示并保留上下文；上传、解析、评估等异步操作提供加载、成功、失败和重试状态；空数据页说明缺少什么以及下一步可以做什么。颜色不能作为唯一状态编码，关键差距同时使用文字、图标和数值。",
    )

    add_heading_cn(doc, "3.3 后端服务集成", 2)
    add_heading_cn(doc, "3.3.1 数据库设计与配置", 3)
    add_para(
        doc,
        "MySQL 用于用户、岗位、评估、认证会话和管理配置；Elasticsearch 建立岗位全文索引并支持条件过滤和聚合；Neo4j 存储岗位、技能、能力维度及其关系；Milvus 存储人才向量及相关元数据。开发环境由 Docker Compose 启动 MySQL 8.4、Elasticsearch 8.13.4、Neo4j 5.26 Community 和 Milvus 2.6.19。演示默认口令仅限本地环境。",
    )
    add_heading_cn(doc, "3.3.2 RESTful API 设计", 3)
    add_para(
        doc,
        "FastAPI 提供统一 /api/* 入口和开发环境下的 OpenAPI 文档。典型接口包括岗位列表与详情、岗位全文搜索、图谱与图谱摘要、岗位版本与差异、历史演化、匹配诊断、RAG 证据生成和系统健康检查。API 统一使用 JSON 响应与 HTTP 状态码；数据库不可用返回 503，认证失败返回 401，权限不足返回 403。",
    )
    add_heading_cn(doc, "3.3.3 认证鉴权（JWT）", 3)
    add_para(
        doc,
        "认证由 FastAPI 实现，登录后签发携带会话标识的 JWT，并可通过 HttpOnly Cookie 服务浏览器会话。后端校验令牌签名、有效期和数据库会话状态；Express 网关向 FastAPI 验证令牌后再转发受保护请求。权限至少区分普通用户与管理员。",
    )
    add_incomplete(doc, "生产环境密钥轮换、暴力破解防护与多角色细粒度权限的完整验收证据仍需补充。")
    add_heading_cn(doc, "3.3.4 前后端联调与网关代理", 3)
    add_para(
        doc,
        "Express 网关统一承接浏览器请求，将存储与业务接口转发到 FastAPI，将兼容的分析请求转发到 Java 服务。文件上传在网关限制类型与大小。联调以接口契约和真实错误为准：前端不得把连接失败当作空列表，网关不得用静态分数覆盖后端异常。",
    )

    add_heading_cn(doc, "3.4 分析与智能服务架构", 2)
    add_heading_cn(doc, "3.4.1 FastAPI 与 Java 分析引擎协同", 3)
    add_para(
        doc,
        "FastAPI 运行于 8080 端口，承担认证、业务存储、检索、图谱查询和竞赛核心 API；JDK 21 Java 分析服务运行于 8081 端口，承担规则匹配、图谱与历史演化等分析能力。二者共享稳定的岗位 ID、技能名和 JSON 契约。",
    )
    add_heading_cn(doc, "3.4.2 服务间通信与调用机制", 3)
    add_para(
        doc,
        "服务间通信采用 HTTP/JSON。调用方设置超时，将上游错误映射为明确状态，并保留请求标识用于日志追踪。服务降级遵循“保留确定性结果、明确缺失增强能力”：模型服务失败时仍可返回规则匹配和证据列表，但不得将降级结果标成完整 RAG。",
    )
    add_heading_cn(doc, "3.4.3 大模型 API 集成与国产化适配", 3)
    add_para(
        doc,
        "大模型通过可配置供应商、基础 URL、模型名和 API Key 接入，密钥只从本地环境变量或受控配置读取，不写入仓库。现有代码支持 DeepSeek 等 OpenAI 兼容接口。模型主要用于对结构化结果进行文本增强，不承担唯一评分决策。国产化适配采用接口抽象，未配置模型时回退到确定性模板。",
    )
    add_incomplete(doc, "国产模型效果对比、成本与安全审计的正式验收尚未完成；“可配置”不等于已完成全栈国产认证。")
    add_heading_cn(doc, "3.4.4 向量数据库与知识库管理", 3)
    add_para(
        doc,
        "Milvus 用于人才向量及相关检索；岗位文本和证据材料的全文检索主要由 Elasticsearch 承担；岗位—技能结构由 Neo4j 承担。三者通过稳定实体 ID 汇合。知识库管理包括文档切分、元数据、来源、版本、索引重建和删除同步。",
    )
    add_para(doc, "岗位文档 RAG 已实现版本化切分、稳定实体与分块 ID、Elasticsearch 全文索引、独立 Milvus 证据集合、Neo4j 查询扩展、RRF 混合召回、别名式全量重建和跨存储删除同步。评测固化索引版本和数据集哈希并输出检索、忠实度与延迟指标；正式生产数值仍以完成双人标注、仲裁和冻结 qrels 为前提。")

    add_heading_cn(doc, "3.5 技术栈详解", 2)
    add_table(
        doc,
        ["层次", "组件", "当前职责", "成熟度口径"],
        [
            ["展示与网关", "React 19 / TypeScript / Vite / Express", "页面、交互、文件入口、API 代理", "已实现主路径"],
            ["Python 服务", "Python 3.12 / FastAPI / SQLAlchemy", "认证、业务 API、编排", "已实现主路径"],
            ["Java 分析", "JDK 21 HTTP 服务", "规则匹配、图谱/演化分析", "已实现主路径"],
            ["结构化存储", "MySQL 8.4", "用户、岗位、评估、会话", "已实现"],
            ["全文检索", "Elasticsearch 8.13.4", "岗位索引、过滤与聚合", "已实现"],
            ["图数据库", "Neo4j 5.26 Community", "岗位—技能—能力关系", "已实现"],
            ["向量数据库", "Milvus 2.6.19", "人才向量存储和检索", "基础能力已实现"],
            ["基础设施", "Docker Compose", "本地数据库编排", "已实现"],
            ["生成模型", "DeepSeek 等兼容 API", "结构化事实上的文本增强", "可配置，非核心必需"],
            ["RAG", "ES全文＋Milvus证据向量＋Neo4j扩展＋RRF", "证据引用、低置信拦截、审计与索引生命周期", "工程闭环已实现；正式指标待测"],
        ],
    )

    # ========== Chapter 4 ==========
    add_heading_cn(doc, "4 功能介绍", 1)
    add_heading_cn(doc, "4.1 功能总体概述", 2)
    add_para(
        doc,
        "TalentMatch 面向三类场景组织功能：岗位事实侧提供多源采集、质量门禁、岗位浏览与能力图谱；分析侧提供历史演化、新岗位候选与岗位定义辅助；人才侧提供简历解析、可解释匹配、差距可视化和分阶段学习建议。各功能共享同一套岗位族、技能词表和来源字段，保证页面之间口径一致。",
    )
    add_bullets(
        doc,
        [
            "数据入口：多源官方招聘适配采集、统一 Schema、去重归并、质量评分与溯源",
            "知识组织：岗位/技能/能力关系建模、全景图谱交互、新岗位候选与定义建议",
            "动态分析：技能需求时序对比、既有岗位能力更新、趋势洞察展示（历史样本内）",
            "人岗决策辅助：简历要素抽取、多维度匹配计分、证据回查、差距解释与学习路径",
        ],
    )

    add_heading_cn(doc, "4.2 多源招聘数据采集与治理", 2)
    add_heading_cn(doc, "4.2.1 多源适配采集", 3)
    add_para(
        doc,
        "系统为来源配置、请求传输、限速重试、原始响应保存和运行清单设置相互独立的组件。当前展示口径接入美团、腾讯、华为、百度 4 个官方招聘渠道，共形成 546 条在招岗位冻结快照。适配器只负责把来源响应转换为采集合同规定的中间对象，追溯字段随记录一并传递。",
    )
    add_heading_cn(doc, "4.2.2 统一 Schema 与去重归并", 3)
    add_para(
        doc,
        "进入治理层的岗位被映射为统一 Schema，核心字段包括来源标识、原始岗位编号、岗位名称、公司、城市、职责、要求、发布时间、采集时间、标准岗位族、标准技能、质量标记和内容哈希。去重采用来源内主键与跨来源内容特征相结合的方式，归并时保留来源和时间信息。",
    )
    add_heading_cn(doc, "4.2.3 质量评分与溯源标记", 3)
    add_para(
        doc,
        "质量门禁围绕关键字段完整性、职责与要求文本长度、来源合法性、技能命中和重复内容等缺陷进行扣分和分级。通过门禁的记录才进入当前展示统计、图谱关系生成和主要分析链路。每条可用记录保留 source_id、source_url、origin_record_id、collected_at、published_at、content_hash、quality_score 和 quality_flags 等字段。",
    )

    add_heading_cn(doc, "4.3 岗位能力图谱构建与可视化", 2)
    add_heading_cn(doc, "4.3.1 岗位/技能/能力关系建模", 3)
    add_para(
        doc,
        "系统以岗位、技能和能力维度为核心实体，将“岗位需要某技能”“技能归属某能力维度”等关系结构化表达。岗位关系可携带必备或加分属性、权重、来源和时间信息。当前展示口径包含 156 个标准岗位族和 1130 条图谱关系。",
    )
    add_heading_cn(doc, "4.3.2 全景图谱交互展示", 3)
    add_para(
        doc,
        "前端图谱页面把岗位、技能和能力节点按类型区分，并提供岗位族、技术栈或关系类型等筛选入口。用户可缩放、拖动和选择节点，查看相邻关系、关系属性及来源信息。该视图用于验证而非仅作装饰：用户能够从某岗位追踪到必备技能，再查看技能所属能力维度。",
    )
    add_incomplete(doc, "超大规模图布局性能、复杂路径分析和图谱编辑协作尚未形成正式性能结论。")
    add_heading_cn(doc, "4.3.3 新岗位发现与岗位定义生成", 3)
    add_para(
        doc,
        "新岗位发现以未能稳定映射到现有岗位族的高质量岗位为候选，结合名称变体、技能组合、来源数量和时间变化形成发现线索。岗位定义生成采用“结构化证据先行、生成表述后置”的原则，并把结果标记为待审核。",
    )
    add_para(
        doc,
        "【阶段完成】大规模时序聚类自动发现与稳定性验证已闭合：对110,220行仓储输入完成去重和质量门禁，保留54,599条有效岗位，形成15,893个聚类；按多来源、多周窗口和稳定性阈值筛出3个新兴岗位候选。证据约束的大模型自动定稿、字段白名单校验与失败回退链路已实现并通过单元测试。【待授权】当前真实DeepSeek出站调用因尚未获得岗位证据外发授权而未执行成功，3个候选仍为规则草案；获得授权后可通过同一命令完成真实模型定稿，现阶段不把规则草案表述为大模型定稿结果。",
    )

    add_heading_cn(doc, "4.4 动态演化与趋势分析", 2)
    add_heading_cn(doc, "4.4.1 技能需求时序对比", 3)
    add_para(
        doc,
        "系统按标准岗位族和时间窗口聚合技能出现情况，用于比较不同月份或版本中技能需求的增减。通过先做岗位消歧、技能同义归一和重复内容控制，减少“名称变化被误判为能力变化”的问题。当前已经实现的是历史聚合与版本对比，不是对未来的趋势预测。",
    )
    add_heading_cn(doc, "4.4.2 既有岗位能力更新", 3)
    add_para(
        doc,
        "当新批次岗位数据进入系统后，治理层重新计算标准岗位族的技能集合、需求频次和关系属性，并生成可比较的版本。更新结果区分新增、移除和权重变化，保留对应时间及来源。",
    )
    add_heading_cn(doc, "4.4.3 趋势洞察展示", 3)
    add_para(
        doc,
        "趋势页面将岗位数量、技能热度变化、来源构成和时间范围放在同一上下文中展示。页面中的“趋势”专指已发生数据的统计变化；任何自然语言洞察均应附带时间窗、样本量和来源边界。",
    )
    add_incomplete(doc, "未来趋势预测、置信区间和跨行业外推均列为规划中能力。")

    add_heading_cn(doc, "4.5 简历解析与人岗匹配诊断", 2)
    add_heading_cn(doc, "4.5.1 简历要素抽取", 3)
    add_para(
        doc,
        "系统接收带文本层的 PDF、DOCX 或直接粘贴文本，提取技能、项目、工作经历和教育等候选要素。抽取结果需保留原始片段或可定位文本。当前文本型文档主路径可用；现有 24 条 holdout 中技能抽取 F1=0.8125 仅为单标注者小样本诊断结果。",
    )
    add_incomplete(doc, "扫描件 OCR 完备证据链与大样本正式准确率尚未完成。")
    add_heading_cn(doc, "4.5.2 多维度匹配计分", 3)
    add_para(
        doc,
        "匹配服务读取目标岗位的必备技能、加分技能和能力维度，将简历证据经过同义归一后计算命中与缺口，再按权重聚合为维度分和总分。规则计分先于自然语言解释。系统另有 165 条确定性回归用于防止代码修改破坏既有规则；该回归不是独立样本准确率。",
    )
    add_incomplete(doc, "正式分数校准、困难样本评测和与真实招聘结果关联验证待完成。")
    add_heading_cn(doc, "4.5.3 匹配依据与证据回查", 3)
    add_para(
        doc,
        "评估结果不只给出总分，还列出命中技能、缺失技能、各能力维度覆盖情况及相应简历片段。用户可从岗位要求追踪到图谱关系与原始招聘来源，并从候选人侧回查简历证据。",
    )

    add_heading_cn(doc, "4.6 能力差距解释与学习路径建议", 2)
    add_heading_cn(doc, "4.6.1 能力差距可视化", 3)
    add_para(
        doc,
        "能力差距由岗位要求集合与候选证据集合比较得到，按“已覆盖、部分覆盖、缺失、待核实”分类展示。雷达图、进度条或技能清单用于呈现维度差异，同时保留具体技能及权重。",
    )
    add_heading_cn(doc, "4.6.2 分阶段学习路径生成", 3)
    add_para(
        doc,
        "学习路径依据缺失技能的必备程度、能力维度依赖和岗位目标组织为分阶段任务，优先补足阻塞性基础，再安排工程实践和综合验证。当前系统可根据规则模板输出阶段性建议，生成式模型仅作为可选的表述增强。",
    )
    add_incomplete(doc, "课程资源实时检索、学习进度持久化与学习成效验证尚无正式实现证据。")
    add_heading_cn(doc, "4.6.3 评估报告输出", 3)
    add_para(
        doc,
        "评估报告汇总目标岗位、数据时间、简历解析状态、匹配总分、维度分、命中证据、关键缺口、风险提示和学习建议。报告定位为辅助评估材料，不是录用结论或职业资格证明。",
    )
    add_incomplete(doc, "正式 PDF/文档导出的字段完整性、隐私脱敏和批量生成性能仍需单独验收。")

    # ========== Chapter 5 ==========
    add_heading_cn(doc, "5 项目创新点", 1)
    add_heading_cn(doc, "5.1 项目优势分析", 2)
    add_heading_cn(doc, "5.1.1 全链路闭环优势", 3)
    add_para(
        doc,
        "项目把多源采集、统一治理、岗位归一、能力图谱、历史演化、简历解析、匹配解释和人工复核连接为一条可运行链路。同一份来源证据能够贯穿岗位展示、图谱关系和匹配结果，减少模块间口径不一致。这一优势首先是工程闭环和可审计性，而不是已经证明的算法领先。",
    )
    add_heading_cn(doc, "5.1.2 对比传统招聘/匹配平台的差异", 3)
    add_para(
        doc,
        "传统关键词筛选常把岗位与简历压缩为词项重合度，难以表达技能所属能力、必备程度、时间变化和证据来源。TalentMatch 用标准岗位族与能力图谱组织需求，用命中证据和缺口解释匹配，并把历史版本纳入岗位能力更新。系统也不把大模型文本作为最终裁决。",
    )
    add_incomplete(doc, "尚未通过与商业招聘平台的同条件用户实验，不能写成全面优于现有平台。")
    add_heading_cn(doc, "5.1.3 技术选型对比与国产化程度", 3)
    add_para(
        doc,
        "前端采用 React、TypeScript 和 Vite，业务服务采用 FastAPI，规则分析服务采用 JDK 21 Java；MySQL、Elasticsearch、Neo4j 和 Milvus 分别承载结构化数据、全文检索、图关系和向量存储。大模型接口采用兼容式接入，可配置国产模型服务。这里的“国产化适配”指接口和部署策略具备替换能力，不等同于所有基础组件均为国产。",
    )

    add_heading_cn(doc, "5.2 多源数据与岗位发现创新", 2)
    add_heading_cn(doc, "5.2.1 多源交叉验证与质量门禁", 3)
    add_para(
        doc,
        "项目把来源登记、字段完整性、去重、技能命中、时间信息和内容哈希设置为入库与下游使用的门禁。多源重复既可被识别为冗余，也可在保留来源的前提下成为岗位事实的旁证。当前“多源交叉验证”仍主要表现为可回查与规则治理。",
    )
    add_incomplete(doc, "自动一致性评分和冲突仲裁尚未完成。")
    add_heading_cn(doc, "5.2.2 新兴岗位发现与定义生成", 3)
    add_para(
        doc,
        "系统把新兴岗位识别拆为候选发现、证据汇总、定义建议和人工审核四步。候选不只依赖名称新颖度，还结合无法归一的标题、共同技能组合、来源数和历史变化。定义生成要求输出职责边界、核心技能、相关岗位及来源编号，并保持待审核状态。",
    )

    add_heading_cn(doc, "5.3 图谱驱动的匹配与路径创新", 2)
    add_heading_cn(doc, "5.3.1 知识图谱驱动的可解释匹配", 3)
    add_para(
        doc,
        "图谱为岗位技能提供结构、权重和能力归属，匹配结果因此能说明某项简历证据命中了哪条岗位要求、贡献了哪个维度分、又有哪些必备技能缺失。现阶段图谱信号与规则链路已经接入主流程，但正式方法增益尚未被证明。",
    )
    add_incomplete(doc, "双人标注与完整池化标签完成前，不得宣称图谱方法显著优于 BM25/向量/关键词基线。")
    add_heading_cn(doc, "5.3.2 基于能力差距的学习路径规划", 3)
    add_para(
        doc,
        "项目把“匹配不足”转化为可执行的能力差距集合，再按技能依赖、必备程度和学习顺序组织阶段性路径。当前路径建议主要由规则模板和结构化缺口驱动，具备确定性与可检查性。",
    )
    add_incomplete(doc, "资源质量评价、用户完成情况追踪和真实学习增益尚无实验结果。")

    add_heading_cn(doc, "5.4 动态演化与证据约束", 2)
    add_heading_cn(doc, "5.4.1 岗位能力时序演化表达", 3)
    add_para(
        doc,
        "岗位能力通过岗位族、技能关系、时间窗和版本快照表达变化。新增、移除和权重变化均可与来源记录关联。当前兑现的是历史聚合和版本差异，不包含未来预测。",
    )
    add_heading_cn(doc, "5.4.2 图谱事实回查与待审核标记", 3)
    add_para(
        doc,
        "图谱关系和生成结论都应携带来源编号或能够回到原始岗位记录；证据不足、来源冲突或模型新增的主张进入待审核队列。当前已具备确定性证据检索、来源引用和低置信拦截基础。",
    )
    add_para(doc, "多阶段 RAG、结构化引用、无据阻断和自动来源一致性检查已接入；当前合成回归用于防回退，正式事实核验效果指标仍需在双人标注并仲裁的真实样本上计算。")
    add_heading_cn(doc, "5.4.3 能力差距可视化解释", 3)
    add_para(
        doc,
        "系统将技能缺口聚合到能力维度，同时保留具体缺失项和证据状态。当前可主张界面和解释链已经实现，不主张已经量化提升招聘决策质量。",
    )

    add_heading_cn(doc, "5.5 内容安全与合规", 2)
    add_heading_cn(doc, "5.5.1 AI 生成结论的证据约束与审核", 3)
    add_para(
        doc,
        "AI 输出被限定为结构化结果的语言增强：岗位事实、技能命中和缺口先由数据与规则产生，模型不得覆盖确定性分数，也不得补写简历中不存在的经历。无模型密钥、检索失败或证据不足时，系统应降级到规则结果。",
    )
    add_heading_cn(doc, "5.5.2 简历与用户数据隐私保护", 3)
    add_para(
        doc,
        "简历包含联系方式、教育经历和工作经历等个人信息，系统应遵循最小必要原则：只采集完成评估所需字段，限制访问范围，传输和存储采取保护措施，并为删除、脱敏和审计预留机制。当前可确认本地文本解析优先、JWT 鉴权和敏感配置不入库等基础措施。",
    )
    add_incomplete(doc, "企业级细粒度权限、完整审计日志、保留期限自动执行和隐私合规测试尚需完善，不能写成已通过正式合规认证。")

    # ========== Chapter 6 ==========
    add_heading_cn(doc, "6 项目测试", 1)
    add_heading_cn(doc, "6.1 用户全流程测试", 2)
    add_heading_cn(doc, "6.1.1 账号注册与登录", 3)
    add_para(
        doc,
        "测试目的是验证注册、登录、令牌保存、受保护接口访问和退出，并检查错误密码、重复账号、过期或缺失 JWT 等异常分支。现有仓库包含认证路由与安全相关测试，前端交付验收也覆盖主导航可用性，可记为“基础流程已测”。",
    )
    add_incomplete(doc, "生产环境下的令牌刷新、长期会话、暴力破解防护和多角色细粒度权限尚无完整验收证据。")
    add_heading_cn(doc, "6.1.2 岗位浏览与图谱查看", 3)
    add_para(
        doc,
        "从当前 546 条冻结快照中选取不同来源和岗位族样本，依次检查列表字段、详情链接、图谱节点与关系，并核对页面统计口径是否保持为 546 条岗位、156 个岗位族和 1130 条关系。现有 UI 验收确认图谱页面具备响应结构校验、非法边过滤和错误边界。",
    )
    add_heading_cn(doc, "6.1.3 简历上传与人岗匹配诊断", 3)
    add_para(
        doc,
        "验证文本型 PDF、DOCX 或粘贴文本能够进入解析与匹配链路，并输出目标岗位、命中技能、缺失技能、维度分和证据片段。当前文本主路径和规则匹配具备演示基础，165 条确定性回归可用于防回退。",
    )
    add_incomplete(doc, "扫描件 OCR、空输入分数校准和大规模简历解析准确率仍待测。")
    add_heading_cn(doc, "6.1.4 差距分析与学习路径追踪", 3)
    add_para(
        doc,
        "验证匹配结果中的缺口能正确映射到能力维度，并生成与缺口一致的阶段性学习建议。现有规则型差距展示与阶段建议可记为“基础输出可测”。",
    )
    add_incomplete(doc, "学习进度持久化、资源有效性、个性化调整和真实学习成效尚无证据。")
    add_heading_cn(doc, "6.1.5 演化分析与结果反馈", 3)
    add_para(
        doc,
        "验证用户能选择岗位族和历史时间窗，查看技能变化、版本差异和来源边界。当前历史聚合和版本查看具备演示与接口验收基础。",
    )
    add_incomplete(doc, "未来趋势预测模型、预测回测、反馈闭环持久化均未完成。")

    add_heading_cn(doc, "6.2 数据治理与图谱能力测试", 2)
    add_heading_cn(doc, "6.2.1 多源采集与去重正确性", 3)
    add_para(
        doc,
        "验证 4 个官方渠道适配器能按合同输出字段，重复抓取不会重复计入当前快照。当前 546 条冻结快照和适配器合同可支撑静态审计。",
    )
    add_incomplete(doc, "跨周期重复召回率、语义级近重复准确率和来源接口长期稳定性尚无正式实测。")
    add_heading_cn(doc, "6.2.2 ETL 统一 Schema 与质量门禁", 3)
    add_para(
        doc,
        "验证原始字段能够稳定映射到统一 Schema，缺陷能触发相应质量标记。现有 165 条确定性回归中包含规则链的防回退证据，但它不是独立数据质量准确率。",
    )
    add_heading_cn(doc, "6.2.3 岗位能力图谱构建与查询", 3)
    add_para(
        doc,
        "对当前图谱运行结构审计：检查节点标识唯一、关系两端存在、关系类型合法、来源字段非空。当前口径的 156 个岗位族和 1130 条关系可复现。",
    )
    add_heading_cn(doc, "6.2.4 动态演化统计与展示", 3)
    add_para(
        doc,
        "验证同一岗位族在不同时间窗的技能频次、增减关系和版本差异能够被确定性复算。当前历史聚合属于已实现范围。",
    )
    add_incomplete(doc, "趋势预测、置信区间、概念漂移检测以及来源偏差校正尚无结果。")

    add_heading_cn(doc, "6.3 匹配、检索与 RAG 效果测试", 2)
    add_heading_cn(doc, "6.3.1 语义/混合检索准确性测试", 3)
    add_para(
        doc,
        "统一入口固定查询、候选集、随机种子和 Precision@10、Recall@10、F1@10、MRR@10、nDCG@10 定义。正式通过条件为每个查询具备当前快照内的完整池化标注，至少两名独立标注者完成一致性检查与仲裁。",
    )
    add_incomplete(
        doc,
        "旧 qrels 大量失效、仅少量查询可评且只有 1 名标注者；正式 formal_metrics 为空，状态为待双人标注。离线哈希向量不得表述为预训练语义向量。",
    )
    add_heading_cn(doc, "6.3.2 人岗匹配可解释性验证", 3)
    add_para(
        doc,
        "验证用户能否从总分定位到岗位要求、简历证据、计分贡献和关键缺口。当前只有规则输出和页面证据链的工程验证，尚无双人可解释性评分。",
    )
    add_incomplete(doc, "正式可解释性双人评分待测。")
    add_heading_cn(doc, "6.3.3 RAG 增强生成与证据回查评估", 3)
    add_para(
        doc,
        "测试应分别评价检索召回、答案忠实度、引用正确性、无证据拒答和人工审核命中率。当前只实现轻量确定性证据检索、来源引用和低置信拦截基础。",
    )
    add_incomplete(doc, "生产级 RAG 效果待测，不得报告幻觉率或 RAG 准确率。")

    add_heading_cn(doc, "6.4 解析与评估测试", 2)
    add_heading_cn(doc, "6.4.1 简历要素抽取准确性测试", 3)
    add_para(
        doc,
        "当前仅有 24 条单标注者 holdout，其中技能抽取 F1=0.8125、岗位分类准确率=0.6667，样本规模小且两项任务各 12 条，只能用于诊断。",
    )
    add_incomplete(doc, "项目经历、教育字段及扫描件 OCR 没有正式准确率，总体状态为待扩样验证。")
    add_heading_cn(doc, "6.4.2 技能差距诊断正确性验证", 3)
    add_para(
        doc,
        "验证缺口列表是否与岗位必备技能和简历证据的集合差一致。现有规则回归可检查确定性集合运算未退化，但没有独立双人标注的差距诊断指标。",
    )
    add_incomplete(doc, "正式差距诊断指标与分数校准待测。")
    add_heading_cn(doc, "6.4.3 匹配评估报告生成", 3)
    add_para(
        doc,
        "验证评估报告是否完整包含目标岗位、版本、解析状态、总分、维度分、依据、缺口、风险和建议。当前评估页面与基础结果输出可用于流程演示。",
    )
    add_incomplete(doc, "批量文档导出、严格版式验收、长期保存一致性和隐私清除尚无完整测试证据。")

    add_heading_cn(doc, "6.5 系统质量保障", 2)
    add_heading_cn(doc, "6.5.1 幻觉防控与人工审核流程测试", 3)
    add_para(
        doc,
        "验证系统在证据充分、证据不足、来源冲突和模型不可用时，能正确选择生成、降级、拦截或待审核。当前 UI 已能展示被拦截主张，轻量证据绑定与低置信拦截具备基础。",
    )
    add_para(doc, "生产级 RAG 编排、自动来源回查、稳定引用和审核审计已经接入；正式幻觉率和忠实度数值仍需在双人标注并仲裁的真实样本上评测。")
    add_heading_cn(doc, "6.5.2 系统性能与并发测试", 3)
    add_para(
        doc,
        "验证岗位检索、图谱查询、简历解析和匹配接口在目标并发下的响应时间、吞吐量、错误率和资源占用。现有证据主要是构建、路由和主流程可运行验证。",
    )
    add_incomplete(doc, "没有可支持生产并发的正式压测报告，不报告未经实测的 QPS 或毫秒级承诺。")
    add_heading_cn(doc, "6.5.3 兼容性与响应式适配测试", 3)
    add_para(
        doc,
        "现有前端验收记录支持 390/1024/1440 像素视口与构建门禁通过，可记为“指定环境已测”。更多浏览器版本、真实移动设备、屏幕阅读器和完整 WCAG 审计尚未完成。",
    )

    # ========== Chapter 7 ==========
    add_heading_cn(doc, "7 总结展望", 1)
    add_heading_cn(doc, "7.1 系统总结", 2)
    add_para(
        doc,
        "TalentMatch 围绕新兴岗位识别滞后、既有岗位能力漂移和人岗匹配缺少证据三个问题，构建了从多源招聘数据治理到岗位能力图谱、历史演化、简历解析、规则匹配和差距解释的闭环。当前冻结口径包含 4 个官方渠道的 546 条岗位、156 个标准岗位族和 1130 条图谱关系，能够支撑岗位浏览、图谱查看、文本简历评估和历史变化展示。",
    )
    add_para(
        doc,
        "现有测试证据必须分层理解：165 条确定性回归说明固定规则链没有发生回退；24 条单标注者 holdout 上技能抽取 F1=0.8125、岗位分类准确率=0.6667，只能暴露早期风险。项目已形成可运行和可审计的工程基础，但尚不足以支持生产级准确率、方法显著优越或替代人工招聘判断的结论。",
    )
    add_heading_cn(doc, "7.2 技术与应用价值", 2)
    add_para(
        doc,
        "技术价值在于统一了数据、图谱、时序与匹配的证据口径：来源字段贯穿采集、关系和解释，规则分数可以复算，岗位能力变化可以按版本回查，低置信内容可以进入审核。应用上，系统可辅助招聘人员梳理岗位要求、准备面试问题和复核匹配依据，也可帮助求职者识别能力缺口并形成阶段性学习建议。其边界是辅助决策而非自动录用。",
    )
    add_heading_cn(doc, "7.3 未来展望", 2)
    add_para(
        doc,
        "短期工作应优先补齐研究证据：扩大分层 holdout，完成两名独立标注者与第三方仲裁，在同一 546 条冻结快照上重建有效 qrels，并公平比较关键词、BM25、真实语义向量、图谱增强和完整方法；同时完成匹配分校准、空输入防护和困难样本回归。",
    )
    add_para(
        doc,
        "中期工作包括完善扫描件 OCR 证据链、候选人与评估状态持久化、细粒度权限和审计，并建设带引用、可拒答、可自动回查的生产级 RAG。长期可在来源覆盖和有效历史月份足够后研究趋势预测，但须采用时间切分回测、置信区间和漂移监控。",
    )
    add_incomplete(doc, "OCR、生产级 RAG、系统级分数校准和未来趋势预测在验证完成前继续标记为规划中或待完善。")

    # ========== References ==========
    add_heading_cn(doc, "参考文献", 1)
    refs = [
        "[1] Senger E, Zhang M, van der Goot R, Plank B. Deep Learning-based Computational Job Market Analysis: A Survey on Skill Extraction and Classification from Job Postings[C]//Proceedings of the First Workshop on Natural Language Processing for Human Resources. 2024: 1-15.",
        "[2] Gnehm A, Bühlmann E, Buchs H, Clematide S. Fine-Grained Extraction and Classification of Skill Requirements in German-Speaking Job Ads[C]//Proceedings of the Fifth Workshop on Natural Language Processing and Computational Social Science. 2022: 14-24.",
        "[3] Kavas H, Serra-Vidal M, Wanner L. Multilingual Skill Extraction for Job Vacancy-Job Seeker Matching in Knowledge Graphs[C]//Proceedings of the Workshop on Generative AI and Knowledge Graphs. 2025: 146-155.",
        "[4] Wasi A T. HRGraph: Leveraging LLMs for HR Data Knowledge Graphs with Information Propagation-based Job Recommendation[C]//Proceedings of the Workshop on Knowledge Augmented Methods for Natural Language Processing. 2024: 56-62.",
        "[5] Cai B, Xiang Y, Gao L, et al. Temporal Knowledge Graph Completion: A Survey[EB/OL]. arXiv:2201.08236, 2022.",
        "[6] Jiang X, Xu C, Shen Y, et al. On the Evolution of Knowledge Graphs: A Survey and Perspective[EB/OL]. arXiv:2310.04835, 2023.",
        "[7] Vyas M, Chakraborty A, Gupta V. JobMatchAI: An Intelligent Job Matching Platform Using Knowledge Graphs, Semantic Search and Explainable AI[C]//Proceedings of the 64th Annual Meeting of the Association for Computational Linguistics: System Demonstrations. 2026: 526-535.",
        "[8] Lewis P, Perez E, Piktus A, et al. Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks[C]//Advances in Neural Information Processing Systems. 2020, 33: 9459-9474.",
        "[9] Es S, James J, Espinosa Anke L, Schockaert S. RAGAs: Automated Evaluation of Retrieval Augmented Generation[C]//Proceedings of the 18th Conference of the European Chapter of the Association for Computational Linguistics: System Demonstrations. 2024: 150-158.",
        "[10] Krishna S, Krishna K, Mohananey A, et al. Fact, Fetch, and Reason: A Unified Evaluation of Retrieval-Augmented Generation[EB/OL]. arXiv:2409.12941, 2024.",
        "[11] Li C, Flanigan J. RAC: Efficient LLM Factuality Correction with Retrieval Augmentation[C]//Findings of the Association for Computational Linguistics: EMNLP 2025. 2025: 25145-25159.",
        "[12] 国务院. 国务院关于印发“十四五”数字经济发展规划的通知（国发〔2021〕29号）[EB/OL]. https://www.gov.cn/zhengce/zhengceku/2022-01/12/content_5667817.htm, 2022-01-12.",
        "[13] 人力资源社会保障部等. 关于印发《加快数字人才培育支撑数字经济发展行动方案（2024—2026年）》的通知（人社部发〔2024〕37号）[EB/OL]. https://www.gov.cn/zhengce/zhengceku/202404/content_6945920.htm, 2024-04-02.",
        "[14] 人力资源社会保障部, 教育部, 发展改革委, 财政部. 关于印发“十四五”职业技能培训规划的通知（人社部发〔2021〕102号）[EB/OL]. https://www.gov.cn/zhengce/zhengceku/2021-12/17/content_5661662.htm, 2021-12-15.",
        "[15] 国家发展改革委, 人力资源社会保障部等. 关于发展数字经济稳定并扩大就业的指导意见[EB/OL]. https://www.gov.cn/zhengce/zhengceku/2018-12/31/content_5435095.htm, 2018.",
        "[16] FastAPI Documentation[EB/OL]. https://fastapi.tiangolo.com/.",
        "[17] Neo4j Documentation[EB/OL]. https://neo4j.com/docs/.",
        "[18] Elasticsearch Reference[EB/OL]. https://www.elastic.co/guide/en/elasticsearch/reference/.",
        "[19] Milvus Documentation[EB/OL]. https://milvus.io/docs/.",
        "[20] Docker Compose Documentation[EB/OL]. https://docs.docker.com/compose/.",
    ]
    for r in refs:
        add_para(doc, r, first_line=False, space_after=4)
    add_incomplete(doc, "中文核心论文与国家职业标准条目仍建议赛前补充并逐项核对出处。")

    # ========== Appendix A ==========
    add_heading_cn(doc, "附录A 主张与证据对照", 1)
    add_para(
        doc,
        "本附录把说明书中的关键主张拆解为“主张—证据—边界—状态”四项。状态分为“已支持”“有限支持”“待验证”和“不支持”四级。",
        first_line=False,
    )
    add_table(
        doc,
        ["编号", "主张", "主要证据", "状态"],
        [
            ["A-01", "形成多源到图谱/匹配的可运行链路", "代码、启动脚本、健康检查、主流程", "已支持"],
            ["A-02", "演示快照 546 条岗位", "冻结快照与前端统计口径", "已支持"],
            ["A-03", "156 岗位族、1130 图谱关系", "图谱摘要、接口与冻结版本", "已支持"],
            ["A-04", "接入 4 个官方招聘渠道", "来源注册表与采集清单", "已支持"],
            ["A-05", "确定性规则链路具备稳定性", "165 条确定性回归", "已支持"],
            ["A-06", "技能抽取具备初步有效性", "24 条 holdout，F1=0.8125", "有限支持"],
            ["A-07", "岗位分类达到可部署水平", "同 holdout 准确率 0.6667", "不支持"],
            ["A-08", "当前混合检索优于基线", "正式指标为空，待双人标注", "待验证【未完成】"],
            ["A-09", "岗位技能可做历史演化分析", "月度聚合、版本差异与趋势接口", "已支持"],
            ["A-10", "生产级 RAG 工程闭环已经完成", "多阶段召回、RRF、引用、阻断、审计与索引生命周期", "支持工程实现；正式效果数值待测"],
            ["A-11", "匹配结果具备证据回查能力", "命中/缺失技能、来源标识、规则分", "有限支持"],
            ["A-12", "扫描件 OCR 已生产可用", "当前仅文本型 PDF/DOCX 主路径", "不支持【未完成】"],
        ],
    )

    # ========== Appendix B ==========
    add_heading_cn(doc, "附录B 核心指标定义", 1)
    add_heading_cn(doc, "B.1 数据与图谱指标", 2)
    add_table(
        doc,
        ["指标", "定义", "注意事项"],
        [
            ["有效岗位数", "通过去重与质量门禁并进入指定快照的岗位数", "不与历史累计 ETL 规模相加"],
            ["去重率", "重复归并记录数 / 原始输入记录数", "需说明主键与近重复策略"],
            ["Schema 完整率", "关键字段非空项占比", "覆盖率不是抽取准确率"],
            ["高质量记录占比", "质量等级 A/B 记录占比", "阈值和扣分规则应版本化"],
            ["图谱节点/关系数", "指定版本去重节点与有效边数", "必须绑定快照版本"],
            ["来源可追溯率", "可回查 source_id/url/时间的事实占比", "无有效 URL 应降级或拦截"],
        ],
    )
    add_heading_cn(doc, "B.2 抽取、分类与匹配指标", 2)
    add_para(
        doc,
        "技能抽取使用 Precision、Recall 与 F1。岗位分类准确率为分类正确样本数除以分类样本总数。匹配评分用于排序和差距诊断，不直接等同于录用概率；在校准完成前，报告中应把总分称为“匹配分”或“适配度”。",
    )
    add_heading_cn(doc, "B.3 检索与 RAG 指标", 2)
    add_para(
        doc,
        "检索侧至少报告 Precision@10、Recall@10、F1@10、MRR@10、nDCG@10；RAG 侧至少报告 Context Relevance、Faithfulness、Citation Coverage 与 Abstention Accuracy。当前 546 条冻结快照评测的正式指标保持为空。",
    )
    add_incomplete(doc, "正式检索/RAG 指标待双人标注、仲裁与重跑后填写。")
    add_heading_cn(doc, "B.4 系统质量指标", 2)
    add_para(
        doc,
        "系统性能至少报告 P50/P95 响应时间、吞吐量、错误率、超时率和资源占用；并发测试需注明硬件、数据版本、持续时间与并发模型。兼容性报告应覆盖主流浏览器与常见分辨率。",
    )
    add_incomplete(doc, "正式压测数值待测，正文不填未经实测的承诺值。")

    # ========== Appendix C ==========
    add_heading_cn(doc, "附录C 技术组件审查与成熟度", 1)
    add_para(
        doc,
        "成熟度采用五级定义：M0 概念；M1 原型；M2 可演示；M3 工程可用；M4 经规模化与生产验证。等级只描述当前仓库证据。",
        first_line=False,
    )
    add_table(
        doc,
        ["组件", "成熟度", "关键缺口"],
        [
            ["React 前端", "M3", "持续补充端到端与无障碍回归"],
            ["FastAPI 业务服务", "M3", "生产配置、限流和观测"],
            ["Java 分析引擎", "M2-M3", "统一错误码、契约测试和容量基线"],
            ["MySQL / ES / Neo4j", "M3", "备份恢复、索引版本与图谱抽检"],
            ["Milvus", "M2-M3", "嵌入模型、召回效果和容量"],
            ["多源采集与 ETL", "M3", "来源合规记录和失败重放"],
            ["新岗位发现", "M1-M2", "聚类/增长检测与人工评测【未完成】"],
            ["简历解析", "M2", "扫描件 OCR 与困难样本【未完成】"],
            ["可解释匹配", "M2-M3", "评分校准、解释正确性与公平性【未完成】"],
            ["证据 RAG 检索", "已实现", "工程链路完成；正式标注与端到端效果评测待完成"],
            ["生产级 RAG", "已实现", "完整编排已完成；正式双人标注评测待完成"],
            ["JWT 认证", "M3", "必须替换开发密钥并补密钥轮换"],
            ["评测体系", "M2", "正式 qrels、双人标注与统计检验【未完成】"],
        ],
    )
    add_para(
        doc,
        "综合判断：TalentMatch 已形成可演示且局部工程可用的全链路系统，强项在于数据治理、图谱组织、规则匹配和证据边界意识；当前不宜宣称生产级算法领先。下一阶段应优先完成评分校准、RAG 正式双人评测、扫描件解析和隐私合规审查。",
    )

    # Closing note
    add_heading_cn(doc, "初版说明（给修订同学）", 1)
    add_bullets(
        doc,
        [
            "红色【未完成】表示证据不足或工程未闭合，下一轮优先补：双人标注、检索正式指标、OCR、压测、学习路径持久化、隐私合规。",
            "演示数字统一用 546/156/1130/4 渠道；不要与历史 5 万级 ETL 快照混写。",
            "背景政策已挂中国政府网原文链接，引用时保留文号与 URL。",
            "第 1.1.1 国内文献清单、截图与架构图建议在下一版插入。",
        ],
    )

    doc.save(OUT)
    print(f"Wrote {OUT}")


if __name__ == "__main__":
    build()
