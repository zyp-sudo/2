from __future__ import annotations

import copy
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt
from docx.text.paragraph import Paragraph


ROOT = Path(__file__).resolve().parents[1]
SOURCE = Path(r"C:\Users\34254\Desktop\TalentMatch2.docx")
OUTPUT = ROOT / "TalentMatch2_第六章测试完善版.docx"
EVIDENCE = ROOT / "outputs" / "chapter6-test-evidence"


REPLACEMENTS = {
    "测试目的是验证注册、登录、令牌保存、受保护接口访问和退出，并检查错误密码、重复账号、过期或缺失 JWT 等异常分支。现有仓库包含认证路由与安全相关测试，前端交付验收也覆盖主导航可用性，可记为“基础流程已测”。":
        "本轮全量后端回归覆盖注册、登录、退出、密码重置、令牌校验、管理员权限及受保护接口边界。首轮测试发现 /api/real-jobs 未挂载登录依赖，修复后未授权访问返回 401 的两组断言均通过；邮箱后台页面的旧版编号断言也已更新为稳定的字段标签与顺序检查。最终全量结果为 1304 项通过、0 项失败、0 个收集错误。",
    "【未完成】生产环境下的令牌刷新、长期会话、暴力破解防护和多角色细粒度权限尚无完整验收证据。":
        "证据边界：本轮为本地自动化回归，没有执行真实邮件投递、多设备长期会话、暴力破解压测和生产令牌刷新验证；这些项目仍需在受控预发布环境单独验收。",
    "从当前 546 条冻结快照中选取不同来源和岗位族样本，依次检查列表字段、详情链接、图谱节点与关系，并核对页面统计口径是否保持为 546 条岗位、156 个岗位族和 1130 条关系。现有 UI 验收确认图谱页面具备响应结构校验、非法边过滤和错误边界。":
        "后端回归覆盖岗位列表、真实岗位、图谱、图谱摘要、检索及权限边界，前端生产构建同时验证相关页面依赖可被完整打包。冻结快照口径仍为 546 条岗位、156 个标准岗位族和 1130 条图谱关系。本轮未重新执行真实浏览器点击链，因此这里证明的是接口与构建门禁通过，不替代端到端可用性验收。",
    "验证文本型 PDF、DOCX 或粘贴文本能够进入解析与匹配链路，并输出目标岗位、命中技能、缺失技能、维度分和证据片段。当前文本主路径和规则匹配具备演示基础，165 条确定性回归可用于防回退。":
        "本轮以 6 类固定夹具验证简历解析链路，覆盖单栏图片、中文图片、双栏图片、扫描 PDF、混合 PDF 和 DOCX 表格。6/6 用例全部通过，期望关键词 Token Recall 为 1.00；解析结果同时检查页数、OCR 页码、版式类型、质量评分和可定位证据。前端 34 项单元测试还覆盖证据偏移、无来源字段过滤、OCR 控制字符清理和表格阅读顺序。",
    "【未完成】扫描件 OCR、空输入分数校准和大规模简历解析准确率仍待测。":
        "证据边界：扫描件 OCR 已具备工程回归证据，空证据得分为 0 的困难样本也已通过；但 6 个固定夹具不能代表真实生产准确率，仍需扩大脱敏真实简历样本并完成双人独立标注与仲裁。",
    "验证匹配结果中的缺口能正确映射到能力维度，并生成与缺口一致的阶段性学习建议。现有规则型差距展示与阶段建议可记为“基础输出可测”。":
        "前端单元测试验证阻塞型前置技能优先排序、基础—实践—验证三阶段路径生成、任务验收证据、复评分变化分类，以及 Microsoft Learn 实时目录不可用时的官方资源降级。相关用例均进入本轮 34/34 通过结果。",
    "【未完成】学习进度持久化、资源有效性、个性化调整和真实学习成效尚无证据。":
        "证据边界：本轮证明规则输出和降级逻辑未回退，不证明真实用户完成率或学习增益；长期进度持久化、资源有效性和个性化调整仍需纵向用户研究。",
    "验证用户能选择岗位族和历史时间窗，查看技能变化、版本差异和来源边界。当前历史聚合和版本查看具备演示与接口验收基础。":
        "后端全量回归覆盖岗位趋势、行业趋势、最小月份门槛、置信区间、稀疏数据拒绝外推和版本差异等确定性场景；这些测试使用受控夹具，用于验证计算和边界逻辑。",
    "【未完成】未来趋势预测模型、预测回测、反馈闭环持久化均未完成。":
        "证据边界：趋势预测已有工程回归，但尚未在真实连续市场数据上完成时间切分回测、漂移监控和前瞻验证，不能把夹具结果表述为市场预测准确率。",
    "验证 4 个官方渠道适配器能按合同输出字段，重复抓取不会重复计入当前快照。当前 546 条冻结快照和适配器合同可支撑静态审计。":
        "全量后端测试包含百度、华为、美团、腾讯适配器的离线夹具、合同字段、异常页面、速率限制、运行清单、原始存储、离线网络阻断和旧脚本等价性检查；最终全部随 1304 项回归通过。冻结快照仍作为静态审计口径。",
    "【未完成】跨周期重复召回率、语义级近重复准确率和来源接口长期稳定性尚无正式实测。":
        "证据边界：离线适配器与确定性去重规则已验证，但跨周期近重复召回率、来源接口长期可用性和真实反爬变化仍需持续监测。",
    "验证原始字段能够稳定映射到统一 Schema，缺陷能触发相应质量标记。现有 165 条确定性回归中包含规则链的防回退证据，但它不是独立数据质量准确率。":
        "全量回归验证统一 Schema、字段同步、存储计数、Elasticsearch 映射与同步失败分支；覆盖率报告显示本轮被纳入统计的 6925 条语句中综合覆盖率为 64.28%，超过 60% 门禁。覆盖率衡量代码执行范围，不等同于字段抽取准确率。",
    "对当前图谱运行结构审计：检查节点标识唯一、关系两端存在、关系类型合法、来源字段非空。当前口径的 156 个岗位族和 1130 条关系可复现。":
        "图谱与岗位全景相关测试检查节点、关系、来源、标准岗位族和接口结构；当前 156 个岗位族、1130 条关系的冻结口径可由现有数据文件复现。本轮测试不依赖外部图库在线实例，主要验证服务层与确定性结构约束。",
    "验证同一岗位族在不同时间窗的技能频次、增减关系和版本差异能够被确定性复算。当前历史聚合属于已实现范围。":
        "同一岗位族的频次、增减关系、版本差异、预测门槛与拒绝外推分支均进入自动化回归，并在最终全量测试中通过。",
    "【未完成】趋势预测、置信区间、概念漂移检测以及来源偏差校正尚无结果。":
        "证据边界：置信区间和稀疏数据门槛已有工程测试；概念漂移监控、来源偏差校正和真实数据前瞻效果仍无正式结论。",
    "统一入口固定查询、候选集、随机种子和 Precision@10、Recall@10、F1@10、MRR@10、nDCG@10 定义。正式通过条件为每个查询具备当前快照内的完整池化标注，至少两名独立标注者完成一致性检查与仲裁。":
        "后端回归已覆盖检索指标计算、冻结清单、qrels 标识审计、失效标注保护和正式就绪门禁；固定查询与候选集可以重复执行 Precision@10、Recall@10、F1@10、MRR@10 和 nDCG@10 计算。正式效果结论仍要求当前快照内的完整池化标注、两名独立标注者、一致性检查与仲裁。",
    "【未完成】旧 qrels 大量失效、仅少量查询可评且只有 1 名标注者；正式 formal_metrics 为空，状态为待双人标注。离线哈希向量不得表述为预训练语义向量。":
        "证据边界：正式 formal_metrics 继续保持为空，状态仍为待双人标注；本轮自动化通过仅说明指标实现与门禁未回退。旧 qrels 和离线哈希向量不得被表述为正式语义检索效果。",
    "验证用户能否从总分定位到岗位要求、简历证据、计分贡献和关键缺口。当前只有规则输出和页面证据链的工程验证，尚无双人可解释性评分。":
        "匹配引擎 12 类困难样本全部通过，覆盖英文子串、同义词、中文及英文否定、学习意向、目标岗位字段、空证据和加分项上限；在相同输入和断言上，朴素关键词基线通过 5/12，配对差异为 7。该结果验证证据过滤和确定性计分规则。",
    "【未完成】正式可解释性双人评分待测。":
        "证据边界：12 条是定向对抗回归，不是独立样本准确率，也不能推导录用效果；正式可解释性仍需双人评分和真实招聘结果校准。",
    "测试应分别评价检索召回、答案忠实度、引用正确性、无证据拒答和人工审核命中率。当前只实现轻量确定性证据检索、来源引用和低置信拦截基础。":
        "后端回归覆盖证据检索、引用绑定、低置信拦截、无证据拒答、审计记录和评测冻结逻辑；相应用例均包含在 1304 项通过结果中。评价口径仍区分检索召回、答案忠实度、引用正确性、拒答准确率和人工审核命中率。",
    "【未完成】生产级 RAG 效果待测，不得报告幻觉率或 RAG 准确率。":
        "证据边界：自动化回归只能证明控制逻辑可执行，生产级 RAG 效果仍待双人标注，不报告未经人工评测的幻觉率或 RAG 准确率。",
    "当前仅有 24 条单标注者 holdout，其中技能抽取 F1=0.8125、岗位分类准确率=0.6667，样本规模小且两项任务各 12 条，只能用于诊断。":
        "本轮工程回归为 6/6 格式夹具通过、关键词 Token Recall=1.00；另有 24 条单标注者 holdout，其中技能抽取 F1=0.8125、岗位分类准确率=0.6667。两种证据口径必须分开：前者验证解析链未回退，后者仅用于小样本诊断。",
    "【未完成】项目经历、教育字段及扫描件 OCR 没有正式准确率，总体状态为待扩样验证。":
        "证据边界：扫描件 OCR 已有固定夹具，但项目经历、教育字段和真实扫描简历仍无正式准确率，总体状态保持为待扩样、双人标注与仲裁。",
    "验证缺口列表是否与岗位必备技能和简历证据的集合差一致。现有规则回归可检查确定性集合运算未退化，但没有独立双人标注的差距诊断指标。":
        "12 类困难样本验证必备技能覆盖、加分项上限、否定及计划表达过滤和缺口集合；全部通过，并由前端单元测试继续锁定模型输出不得覆盖确定性分数与缺口。",
    "【未完成】正式差距诊断指标与分数校准待测。":
        "证据边界：上述为规则回归，正式差距诊断指标与真实录用结果校准仍待足量、合规数据。",
    "验证评估报告是否完整包含目标岗位、版本、解析状态、总分、维度分、依据、缺口、风险和建议。当前评估页面与基础结果输出可用于流程演示。":
        "前端单元测试覆盖报告必需字段、决策免责声明、候选人标识与证据片段脱敏、可读 DOCX、中文字体 PDF 及最多 50 份批量合并；相关测试随 34/34 前端用例通过。",
    "【未完成】批量文档导出、严格版式验收、长期保存一致性和隐私清除尚无完整测试证据。":
        "证据边界：单元测试已覆盖结构、脱敏和批量生成，但仍需在 Word、PDF 阅读器及长期存储环境完成跨软件版式和隐私残留验收。",
    "验证系统在证据充分、证据不足、来源冲突和模型不可用时，能正确选择生成、降级、拦截或待审核。当前 UI 已能展示被拦截主张，轻量证据绑定与低置信拦截具备基础。":
        "本轮后端回归验证证据充分、证据不足、引用缺失、低置信、模型不可用及审核状态分支，前端单元测试验证无来源字段过滤和规则分数锁定。最终自动化结果全部通过。",
    "【未完成】生产级 RAG、自动事实回查、完整审核审计和幻觉率评测仍未完成。":
        "证据边界：生产级 RAG 的真实回答质量、自动事实回查覆盖率、审核人员一致性和幻觉率仍待正式人工评测。",
    "验证岗位检索、图谱查询、简历解析和匹配接口在目标并发下的响应时间、吞吐量、错误率和资源占用。现有证据主要是构建、路由和主流程可运行验证。":
        "本轮质量门禁记录了可复现的本地执行耗时：后端 1304 项 pytest 为 39.36 秒，前端 34 项单元测试为 0.807 秒，TypeScript 检查为 7.307 秒，Vite 构建为 5.888 秒，Node 服务打包为 0.117 秒。这些数字用于证明测试和构建链可完成，不代表接口响应时间或生产吞吐量。",
    "【未完成】没有可支持生产并发的正式压测报告，不报告未经实测的 QPS 或毫秒级承诺。":
        "证据边界：本轮没有执行多用户并发、长稳、资源饱和或故障注入测试，因此不报告 QPS、P95/P99 或生产容量承诺。",
    "现有前端验收记录支持 390/1024/1440 像素视口与构建门禁通过，可记为“指定环境已测”。更多浏览器版本、真实移动设备、屏幕阅读器和完整 WCAG 审计尚未完成。":
        "本轮在 Windows 11、Python 3.12.13 和 Node 24.19.0 环境完成复跑：TypeScript 检查 0 错误，Vite 成功转换 2156 个模块，Node 服务端打包成功。390/1024/1440 像素响应式检查仅有历史验收记录，本轮未重新执行真实浏览器矩阵；更多浏览器版本、移动设备、屏幕阅读器和完整 WCAG 审计仍待补充。",
    "现有测试证据必须分层理解：165 条确定性回归说明固定规则链没有发生回退；24 条单标注者 holdout 上技能抽取 F1=0.8125、岗位分类准确率=0.6667，只能暴露早期风险。项目已形成可运行和可审计的工程基础，但尚不足以支持生产级准确率、方法显著优越或替代人工招聘判断的结论。":
        "现有测试证据必须分层理解：本轮 1304 项后端回归、34 项前端单元测试及 8/8 质量门禁说明工程链路和规则边界未回退；6 类解析夹具、12 类匹配困难样本属于定向回归；24 条单标注者 holdout 上技能抽取 F1=0.8125、岗位分类准确率=0.6667，只能暴露早期风险。项目已形成可运行和可审计的工程基础，但尚不足以支持生产级准确率、方法显著优越或替代人工招聘判断的结论。",
}


def first_run_rpr(paragraph: Paragraph):
    for run in paragraph.runs:
        if run._r.rPr is not None:
            return copy.deepcopy(run._r.rPr)
    return None


def set_text_preserve(paragraph: Paragraph, text: str) -> None:
    rpr = first_run_rpr(paragraph)
    for child in list(paragraph._p):
        if child.tag == qn("w:r") or child.tag in {qn("w:hyperlink"), qn("w:smartTag")}:
            paragraph._p.remove(child)
    run = paragraph.add_run(text)
    if rpr is not None:
        if run._r.rPr is not None:
            run._r.remove(run._r.rPr)
        run._r.insert(0, rpr)


def paragraph_by_text(doc: Document, text: str, *, last: bool = False) -> Paragraph:
    matches = [paragraph for paragraph in doc.paragraphs if paragraph.text.strip() == text]
    if not matches:
        raise RuntimeError(f"Expected at least one paragraph for {text!r}")
    if len(matches) != 1 and not last:
        raise RuntimeError(f"Expected one paragraph for {text!r}, found {len(matches)}")
    return matches[-1] if last else matches[0]


def insert_before(reference: Paragraph, template: Paragraph | None = None) -> Paragraph:
    element = OxmlElement("w:p")
    reference._p.addprevious(element)
    paragraph = Paragraph(element, reference._parent)
    if template is not None and template._p.pPr is not None:
        paragraph._p.insert(0, copy.deepcopy(template._p.pPr))
    return paragraph


def set_keep_with_next(paragraph: Paragraph) -> None:
    ppr = paragraph._p.get_or_add_pPr()
    if ppr.find(qn("w:keepNext")) is None:
        ppr.append(OxmlElement("w:keepNext"))


def clear_keep_with_next(paragraph: Paragraph) -> None:
    ppr = paragraph._p.get_or_add_pPr()
    keep_next = ppr.find(qn("w:keepNext"))
    if keep_next is not None:
        ppr.remove(keep_next)


def add_body_before(reference: Paragraph, template: Paragraph, text: str) -> Paragraph:
    paragraph = insert_before(reference, template)
    set_text_preserve(paragraph, text)
    return paragraph


def add_figure_before(
    reference: Paragraph,
    image_path: Path,
    caption: str,
    alt_text: str,
    body_template: Paragraph,
    width_inches: float = 6.25,
) -> None:
    image_paragraph = insert_before(reference, body_template)
    image_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    image_paragraph.paragraph_format.space_before = Pt(8)
    image_paragraph.paragraph_format.space_after = Pt(4)
    set_keep_with_next(image_paragraph)
    inline_shape = image_paragraph.add_run().add_picture(str(image_path), width=Inches(width_inches))
    inline_shape._inline.docPr.set("descr", alt_text)

    caption_paragraph = insert_before(reference, body_template)
    caption_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    caption_paragraph.paragraph_format.space_before = Pt(0)
    caption_paragraph.paragraph_format.space_after = Pt(8)
    clear_keep_with_next(caption_paragraph)
    caption_run = caption_paragraph.add_run(caption)
    caption_run.bold = True
    caption_run.font.size = Pt(9)
    caption_run.font.name = "宋体"
    caption_run._element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), "宋体")


def main() -> None:
    doc = Document(SOURCE)

    for old, new in REPLACEMENTS.items():
        paragraph = paragraph_by_text(doc, old)
        set_text_preserve(paragraph, new)

    chapter_heading = paragraph_by_text(doc, "6 项目测试", last=True)
    section_61 = paragraph_by_text(doc, "6.1 用户全流程测试", last=True)
    body_template = paragraph_by_text(doc, REPLACEMENTS["测试目的是验证注册、登录、令牌保存、受保护接口访问和退出，并检查错误密码、重复账号、过期或缺失 JWT 等异常分支。现有仓库包含认证路由与安全相关测试，前端交付验收也覆盖主导航可用性，可记为“基础流程已测”。"])

    intro = add_body_before(
        section_61,
        body_template,
        "本章采用“自动化回归—构建门禁—业务基准—证据边界”的分层测试方法。2026 年 8 月 15 日在同一工作区完成复跑，运行环境为 Windows 11、Python 3.12.13、Node 24.19.0。最终 8 项质量门禁全部通过：后端 pytest、前端单元测试、TypeScript 检查、Vite 构建、Node 服务端打包、简历解析基准、匹配困难样本和朴素关键词基线对照。每项均保存命令、时间、退出码、原始日志和结构化结果。",
    )
    intro.paragraph_format.space_before = Pt(5)
    add_figure_before(
        section_61,
        EVIDENCE / "01-quality-gates.png",
        "图 6-1　本轮质量门禁总览（2026-08-15）",
        "TalentMatch 第六章测试质量门禁总览，8 项门禁全部通过。",
        body_template,
        5.5,
    )

    heading_651 = paragraph_by_text(doc, "6.5.1 幻觉防控与人工审核流程测试", last=True)
    add_figure_before(
        heading_651,
        EVIDENCE / "02-backend-pytest.png",
        "图 6-2　后端全量回归与覆盖率证据",
        "后端 pytest 1304 项通过，0 项失败，覆盖率 64.28%。",
        body_template,
    )

    chapter_7 = paragraph_by_text(doc, "7 总结展望", last=True)
    add_figure_before(
        chapter_7,
        EVIDENCE / "03-frontend-business.png",
        "图 6-3　前端门禁与关键业务回归证据",
        "前端 34 项单元测试、类型检查和构建通过，简历解析 6 比 6、匹配困难样本 12 比 12。",
        body_template,
        4.3,
    )

    # Keep the chapter title attached to the opening evidence paragraph.
    set_keep_with_next(chapter_heading)
    doc.core_properties.title = "TalentMatch 项目说明书（第六章测试完善版）"
    doc.core_properties.subject = "第六章测试证据与边界更新"
    doc.save(OUTPUT)
    print(OUTPUT)


if __name__ == "__main__":
    main()
