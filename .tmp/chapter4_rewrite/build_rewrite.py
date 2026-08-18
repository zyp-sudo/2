from pathlib import Path
import importlib.util

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt


ROOT = Path(r"D:\2")
SOURCE = ROOT / "TalentMatch_项目说明书_竞赛初版.docx"
OUTPUT = ROOT / "TalentMatch_项目说明书_第四章起重写版.docx"
FIGURE = ROOT / ".tmp" / "TalentMatch_项目功能全景图_黑白_预览.png"
BUILDER = ROOT / ".tmp" / "build_competition_doc_v1.py"


spec = importlib.util.spec_from_file_location("tm_builder", BUILDER)
b = importlib.util.module_from_spec(spec)
spec.loader.exec_module(b)


def replace_paragraph_text_preserving_first_run(paragraph, text):
    if paragraph.runs:
        paragraph.runs[0].text = text
        for run in paragraph.runs[1:]:
            run.text = ""
    else:
        run = paragraph.add_run(text)
        b.set_run_font(run, 12)


def rewrite_cover_and_toc(doc):
    for paragraph in doc.paragraphs:
        value = paragraph.text.strip()
        if value == "项目说明书（竞赛初版）":
            replace_paragraph_text_preserving_first_run(paragraph, "项目说明书（第四章起重写版）")
        elif value.startswith("文档版本：V0.1"):
            replace_paragraph_text_preserving_first_run(
                paragraph,
                "文档版本：V0.2（第四章起按当前项目功能重新编写）",
            )

    paragraphs = doc.paragraphs
    toc_start = next(p for p in paragraphs if p.text.strip() == "4 功能介绍")
    toc_end = next(
        p
        for p in paragraphs
        if p.text.strip() == "附录C 技术组件审查与成熟度"
        and paragraphs.index(p) < paragraphs.index(next(x for x in paragraphs if x.text.strip() == "1 项目背景" and paragraphs.index(x) > 133))
    )
    entries = [
        "4 功能设计与实现",
        "\u20034.1 功能总体概述",
        "\u20034.2 数据采集与治理",
        "\u2003\u20034.2.1 多源岗位接入",
        "\u2003\u20034.2.2 去重、质量门禁与稳定实体 ID",
        "\u2003\u20034.2.3 来源、版本与删除同步",
        "\u20034.3 岗位知识组织",
        "\u2003\u20034.3.1 岗位族、技能词表与能力图谱",
        "\u2003\u20034.3.2 全景图谱与关系回查",
        "\u2003\u20034.3.3 新岗位候选与定义辅助",
        "\u20034.4 分析与趋势洞察",
        "\u2003\u20034.4.1 历史版本对比",
        "\u2003\u20034.4.2 趋势基线与漂移信号",
        "\u20034.5 人才评估与解释",
        "\u2003\u20034.5.1 简历解析",
        "\u2003\u20034.5.2 多维匹配与候选人比较",
        "\u2003\u20034.5.3 证据回查、差距解释与学习建议",
        "\u20034.6 招聘协同与人工审核",
        "\u20034.7 统一数据、检索与可信生成底座",
        "\u2003\u20034.7.1 四类数据库各司其职",
        "\u2003\u20034.7.2 知识库管理与混合召回",
        "\u2003\u20034.7.3 证据约束的 RAG",
        "5 项目优势与创新",
        "\u20035.1 从数据到业务行动的完整闭环",
        "\u20035.2 专业引擎各司其职",
        "\u20035.3 可解释匹配而非黑箱打分",
        "\u20035.4 可信 RAG 与人机边界",
        "\u20035.5 与常见方案的差异",
        "\u20035.6 适用边界与合规原则",
        "6 测试与评估",
        "\u20036.1 评估原则",
        "\u20036.2 业务主路径测试",
        "\u20036.3 数据与多存储一致性测试",
        "\u20036.4 检索与 RAG 评测",
        "\u20036.5 匹配、趋势与界面评估",
        "\u20036.6 当前已验证与待补项目",
        "7 总结与展望",
        "\u20037.1 项目总结",
        "\u20037.2 项目价值",
        "\u20037.3 下一阶段重点",
        "参考文献",
        "附录A 主张与证据对照",
        "附录B 核心指标定义",
        "附录C 技术组件与成熟度",
    ]
    for text in entries:
        paragraph = toc_start.insert_paragraph_before(text)
        paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
        paragraph.paragraph_format.space_after = Pt(0)
        paragraph.paragraph_format.line_spacing = 1.0
        for run in paragraph.runs:
            b.set_run_font(run, 10.5)

    body = doc._body._element
    removing = False
    for child in list(body):
        if child is toc_start._p:
            removing = True
        if removing:
            body.remove(child)
        if child is toc_end._p:
            break


def remove_from_chapter_four(doc):
    matches = [p for p in doc.paragraphs if p.text.strip() in {"4 功能介绍", "4 功能设计与实现"}]
    if not matches:
        raise RuntimeError("未找到第四章起始标题")
    start = matches[-1]._p
    body = doc._body._element
    deleting = False
    for child in list(body):
        if child is start:
            deleting = True
        if deleting and child.tag.endswith("sectPr"):
            continue
        if deleting:
            body.remove(child)


def add_chapter_four(doc):
    b.add_heading_cn(doc, "4 功能设计与实现", 1)
    b.add_heading_cn(doc, "4.1 功能总体概述", 2)
    b.add_para(
        doc,
        "TalentMatch 不是把若干工具简单堆在一起，而是把岗位数据、岗位知识、趋势分析、人才评估和招聘协同串成一条完整业务链。使用者可以从一个真实岗位出发，查看它需要哪些技能、这些技能如何变化、候选人已经具备什么、还缺什么，并把分析结果继续带入面试和后续决策。五个环节共享岗位族、技能词表、来源字段和稳定实体 ID，因此不同页面看到的是同一套事实，不会因为功能切换而改变统计口径。",
    )
    b.add_figure(doc, FIGURE, "图4-1 TalentMatch 项目功能全景图", 16.0)
    b.add_para(
        doc,
        "图4-1 可以从左向右阅读：系统先把分散的招聘信息整理成可追溯的数据，再形成岗位—技能—能力知识网络，随后开展历史变化分析和人才匹配，最后进入面试、审核与反馈。业务反馈还会反向帮助词表、规则和知识图谱持续修订。",
    )
    b.add_table(
        doc,
        ["功能环节", "用户看到什么", "后台关键能力", "直接价值"],
        [
            ["数据采集与治理", "来源清楚、字段统一的岗位", "多源适配、统一 Schema、去重、质量门禁、版本管理", "先保证数据可信，再开展分析"],
            ["岗位知识组织", "岗位、技能和能力之间的关系", "知识图谱、岗位族、技能词表、实体对齐", "把零散文本变成可查询的知识"],
            ["分析与趋势洞察", "技能变化、岗位演化和异常信号", "历史版本对比、基线预测、分布漂移检测", "帮助用户更早发现变化"],
            ["人才评估与解释", "匹配分、命中项、差距和证据", "简历解析、多维评分、混合检索、证据回查", "知道为什么匹配，而不只看到一个分数"],
            ["招聘协同与审核", "面试安排、关注项、反馈和结论", "任务流转、低置信拦截、人工复核、审计日志", "让分析结果真正进入招聘流程"],
        ],
    )

    b.add_heading_cn(doc, "4.2 数据采集与治理", 2)
    b.add_heading_cn(doc, "4.2.1 多源岗位接入", 3)
    b.add_para(
        doc,
        "系统当前接入美团、腾讯、华为、百度 4 个官方招聘渠道，展示快照包含 546 条在招岗位。不同网站的字段名称和页面结构并不一致，因此 TalentMatch 为每个来源设置独立适配器，再转换为统一的岗位 Schema。对普通用户来说，这意味着不同公司的岗位可以放在同一个页面中浏览和比较；对系统来说，则意味着后续分析不必反复处理格式差异。",
    )
    b.add_heading_cn(doc, "4.2.2 去重、质量门禁与稳定实体 ID", 3)
    b.add_para(
        doc,
        "同一岗位可能被重复发布，也可能在不同时间更新。系统综合来源标识、外部岗位编号、规范化链接、标题、地点和文本特征进行去重归并，并通过必填字段、文本完整性和异常规则执行质量门禁。每个通过门禁的岗位、技能和候选人都获得稳定实体 ID，MySQL、Elasticsearch、Neo4j 和 Milvus 以该 ID 关联同一个对象，避免出现“搜索到的是一个岗位、图谱展示的却是另一个岗位”的情况。",
    )
    b.add_heading_cn(doc, "4.2.3 来源、版本与删除同步", 3)
    b.add_para(
        doc,
        "系统保存 source_id、原始链接、采集时间、快照版本和内容哈希等溯源信息。岗位发生变化时生成新版本，而不是直接覆盖旧事实；岗位删除或失效时，结构化记录、全文索引、图谱关系和向量索引按照同一实体 ID 同步处理。这样既能回看历史，也能减少旧数据继续参与检索的风险。",
    )

    b.add_heading_cn(doc, "4.3 岗位知识组织", 2)
    b.add_heading_cn(doc, "4.3.1 岗位族、技能词表与能力图谱", 3)
    b.add_para(
        doc,
        "TalentMatch 将岗位文本中的名称、技能和能力要求映射到统一词表，并按岗位族进行归类。当前展示口径包含 156 个标准岗位族和 1130 条图谱关系。Neo4j 用来保存“岗位需要技能”“技能属于能力领域”“岗位之间存在演化或相似关系”等结构，使用户不必在长篇岗位描述中逐条寻找联系。",
    )
    b.add_heading_cn(doc, "4.3.2 全景图谱与关系回查", 3)
    b.add_para(
        doc,
        "全景图谱支持按岗位、技能或能力进行查找和展开。用户点击一个节点，可以继续查看它与哪些岗位或技能相连，并回到原始岗位证据。图谱不是为了展示复杂连线，而是承担关系查询、检索扩展和解释支撑：当一个技能存在别名、上下位概念或相关能力时，系统可以利用图谱补充候选结果，同时保留关系来源。",
    )
    b.add_heading_cn(doc, "4.3.3 新岗位候选与定义辅助", 3)
    b.add_para(
        doc,
        "系统会根据新名称、技能组合变化、出现频率和增长信号形成“新岗位候选”，并给出岗位定义草案和关联证据。这里的关键词是“候选”和“辅助”：系统可以帮助研究人员发现值得关注的现象，但不会仅凭一次聚类或一次文本生成就宣布出现了新职业。最终定义仍需人工复核、来源核验和业务确认。",
    )

    b.add_heading_cn(doc, "4.4 分析与趋势洞察", 2)
    b.add_heading_cn(doc, "4.4.1 历史版本对比", 3)
    b.add_para(
        doc,
        "系统按时间保存岗位和技能快照，可以比较同一岗位族在不同月份的技能要求、职责表述和岗位数量。用户看到的不只是“现在需要什么”，还可以看到“哪些要求正在增加、减少或被替换”。所有变化都绑定数据版本和样本范围，避免把不同批次的数据直接混在一起。",
    )
    b.add_heading_cn(doc, "4.4.2 趋势基线与漂移信号", 3)
    b.add_para(
        doc,
        "在历史样本足够时，系统提供 3—6 个月的基线预测、预测区间和技能分布漂移检测。预测区间用于表达不确定性，漂移检测用于提示“数据结构可能发生了变化”。这些结果是决策线索，不是对未来的保证；当前历史跨度和样本覆盖仍有限，独立时间回测尚待补充，因此页面应同时展示样本量、时间范围和置信信息。",
    )

    b.add_heading_cn(doc, "4.5 人才评估与解释", 2)
    b.add_heading_cn(doc, "4.5.1 简历解析", 3)
    b.add_para(
        doc,
        "用户可以上传文本型 PDF、DOCX，或直接粘贴简历内容。系统抽取教育、经历、项目和技能等要素，并保留原文位置，便于核对。当前主路径适合可复制文本的文档；扫描件 OCR、复杂表格和极端版式仍属于需要继续完善的场景，系统不会把无法可靠解析的内容伪装成确定事实。",
    )
    b.add_heading_cn(doc, "4.5.2 多维匹配与候选人比较", 3)
    b.add_para(
        doc,
        "匹配结果由技能覆盖、经验相关性、教育与资格、项目证据等多个维度共同组成。规则分用于保持计算稳定和便于审计，语义检索用于发现措辞不同但含义相近的内容，知识图谱用于补充别名和关系。候选人比较页使用同一评分口径展示多个候选人的优势和差距，但匹配分只是辅助排序，不等同于录用概率。",
    )
    b.add_heading_cn(doc, "4.5.3 证据回查、差距解释与学习建议", 3)
    b.add_para(
        doc,
        "每个关键结论尽量回到岗位原文、简历片段或图谱关系。系统不仅列出“已匹配技能”，还区分明确缺失、证据不足和低置信推断，并据此给出分阶段学习建议。学习建议帮助用户确定先补基础、再做项目、最后验证能力的顺序；长期学习进度持久化和效果闭环仍需继续建设。",
    )

    b.add_heading_cn(doc, "4.6 招聘协同与人工审核", 2)
    b.add_para(
        doc,
        "评估结果可以进入招聘协同流程，形成候选人档案、特别关注项、面试安排、负责人、面试反馈和最终结论。对于证据不足、来源缺失或模型置信度较低的内容，系统执行低置信拦截或明确降级，要求人工复核后再继续使用。关键操作写入 Audit Log，使团队能够追踪“谁在什么时间依据什么证据做了什么决定”。",
    )

    b.add_heading_cn(doc, "4.7 统一数据、检索与可信生成底座", 2)
    b.add_heading_cn(doc, "4.7.1 四类数据库各司其职", 3)
    b.add_para(
        doc,
        "MySQL 保存用户、岗位、评估和会话等业务事实；Elasticsearch 负责岗位文本和证据材料的 BM25 全文检索、过滤与聚合；Neo4j 保存岗位—技能—能力关系并支持关系回查；Milvus 保存 Embedding 向量，负责人才和岗位材料的语义相似检索。四类存储不互相替代，而是通过稳定实体 ID 汇合，从而同时获得精确过滤、语义理解、关系推理和业务一致性。",
    )
    b.add_heading_cn(doc, "4.7.2 知识库管理与混合召回", 3)
    b.add_para(
        doc,
        "岗位文档进入知识库后，依次完成文档切分、元数据补齐、来源登记、版本记录和向量化。查询时，Elasticsearch 找到关键词和条件精确命中的材料，Milvus 找到意思相近的内容，Neo4j 根据技能关系补充可解释的关联项，再通过 RRF（Reciprocal Rank Fusion，倒数排名融合）合并结果。索引支持重建、版本切换和删除同步，单个引擎不可用时会明确降级，而不是悄悄给出看似完整的结果。",
    )
    b.add_heading_cn(doc, "4.7.3 证据约束的 RAG", 3)
    b.add_para(
        doc,
        "RAG（Retrieval-Augmented Generation，检索增强生成）的作用，是先寻找可靠材料，再让生成模型组织语言。TalentMatch 的链路包含混合召回、重排、Citation 引用绑定、置信阈值、Abstention 拒答和 Audit Log 审计；找不到足够证据时，系统返回“证据不足”或转人工，而不是让模型自由补全。DeepSeek 等兼容 API 只用于把结构化事实表达得更自然，不单独决定匹配分、岗位事实或录用结论。",
    )


def add_chapter_five(doc):
    doc.add_page_break()
    b.add_heading_cn(doc, "5 项目优势与创新", 1)
    b.add_heading_cn(doc, "5.1 从数据到业务行动的完整闭环", 2)
    b.add_para(
        doc,
        "许多系统只完成岗位搜索、简历解析或分数计算中的一个环节。TalentMatch 的优势在于把数据治理、知识组织、趋势分析、可解释匹配和招聘协同连在一起：前一环节产生的事实可以被后一环节直接使用，面试和审核产生的反馈又可以推动词表、规则和图谱修订。这样形成的是可持续运行的业务闭环，而不是一次性的演示结果。",
    )
    b.add_heading_cn(doc, "5.2 专业引擎各司其职", 2)
    b.add_para(
        doc,
        "项目没有要求一个数据库同时解决所有问题，而是让 MySQL、Elasticsearch、Neo4j 和 Milvus 分别处理最擅长的任务，再用统一 Schema 和稳定实体 ID 对齐。用户不需要理解数据库细节，也能获得更准确的筛选、更灵活的语义搜索、更直观的关系解释和更稳定的数据管理。",
    )
    b.add_heading_cn(doc, "5.3 可解释匹配而非黑箱打分", 2)
    b.add_para(
        doc,
        "系统把最终匹配拆成多个维度，并显示命中技能、缺失项、证据片段、来源和规则分。用户既能看到结论，也能检查结论从哪里来；当系统不确定时，还会标注证据不足或要求人工复核。这种设计更适合招聘这一类需要沟通、复核和承担责任的场景。",
    )
    b.add_heading_cn(doc, "5.4 可信 RAG 与人机边界", 2)
    b.add_para(
        doc,
        "项目将生成模型放在“事实表达助手”的位置，而不是让它成为事实来源。检索、引用、置信阈值、拒答、审计和人工审核共同构成可信 RAG。它带来的优势不是让系统说得更多，而是在证据充分时说清楚、证据不足时停下来，使输出更容易核验和追责。",
    )
    b.add_heading_cn(doc, "5.5 与常见方案的差异", 2)
    b.add_table(
        doc,
        ["比较维度", "常见关键词方案", "TalentMatch"],
        [
            ["数据基础", "来源和版本容易混杂", "统一 Schema、来源追踪、版本与质量门禁"],
            ["检索方式", "依赖关键词是否完全一致", "BM25 全文检索、向量语义检索和图谱扩展协同"],
            ["匹配结果", "通常只给排序或总分", "展示多维得分、命中、差距和原始证据"],
            ["动态分析", "以当前岗位列表为主", "支持历史版本对比、趋势基线和漂移提示"],
            ["生成内容", "模型可能脱离材料自由回答", "Citation、置信阈值、拒答与人工审核约束"],
            ["业务衔接", "分析结束后仍需线下整理", "结果可继续进入面试、反馈和审核流程"],
        ],
    )
    b.add_heading_cn(doc, "5.6 适用边界与合规原则", 2)
    b.add_para(
        doc,
        "TalentMatch 是岗位研究和人岗决策辅助系统，不替代招聘人员的最终判断。趋势结果是历史样本内的参考，新岗位结果是待复核候选，匹配分不是录用概率。系统应遵循最少必要的数据使用原则，对简历等敏感材料实施权限控制、保留期限和删除同步，并持续检查规则或数据是否对特定群体产生不合理影响。",
    )


def add_chapter_six(doc):
    doc.add_page_break()
    b.add_heading_cn(doc, "6 测试与评估", 1)
    b.add_heading_cn(doc, "6.1 评估原则", 2)
    b.add_para(
        doc,
        "项目把“功能能运行”“算法有初步效果”和“达到正式生产指标”分开报告。自动化回归用于确认接口、规则和索引生命周期没有被改坏；小样本诊断用于发现算法弱点；只有冻结数据集、完成双人标注与仲裁并公开指标定义后，结果才可称为正式效果评测。这样的口径可以避免把测试通过数量误写成算法准确率。",
    )
    b.add_heading_cn(doc, "6.2 业务主路径测试", 2)
    b.add_para(
        doc,
        "主路径测试覆盖登录认证、岗位浏览、条件筛选、岗位详情、能力图谱、文本型简历上传、解析结果确认、人岗匹配、候选人比较、关注项、面试安排和反馈记录。测试不仅检查页面能否打开，还检查同一岗位在列表、详情、图谱和评估页面中的实体 ID、来源和版本是否一致。",
    )
    b.add_heading_cn(doc, "6.3 数据与多存储一致性测试", 2)
    b.add_para(
        doc,
        "数据测试包括 Schema 必填项、去重归并、来源可追溯、图谱节点唯一性、向量元数据完整性、索引重建和删除同步。一个岗位被更新或删除后，需要检查 MySQL、Elasticsearch、Neo4j 和 Milvus 是否对同一实体作出一致处理；这类测试直接关系到用户能否看到正确、及时且可解释的结果。",
    )
    b.add_heading_cn(doc, "6.4 检索与 RAG 评测", 2)
    b.add_para(
        doc,
        "岗位文档 RAG 已具备文档切分、Embedding、Elasticsearch 与 Milvus 多路召回、Neo4j 关系回查、RRF 融合、Citation、低置信拒答、Audit Log、索引重建和删除同步等工程链路。近期与该链路直接相关的 57 项自动化测试已通过。完整后端回归中仍有 3 项既有失败，分别涉及管理员邮箱提示文案和 /api/real-jobs 的认证预期，不应把相关 57 项通过误写为全系统全部通过。",
    )
    b.add_para(
        doc,
        "正式检索评测将使用冻结的 qrels（查询—相关文档标注）计算 Recall@K、Precision@K、MRR@K、nDCG@K 和 Hit Rate，并报告 P50/P95 延迟；生成侧评估 Citation Coverage、Citation Validity、答案与证据一致性、无证据发布率和正确拒答率。只有 gold_standard=true、adjudicated=true、至少两名标注者并满足最低样本量的记录，才进入正式汇总。当前自动化用例主要证明工程链路稳定，不能替代真实用户问题上的效果结论。",
    )
    b.add_heading_cn(doc, "6.5 匹配、趋势与界面评估", 2)
    b.add_para(
        doc,
        "现有 24 条 holdout 小样本中，技能抽取 F1 为 0.8125，岗位分类准确率为 0.6667。由于样本量较小且缺少双人独立标注，这组数字只用于诊断，不用于宣称算法领先。趋势模块已实现基线预测、预测区间和技能分布漂移检测，但还需在更长时间跨度上完成独立回测。界面应在 390、1024 和 1440 像素宽度下检查主流程，并补充键盘操作、对比度和错误提示测试。",
    )
    b.add_heading_cn(doc, "6.6 当前已验证与待补项目", 2)
    b.add_table(
        doc,
        ["对象", "当前状态", "下一步"],
        [
            ["业务主路径", "主要页面和流程可运行", "补充端到端、异常路径与权限回归"],
            ["多存储检索", "混合召回、融合、引用和索引生命周期已实现", "建立正式 qrels，完成双人标注和效果统计"],
            ["简历解析", "文本型 PDF、DOCX 和粘贴文本可用", "补充扫描件 OCR、复杂版式和困难样本"],
            ["匹配算法", "具备规则分、语义证据和差距解释", "扩大标注集，开展校准、公平性和解释正确性评估"],
            ["趋势分析", "历史对比、基线预测、区间和漂移检测可用", "扩大历史数据并完成独立时间回测"],
            ["系统性能", "具备容器化运行和基础健康检查", "完成规定硬件条件下的并发、容量、备份恢复测试"],
        ],
    )


def add_chapter_seven(doc):
    doc.add_page_break()
    b.add_heading_cn(doc, "7 总结与展望", 1)
    b.add_heading_cn(doc, "7.1 项目总结", 2)
    b.add_para(
        doc,
        "TalentMatch 已形成从岗位数据采集、治理和知识组织，到趋势分析、人才匹配、证据解释和招聘协同的完整主路径。系统用统一 Schema、岗位族、技能词表、来源字段和稳定实体 ID 保持跨页面一致性，并通过 MySQL、Elasticsearch、Neo4j、Milvus 的分工协作兼顾业务事实、全文搜索、关系查询和语义检索。",
    )
    b.add_heading_cn(doc, "7.2 项目价值", 2)
    b.add_para(
        doc,
        "对求职者，系统把岗位要求转化为可以理解和行动的能力差距；对招聘人员，系统提供可回查的候选人比较、关注项和协同记录；对岗位研究人员，系统提供有来源、有版本的技能变化和岗位演化线索。项目最重要的价值不是自动替人作决定，而是让数据更一致、分析更透明、协作更顺畅。",
    )
    b.add_heading_cn(doc, "7.3 下一阶段重点", 2)
    b.add_para(
        doc,
        "下一阶段将优先完成四项工作。第一，冻结正式评测集，完成双人标注、仲裁、匹配分校准和 RAG 效果评测；第二，完善扫描件 OCR、简历权限、保留期限和删除证明；第三，扩大历史数据覆盖，对趋势预测开展独立时间回测；第四，完成并发性能、容量、备份恢复和故障降级验证。工程建设与效果评测将分别报告，使每项能力都能被复现、核验和持续改进。",
    )


def add_references_and_appendices(doc):
    doc.add_page_break()
    b.add_heading_cn(doc, "参考文献", 1)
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
        "[10] FastAPI Documentation[EB/OL]. https://fastapi.tiangolo.com/.",
        "[11] Neo4j Documentation[EB/OL]. https://neo4j.com/docs/.",
        "[12] Elasticsearch Reference[EB/OL]. https://www.elastic.co/guide/en/elasticsearch/reference/.",
        "[13] Milvus Documentation[EB/OL]. https://milvus.io/docs/.",
        "[14] Docker Compose Documentation[EB/OL]. https://docs.docker.com/compose/.",
    ]
    for ref in refs:
        b.add_para(doc, ref, first_line=False, space_after=4)

    doc.add_page_break()
    b.add_heading_cn(doc, "附录A 主张与证据对照", 1)
    b.add_para(doc, "本附录将关键主张分为已支持、有限支持和待验证，避免把工程实现、自动化测试和正式效果评测混为一谈。", first_line=False)
    b.add_table(
        doc,
        ["编号", "主张", "证据或边界", "状态"],
        [
            ["A-01", "形成多源到图谱、匹配和协同的主路径", "代码、接口、页面与健康检查", "已支持"],
            ["A-02", "展示快照包含 546 条岗位、156 个岗位族、1130 条关系和 4 个渠道", "冻结快照与统一展示口径", "已支持"],
            ["A-03", "岗位文档 RAG 工程链路完整", "多路召回、RRF、引用、阻断、审计、重建与删除同步", "已支持"],
            ["A-04", "RAG 在真实问题上的效果达到生产目标", "正式 qrels、双人标注和统计结果尚待完成", "待验证"],
            ["A-05", "匹配结果可以回查命中、缺失和来源", "规则分、简历片段、岗位证据和图谱关系", "有限支持"],
            ["A-06", "趋势模块提供基线预测和漂移提示", "已有实现；长周期独立回测待补", "有限支持"],
            ["A-07", "扫描件简历可稳定解析", "当前主路径为文本型 PDF、DOCX 和粘贴文本", "待完善"],
        ],
    )

    doc.add_page_break()
    b.add_heading_cn(doc, "附录B 核心指标定义", 1)
    b.add_table(
        doc,
        ["指标类别", "主要指标", "解释"],
        [
            ["数据质量", "完整率、去重率、来源可追溯率", "衡量数据是否完整、重复和可回查"],
            ["抽取与分类", "Precision、Recall、F1、Accuracy", "衡量系统找到的信息是否正确、是否遗漏"],
            ["检索", "Recall@K、Precision@K、MRR@K、nDCG@K、Hit Rate", "衡量相关证据能否进入前 K 条并排在前面"],
            ["生成与引用", "Citation Coverage、Citation Validity、正确拒答率", "衡量答案是否有证据、引用是否有效、无证据时能否停下"],
            ["系统质量", "P50/P95 延迟、吞吐量、错误率、恢复时间", "衡量系统在实际负载和故障下是否稳定"],
        ],
    )

    doc.add_page_break()
    b.add_heading_cn(doc, "附录C 技术组件与成熟度", 1)
    b.add_table(
        doc,
        ["组件", "当前职责", "当前判断", "主要待补"],
        [
            ["React / TypeScript / Vite / Express", "页面、交互、文件入口、API 代理", "主路径已实现", "端到端与无障碍回归"],
            ["Python / FastAPI / SQLAlchemy", "认证、业务 API 与编排", "主路径已实现", "生产配置、限流和观测"],
            ["JDK 21 HTTP 服务", "规则匹配、图谱与演化分析", "主路径已实现", "契约测试与容量基线"],
            ["MySQL 8.4", "用户、岗位、评估和会话", "已实现", "备份恢复与数据保留策略"],
            ["Elasticsearch 8.13.4", "岗位全文检索、过滤与聚合", "已实现", "正式检索效果与容量测试"],
            ["Neo4j 5.26 Community", "岗位—技能—能力关系", "已实现", "关系抽检和版本治理"],
            ["Milvus 2.6.19", "人才与岗位材料的向量存储和语义检索", "基础能力已实现", "嵌入模型评测与规模验证"],
            ["可信 RAG", "混合召回、引用、拒答、审计和索引生命周期", "工程链路已实现", "正式双人标注与端到端效果评测"],
            ["生成模型兼容 API", "基于结构化事实进行文本增强", "可配置、非核心必需", "提示词回归、成本与安全治理"],
        ],
    )
    b.add_para(
        doc,
        "综合判断：TalentMatch 已形成可演示且部分达到工程可用水平的全链路系统，突出优势是统一数据口径、专业检索引擎协同、图谱化知识组织和证据约束的可解释决策。当前应重点补充正式效果评测、评分校准、扫描件解析、隐私治理和规模化验证，而不宜使用未经独立评测的“行业领先”或“生产准确率”表述。",
    )


def improve_table_pagination(doc):
    for table in doc.tables:
        header_properties = table.rows[0]._tr.get_or_add_trPr()
        if header_properties.find(qn("w:tblHeader")) is None:
            header_properties.append(OxmlElement("w:tblHeader"))
        for row in table.rows:
            row_properties = row._tr.get_or_add_trPr()
            if row_properties.find(qn("w:cantSplit")) is None:
                row_properties.append(OxmlElement("w:cantSplit"))


def build():
    if not SOURCE.exists():
        raise FileNotFoundError(SOURCE)
    if not FIGURE.exists():
        raise FileNotFoundError(FIGURE)
    doc = Document(SOURCE)
    rewrite_cover_and_toc(doc)
    remove_from_chapter_four(doc)
    doc.add_page_break()
    add_chapter_four(doc)
    add_chapter_five(doc)
    add_chapter_six(doc)
    add_chapter_seven(doc)
    add_references_and_appendices(doc)
    improve_table_pagination(doc)
    doc.save(OUTPUT)
    print(f"Wrote {OUTPUT}")


if __name__ == "__main__":
    build()
