from __future__ import annotations

import copy
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


ROOT = Path(r"D:\2")
REFERENCE = ROOT / "TalentMatch2_第六章测试完善版.docx"
OUTPUT = ROOT / "TalentMatch2_仅第六章测试内容版.docx"
EVIDENCE = ROOT / "outputs" / "chapter6-test-evidence"

BLUE = "1557A0"
LIGHT_BLUE = "EAF2FB"
LIGHT_GRAY = "F3F5F7"
GREEN = "14804A"
DARK = "111827"


def set_run_font(run, size=11, bold=False, color=DARK, east="宋体", latin="Times New Roman"):
    run.font.name = latin
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = RGBColor.from_string(color)
    rpr = run._element.get_or_add_rPr()
    fonts = rpr.get_or_add_rFonts()
    fonts.set(qn("w:ascii"), latin)
    fonts.set(qn("w:hAnsi"), latin)
    fonts.set(qn("w:eastAsia"), east)


def clear_body(doc):
    body = doc._element.body
    sect_pr = body.sectPr
    for child in list(body):
        if child is not sect_pr:
            body.remove(child)


def set_keep_with_next(paragraph):
    ppr = paragraph._p.get_or_add_pPr()
    if ppr.find(qn("w:keepNext")) is None:
        ppr.append(OxmlElement("w:keepNext"))


def set_keep_together(paragraph):
    ppr = paragraph._p.get_or_add_pPr()
    if ppr.find(qn("w:keepLines")) is None:
        ppr.append(OxmlElement("w:keepLines"))


def add_heading(doc, text, level=1):
    p = doc.add_paragraph()
    if level == 1:
        size, before, after = 18, 0, 10
    elif level == 2:
        size, before, after = 15, 12, 6
    else:
        size, before, after = 12, 8, 4
    p.paragraph_format.space_before = Pt(before)
    p.paragraph_format.space_after = Pt(after)
    p.paragraph_format.line_spacing = 1.15
    set_keep_with_next(p)
    set_keep_together(p)
    set_run_font(p.add_run(text), size=size, bold=True, color="000000", east="黑体")
    return p


def add_body(doc, text, *, indent=True, bold_lead=None):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.line_spacing = 1.5
    p.paragraph_format.space_after = Pt(5)
    if indent:
        p.paragraph_format.first_line_indent = Pt(22)
    if bold_lead and text.startswith(bold_lead):
        set_run_font(p.add_run(bold_lead), bold=True)
        set_run_font(p.add_run(text[len(bold_lead):]))
    else:
        set_run_font(p.add_run(text))
    return p


def add_note(doc, label, text):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.left_indent = Pt(8)
    p.paragraph_format.right_indent = Pt(8)
    p.paragraph_format.space_before = Pt(5)
    p.paragraph_format.space_after = Pt(7)
    p.paragraph_format.line_spacing = 1.35
    ppr = p._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), LIGHT_BLUE)
    ppr.append(shd)
    borders = OxmlElement("w:pBdr")
    left = OxmlElement("w:left")
    left.set(qn("w:val"), "single")
    left.set(qn("w:sz"), "18")
    left.set(qn("w:color"), BLUE)
    left.set(qn("w:space"), "6")
    borders.append(left)
    ppr.append(borders)
    set_run_font(p.add_run(label), bold=True, color=BLUE)
    set_run_font(p.add_run(text), color=DARK)
    return p


def set_cell_shading(cell, fill):
    tcpr = cell._tc.get_or_add_tcPr()
    shd = tcpr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tcpr.append(shd)
    shd.set(qn("w:fill"), fill)


def set_cell_margins(cell, top=90, start=90, bottom=90, end=90):
    tcpr = cell._tc.get_or_add_tcPr()
    tc_mar = tcpr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tcpr.append(tc_mar)
    for tag, value in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        node = tc_mar.find(qn(f"w:{tag}"))
        if node is None:
            node = OxmlElement(f"w:{tag}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")


def set_table_geometry(table, widths_dxa, indent=120):
    total = sum(widths_dxa)
    table.autofit = False
    tbl_pr = table._tbl.tblPr
    tbl_w = tbl_pr.first_child_found_in("w:tblW")
    if tbl_w is None:
        tbl_w = OxmlElement("w:tblW")
        tbl_pr.append(tbl_w)
    tbl_w.set(qn("w:w"), str(total))
    tbl_w.set(qn("w:type"), "dxa")
    tbl_ind = tbl_pr.first_child_found_in("w:tblInd")
    if tbl_ind is None:
        tbl_ind = OxmlElement("w:tblInd")
        tbl_pr.append(tbl_ind)
    tbl_ind.set(qn("w:w"), str(indent))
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
            tcpr = cell._tc.get_or_add_tcPr()
            tc_w = tcpr.first_child_found_in("w:tcW")
            if tc_w is None:
                tc_w = OxmlElement("w:tcW")
                tcpr.append(tc_w)
            tc_w.set(qn("w:w"), str(widths_dxa[idx]))
            tc_w.set(qn("w:type"), "dxa")
            cell.width = Inches(widths_dxa[idx] / 1440)


def repeat_header(row):
    trpr = row._tr.get_or_add_trPr()
    header = OxmlElement("w:tblHeader")
    header.set(qn("w:val"), "true")
    trpr.append(header)


def add_table(doc, headers, rows, widths_dxa, *, font_size=8.5, center_cols=()):
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    table.alignment = 0
    header_row = table.rows[0]
    repeat_header(header_row)
    for idx, text in enumerate(headers):
        cell = header_row.cells[idx]
        set_cell_shading(cell, BLUE)
        cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.line_spacing = 1.1
        set_run_font(p.add_run(str(text)), size=9, bold=True, color="FFFFFF", east="微软雅黑", latin="Arial")
        set_cell_margins(cell)
    for ridx, row_data in enumerate(rows):
        row = table.add_row()
        for idx, text in enumerate(row_data):
            cell = row.cells[idx]
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            if ridx % 2 == 1:
                set_cell_shading(cell, LIGHT_GRAY)
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if idx in center_cols else WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.15
            set_run_font(p.add_run(str(text)), size=font_size, color="111111")
            set_cell_margins(cell, top=80, start=85, bottom=80, end=85)
    set_table_geometry(table, widths_dxa)
    spacer = doc.add_paragraph()
    spacer.paragraph_format.space_after = Pt(3)
    return table


def add_figure(doc, filename, caption, alt, width=6.0):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(7)
    p.paragraph_format.space_after = Pt(3)
    set_keep_with_next(p)
    shape = p.add_run().add_picture(str(EVIDENCE / filename), width=Inches(width))
    shape._inline.docPr.set("descr", alt)
    cap = doc.add_paragraph()
    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cap.paragraph_format.space_after = Pt(8)
    set_run_font(cap.add_run(caption), size=9, bold=True, color="374151")


def add_result_badge(cell, text):
    p = cell.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for run in p.runs:
        run.font.color.rgb = RGBColor.from_string(GREEN)
        run.font.bold = True


def main():
    doc = Document(REFERENCE)
    clear_body(doc)
    section = doc.sections[0]
    section.start_type = WD_SECTION.NEW_PAGE
    section.page_width = Inches(8.5)
    section.page_height = Inches(11)
    section.left_margin = Inches(1.10)
    section.right_margin = Inches(1.02)
    section.top_margin = Inches(1.00)
    section.bottom_margin = Inches(1.00)

    add_heading(doc, "6 项目测试", 1)
    add_body(doc, "本章仅呈现 TalentMatch 项目的测试工作，不包含其他章节。测试采用“测试对象—输入与操作—预期结果—实际结果—证据边界”的写法，既给出自动化统计，也列出能够复现的具体用例内容。2026 年 8 月 15 日在同一工作区完成复跑，最终 8 项质量门禁全部通过。")
    add_note(doc, "结论摘要：", "后端 1304 项、前端 34 项测试全部通过；综合代码覆盖率为 64.28%；6 类简历解析夹具和 12 类匹配困难样本全部通过。上述结果证明工程回归链路未退化，但不等同于生产准确率、录用概率或并发容量。")
    add_figure(doc, "01-quality-gates.png", "图 6-1　本轮质量门禁总览（2026-08-15）", "八项质量门禁全部通过的测试总览截图。", 5.75)

    add_heading(doc, "6.1 测试方案与环境", 2)
    add_heading(doc, "6.1.1 测试目标与范围", 3)
    add_body(doc, "测试目标是验证账号鉴权、岗位与图谱访问、简历解析、人岗匹配、学习路径、报告生成、数据治理、检索与 RAG 控制逻辑在当前版本中可以稳定执行，并通过构建、类型检查和覆盖率门禁防止功能回退。测试按工程回归、业务困难样本和证据边界三层组织。")

    add_heading(doc, "6.1.2 测试环境", 3)
    add_table(doc,
        ["项目", "测试配置", "用途"],
        [
            ["操作系统", "Windows 11", "统一执行后端、前端和证据脚本"],
            ["Python", "3.12.13", "FastAPI 后端、pytest、coverage、JUnit"],
            ["Node.js", "24.19.0", "前端单元测试、TypeScript、Vite、esbuild"],
            ["测试日期", "2026-08-15", "本章全部结果使用同一次最终复跑"],
            ["证据编号", "20260815_210126", "关联原始日志、JSON、JUnit 与截图"],
        ], [1750, 2450, 4800], font_size=9, center_cols=(0, 1))

    add_heading(doc, "6.1.3 质量门禁与判定规则", 3)
    add_table(doc,
        ["门禁", "判定内容", "通过条件", "实际结果"],
        [
            ["后端回归", "pytest 全量用例", "无失败、无收集错误", "1304/1304 通过"],
            ["代码覆盖率", "6925 条语句纳入统计", "综合覆盖率 ≥60%", "64.28%"],
            ["前端单测", "6 个 test.ts 文件", "无失败、无跳过", "34/34 通过"],
            ["类型检查", "TypeScript --noEmit", "0 个类型错误", "通过"],
            ["前端构建", "Vite 生产构建", "构建成功", "2156 个模块"],
            ["服务端构建", "Express/esbuild", "bundle 成功", "0.117 秒"],
            ["简历解析", "6 类格式夹具", "全部命中期望 Token", "6/6，Recall=1.00"],
            ["匹配困难样本", "12 类定向对抗用例", "全部满足断言", "12/12 通过"],
        ], [1500, 3000, 2250, 2250], font_size=8.5, center_cols=(0, 3))

    add_heading(doc, "6.2 功能测试内容", 2)
    add_heading(doc, "6.2.1 账号注册、登录与权限", 3)
    add_body(doc, "账号与权限测试覆盖公开接口、受保护接口、管理员接口、有效令牌、异常令牌和退出会话。测试不仅判断 HTTP 状态码，还检查角色边界与会话失效行为。")
    add_table(doc,
        ["编号", "测试输入/操作", "预期结果", "实际结果", "结论"],
        [
            ["AUTH-01", "不携带 Token 访问 /api/real-jobs", "返回 401，不泄露岗位数据", "修复依赖后返回 401", "通过"],
            ["AUTH-02", "携带有效用户 Token 访问 /me", "返回 200 和当前用户", "状态与身份断言一致", "通过"],
            ["AUTH-03", "使用无效、过期或缺少 sid 的 Token", "统一返回 401", "三类异常均被拒绝", "通过"],
            ["AUTH-04", "普通用户访问管理员接口", "返回 403", "角色依赖正确拦截", "通过"],
            ["AUTH-05", "登录后执行 logout，再复用会话", "旧会话失效", "会话失效断言通过", "通过"],
            ["AUTH-06", "生产模式访问 docs/openapi/redoc", "返回 404，避免文档暴露", "三个入口均按配置隐藏", "通过"],
        ], [850, 2500, 2450, 2100, 1100], font_size=8.2, center_cols=(0, 4))

    add_heading(doc, "6.2.2 岗位浏览、检索与图谱", 3)
    add_table(doc,
        ["编号", "测试内容", "预期结果", "实际结果", "结论"],
        [
            ["JOB-01", "读取岗位列表与详情", "字段完整、错误边界明确", "接口回归通过", "通过"],
            ["JOB-02", "访问真实岗位接口", "必须登录；未登录返回 401", "鉴权缺陷修复并回归", "通过"],
            ["JOB-03", "查询图谱摘要", "返回岗位族、关系及来源字段", "156 个岗位族、1130 条关系口径可复现", "通过"],
            ["JOB-04", "图谱关系含非法端点或类型", "过滤非法边，不中断页面", "结构与错误边界测试通过", "通过"],
            ["JOB-05", "外部数据库暂不可用", "健康状态降级或返回 503", "依赖异常分支通过", "通过"],
        ], [850, 2200, 2400, 2450, 1100], font_size=8.2, center_cols=(0, 4))
    add_note(doc, "证据边界：", "本轮验证接口、权限与构建门禁，未重新执行真实浏览器点击链，因此不把这些结果写成完整端到端可用性验收。")

    add_heading(doc, "6.2.3 简历上传与解析", 3)
    add_body(doc, "简历解析测试使用固定文件夹具，检查解析器类型、页数、OCR 页码、版式识别、质量评分和期望 Token。每个用例均给出实际解析结果。")
    add_table(doc,
        ["编号", "输入文件", "主要检查点", "实际结果", "结论"],
        [
            ["RES-01", "single-column.png", "单栏图片 OCR；4 个期望 Token", "1 页；质量 0.9069；Recall 1.00", "通过"],
            ["RES-02", "chinese-resume.png", "中文 OCR；6 个期望 Token", "1 页；质量 0.8740；Recall 1.00", "通过"],
            ["RES-03", "two-column.png", "双栏阅读顺序；6 个期望 Token", "识别 multi_column；Recall 1.00", "通过"],
            ["RES-04", "scanned-resume.pdf", "纯扫描 PDF 自动 OCR", "OCR 第 1 页；质量 0.9069", "通过"],
            ["RES-05", "mixed-resume.pdf", "文本页与扫描页混合", "2 页；仅第 2 页 OCR；Recall 1.00", "通过"],
            ["RES-06", "table-resume.docx", "DOCX 表格行列读取顺序", "结构化解析；Recall 1.00", "通过"],
        ], [850, 1800, 2600, 2650, 1100], font_size=8.2, center_cols=(0, 4))
    add_note(doc, "证据边界：", "6 个固定夹具属于工程防回退测试，不代表真实生产 OCR 准确率。正式结论仍需扩大脱敏真实简历样本并完成双人独立标注和仲裁。")

    add_heading(doc, "6.2.4 人岗匹配与差距诊断", 3)
    add_body(doc, "匹配测试重点验证子串误命中、技能别名、否定表达、计划表达、目标岗位字段、必备技能权重、加分项上限和空证据。以下列出具有代表性的 8 个困难样本。")
    add_table(doc,
        ["编号", "输入场景", "预期结果", "实际结果", "结论"],
        [
            ["MAT-01", "文本含 Google，不含 Go 技能", "Go 不得命中，得分 0", "Go 缺失；总分 0", "通过"],
            ["MAT-02", "Golang、gRPC 与数据库优化证据", "别名归一；命中 3 项", "得分 68；仅缺微服务", "通过"],
            ["MAT-03", "“未使用 Kubernetes”", "否定表达不得计为云原生", "云原生缺失；得分 0", "通过"],
            ["MAT-04", "“计划学习 React”", "学习意向不得计为已具备", "React 缺失；得分 0", "通过"],
            ["MAT-05", "目标岗位写 Golang 工程师", "目标字段不能作为能力证据", "Go 仍缺失；得分 0", "通过"],
            ["MAT-06", "完整命中全部必备技能", "必备分 90，无缺口", "得分 90；missing 为空", "通过"],
            ["MAT-07", "完整必备技能＋可观测性", "加分 10，总分封顶 100", "90＋10＝100", "通过"],
            ["MAT-08", "空简历证据匹配 AI 岗", "得分 0，列出全部缺口", "得分 0；6 项缺失", "通过"],
        ], [850, 2350, 2500, 2200, 1100], font_size=8.1, center_cols=(0, 4))
    add_note(doc, "对照结果：", "在相同输入和断言上，TalentMatch 通过 12/12，朴素关键词子串基线通过 5/12，配对差异为 7。该结果只证明定向困难样本的规则边界，不是独立准确率或商业平台对比。")

    add_heading(doc, "6.2.5 学习路径与评估报告", 3)
    add_table(doc,
        ["编号", "测试内容", "预期结果", "实际结果", "结论"],
        [
            ["OUT-01", "缺口技能存在前置依赖", "阻塞型前置技能优先", "排序断言通过", "通过"],
            ["OUT-02", "生成学习路径", "包含基础、实践、验证三阶段", "阶段与验收证据齐全", "通过"],
            ["OUT-03", "Microsoft Learn 无实时凭证", "使用官方精选降级资源", "降级标签与资源通过", "通过"],
            ["OUT-04", "生成单份评估报告", "包含必需字段和决策免责声明", "DOCX/PDF 结构检查通过", "通过"],
            ["OUT-05", "证据片段含姓名、邮箱等标识", "导出前脱敏", "候选人标识与 PII 被移除", "通过"],
            ["OUT-06", "批量生成 50 份报告", "在验收预算内完成且文件有效", "最大批次测试通过", "通过"],
        ], [850, 2400, 2500, 2150, 1100], font_size=8.2, center_cols=(0, 4))

    add_heading(doc, "6.3 数据与算法测试内容", 2)
    add_heading(doc, "6.3.1 数据采集、存储与去重", 3)
    add_table(doc,
        ["编号", "测试内容", "预期结果", "实际结果", "结论"],
        [
            ["DATA-01", "重复保存完全相同的原始响应", "幂等，不产生重复记录", "内容哈希与布局断言通过", "通过"],
            ["DATA-02", "保存包含 Authorization/Cookie 的响应头", "敏感头不得持久化", "大小写变体均被拒绝", "通过"],
            ["DATA-03", "URL 查询串含 Token/密钥", "敏感值脱敏，fragment 移除", "递归脱敏测试通过", "通过"],
            ["DATA-04", "篡改正文、元数据或时间戳", "加载时检测损坏", "三类篡改均被识别", "通过"],
            ["DATA-05", "不同来源并行受速率限制", "来源状态隔离，不互相阻塞", "确定性时钟用例通过", "通过"],
        ], [850, 2400, 2550, 2050, 1100], font_size=8.2, center_cols=(0, 4))

    add_heading(doc, "6.3.2 ETL、Schema 与图谱约束", 3)
    add_body(doc, "全量回归检查统一 Schema、字段同步、存储计数、Elasticsearch 映射、节点与关系结构以及同步失败分支。当前冻结快照口径为 546 条在招岗位、156 个标准岗位族、1130 条图谱关系。覆盖率为 64.28%，高于 60% 门禁，但覆盖率只衡量代码执行范围。")

    add_heading(doc, "6.3.3 检索与 RAG 控制逻辑", 3)
    add_table(doc,
        ["编号", "输入/状态", "预期控制行为", "实际结果", "结论"],
        [
            ["RAG-01", "证据充分且引用可绑定", "允许生成并保留来源", "证据绑定用例通过", "通过"],
            ["RAG-02", "无证据或证据不足", "拒答或转人工审核", "低置信拦截通过", "通过"],
            ["RAG-03", "生成字段在原文中无定位", "过滤该字段", "无来源值过滤通过", "通过"],
            ["RAG-04", "模型服务不可用", "降级到确定性规则结果", "降级分支通过", "通过"],
            ["RAG-05", "旧 qrels 或标注哈希失效", "正式指标保持为空", "就绪门禁未误放行", "通过"],
        ], [850, 2250, 2550, 2250, 1100], font_size=8.2, center_cols=(0, 4))
    add_note(doc, "证据边界：", "本轮只证明检索指标实现、引用绑定、拒答和降级控制逻辑可执行。生产级 RAG 的答案忠实度、引用正确性、幻觉率和人工审核一致性仍待双人标注与正式评测。")

    add_heading(doc, "6.4 自动化回归与构建结果", 2)
    add_figure(doc, "02-backend-pytest.png", "图 6-2　后端全量回归与覆盖率证据", "后端 1304 项通过、覆盖率 64.28% 的证据截图。", 6.0)
    add_table(doc,
        ["执行项", "数量/范围", "耗时", "结果"],
        [
            ["后端 pytest", "1304 项", "39.36 秒", "全部通过"],
            ["前端 Node 单测", "34 项", "0.807 秒", "全部通过"],
            ["TypeScript 检查", "全项目 --noEmit", "7.307 秒", "0 错误"],
            ["Vite 构建", "2156 个模块", "5.888 秒", "成功"],
            ["Node 服务构建", "server.ts bundle", "0.117 秒", "成功"],
            ["简历解析基准", "6 个夹具", "4.747 秒", "6/6"],
            ["匹配困难样本", "12 个样本", "0.143 秒", "12/12"],
        ], [2500, 2500, 1800, 2200], font_size=9, center_cols=(1, 2, 3))
    add_figure(doc, "03-frontend-business.png", "图 6-3　前端门禁与关键业务回归证据", "前端单测、构建、简历解析和匹配困难样本结果截图。", 5.5)

    add_heading(doc, "6.5 缺陷修复与回归闭环", 2)
    add_body(doc, "测试过程不仅记录通过数量，还保留了首轮失败、修改位置和重新执行结果。本轮发现并关闭了以下三个工程问题。")
    add_table(doc,
        ["缺陷", "发现方式", "修复内容", "回归结果"],
        [
            ["真实岗位接口缺少鉴权", "未登录访问断言失败", "为 /api/real-jobs 挂载 get_current_user 依赖", "未授权访问稳定返回 401"],
            ["邮箱后台测试依赖旧编号", "页面断言与当前文案不一致", "改为检查稳定字段标签与 DOM 顺序", "邮件后台相关用例通过"],
            ["TypeScript 扫描临时文件", "tsc 被 tmp/bento-metrics.tsx 干扰", "tsconfig 排除 dist、node_modules 和 tmp", "类型检查 0 错误"],
        ], [1900, 2100, 3100, 1900], font_size=8.5)

    add_heading(doc, "6.6 测试结论与边界", 2)
    add_body(doc, "本轮测试证明当前代码库的核心接口、数据治理规则、简历解析主链、确定性匹配边界、学习路径生成、报告导出和构建链路均可在指定环境重复执行。后端 1304 项与前端 34 项测试无失败，8 项质量门禁全部通过，且发现的鉴权、断言和类型检查问题已形成修复—复跑—留证闭环。")
    add_note(doc, "尚未覆盖：", "生产多用户并发与长稳压测、QPS/P95/P99、真实浏览器与移动设备矩阵、完整 WCAG 审计、正式双人 qrels、生产级 RAG 准确率、真实招聘结果校准和大规模脱敏简历准确率。因此本章不作生产容量、录用概率或算法显著优越的承诺。")
    add_body(doc, "综合判断：TalentMatch 已具备可运行、可复现、可审计的工程测试基础；当前结果适合用于版本回归和功能验收，正式生产效果结论仍应在扩样、双人标注、预发布压测和真实场景验收完成后给出。", bold_lead="综合判断：")

    doc.core_properties.title = "TalentMatch 第六章项目测试"
    doc.core_properties.subject = "仅含第六章的详细测试内容与证据"
    doc.core_properties.comments = "本文件仅包含第六章；测试结果来自 2026-08-15 最终复跑。"
    doc.save(OUTPUT)
    print(OUTPUT)


if __name__ == "__main__":
    main()
