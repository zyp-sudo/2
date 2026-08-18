"""Update the TalentMatch competition narrative from the frozen evaluation evidence.

The script performs guarded, local replacements in the abstract, Chapter 6,
Chapter 7 and directly dependent summary/appendix claims.  It refuses to write
formal superiority claims while evaluation_report.formal_metrics is null.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
from typing import Any

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.shared import Inches

ROOT = Path(__file__).resolve().parents[1]


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def csv_count(path: Path) -> int:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return sum(1 for _ in csv.DictReader(handle))


def replace_paragraph(paragraph, text: str) -> None:
    existing = paragraph.runs[0] if paragraph.runs else None
    font_name = existing.font.name if existing else None
    font_size = existing.font.size if existing else None
    bold = existing.bold if existing else None
    italic = existing.italic if existing else None
    paragraph.clear()
    run = paragraph.add_run(text)
    if font_name:
        run.font.name = font_name
    if font_size:
        run.font.size = font_size
    run.bold = bold
    run.italic = italic


def find_paragraph(document: Document, prefix: str):
    matches = [paragraph for paragraph in document.paragraphs if paragraph.text.strip().startswith(prefix)]
    if len(matches) != 1:
        raise ValueError(f"Expected one paragraph starting with {prefix!r}, found {len(matches)}")
    return matches[0]


def set_cell(table, row: int, col: int, text: str) -> None:
    cell = table.cell(row, col)
    if not cell.paragraphs:
        cell.add_paragraph()
    replace_paragraph(cell.paragraphs[0], text)
    for extra in cell.paragraphs[1:]:
        replace_paragraph(extra, "")


def replace_figure_before_caption(document: Document, caption_prefix: str, image_path: Path, caption: str) -> None:
    """Replace the nearest preceding inline figure while preserving its paragraph."""
    paragraphs = list(document.paragraphs)
    caption_paragraph = find_paragraph(document, caption_prefix)
    caption_index = next(index for index, paragraph in enumerate(paragraphs) if paragraph._p is caption_paragraph._p)
    figure_paragraph = None
    for candidate in reversed(paragraphs[:caption_index]):
        if candidate._p.xpath(".//w:drawing"):
            figure_paragraph = candidate
            break
    if figure_paragraph is None:
        raise ValueError(f"No inline figure found before caption {caption_prefix!r}")
    figure_paragraph.clear()
    figure_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    figure_paragraph.add_run().add_picture(str(image_path), width=Inches(6.25))
    replace_paragraph(caption_paragraph, caption)


def prevent_table_row_splits(document: Document) -> None:
    for table in document.tables:
        for row in table.rows:
            properties = row._tr.get_or_add_trPr()
            if not properties.xpath("./w:cantSplit"):
                properties.append(OxmlElement("w:cantSplit"))


def assert_evidence(report: dict[str, Any], manifest: dict[str, Any]) -> None:
    snapshot = manifest["snapshot"]
    expected = {
        "job_count": 546,
        "unique_job_ids": 546,
        "qrel_rows": 40,
        "valid_qrel_rows": 3,
        "expired_qrel_rows": 37,
    }
    for key, value in expected.items():
        if snapshot.get(key) != value:
            raise ValueError(f"Evidence guard failed: {key}={snapshot.get(key)!r}, expected {value!r}")
    if report.get("formal_metrics") is not None or report.get("formal_readiness", {}).get("ready"):
        raise ValueError("This narrative patch is only for the currently blocked formal evaluation state")
    if report.get("status") != "diagnostic_only_blocked_formal_metrics":
        raise ValueError("Unexpected evaluation status")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--evidence-dir", default=str(ROOT / "outputs/competition_evidence_546"))
    args = parser.parse_args()

    input_path = Path(args.input).resolve()
    output_path = Path(args.output).resolve()
    evidence_dir = Path(args.evidence_dir).resolve()
    report = json.loads((evidence_dir / "evaluation_report.json").read_text(encoding="utf-8"))
    manifest = json.loads((evidence_dir / "freeze_manifest.json").read_text(encoding="utf-8"))
    assert_evidence(report, manifest)

    counts = {
        "jobs": csv_count(ROOT / "data/etl/unified_jobs.csv"),
        "skills": csv_count(ROOT / "data/etl/unified_job_skills.csv"),
        "nodes": csv_count(ROOT / "data/kg/nodes.csv"),
        "edges": csv_count(ROOT / "data/kg/edges.csv"),
        "aliases": csv_count(ROOT / "data/kg/role_aliases.csv"),
        "trends": csv_count(ROOT / "data/kg/skill_trends.csv"),
        "annotation_pairs": csv_count(evidence_dir / "annotation/annotation_pool_master.csv"),
        "per_case_results": sum(1 for _ in (evidence_dir / "per_case_results.jsonl").open("r", encoding="utf-8")),
    }
    expected_counts = {"jobs": 546, "skills": 1796, "nodes": 334, "edges": 1130, "aliases": 497, "trends": 1172, "annotation_pairs": 369, "per_case_results": 19656}
    if counts != expected_counts:
        raise ValueError(f"Count audit failed: {counts!r}")

    document = Document(input_path)

    replace_paragraph(
        find_paragraph(document, "当前冻结数据包含546条岗位"),
        "当前冻结数据包含546条岗位和1796条岗位技能证据，岗位能力图谱包含334个节点、1130条关系、497条岗位别名记录和1172条月度趋势记录。本次在同一546条候选全集上运行关键词、全文检索、128维确定性哈希向量、图谱增强和当前混合方法，并完成移除图谱、移除证据约束、移除规则层和完整系统四组消融，保存19656条逐案例结果。岗位ID审计显示，旧qrels的40条判断中仅3条仍在快照内，37条已经过期；4个查询中2个没有存续标签，且元数据仅声明1名标注者。因此正式指标保持为空，现有排序数值只用于诊断评测管线，不用于证明系统优于常规方案。",
    )
    replace_paragraph(
        find_paragraph(document, "项目定位为招聘与人才发展的辅助决策系统"),
        "项目定位为招聘与人才发展的辅助决策系统，不自动作出录用或淘汰决定。正式效果结论的最小前置条件是：两位标注者独立完成当前候选池标注，第三人仲裁分歧，一致性统计达标，并在同一冻结版本上重跑五类基线与四组消融。",
    )
    replace_paragraph(
        find_paragraph(document, "证据边界：当前指标来自小样本诊断"),
        "证据边界：旧检索qrels与当前546条快照的40条判断中只有3条有效，37条过期，且只有1名标注者。因此本版正式指标为空；诊断结果只验证统一入口、逐案例留痕和阻断机制，不进入效果优越性结论。",
    )

    replace_paragraph(
        find_paragraph(document, "本版把数据、图谱、评测输入与脚本输出绑定到同一证据清单"),
        "本版把代码、546条岗位快照、图谱、qrels、评测入口和脚本输出绑定到同一冻结清单，并为输入与输出记录SHA-256。所有方法使用同一查询、同一546条候选全集、同一top-10截断与固定的job_record_id破同分规则；核心运行只依赖Python标准库和项目内词典，不依赖在线Elasticsearch、Milvus或Neo4j状态。",
    )
    replace_paragraph(
        find_paragraph(document, "确定性回归用于检查固定模板和规则是否发生回退"),
        "岗位ID审计先于指标计算。旧qrels包含4个查询和40条判断，仅3条岗位ID仍存在，37条过期；Java后台和产品经理两个查询没有任何存续标签，元数据仅声明1名标注者。运行器因此把formal_metrics写为null，只保留明确标注为diagnostic_only的结果。过期标注没有进入任何正式或诊断分母。",
    )
    replace_paragraph(
        find_paragraph(document, "现有结果首先证明工程可复现"),
        "在仅2个可评查询和3个存续相关标签上，当前混合方法的诊断Precision@10为0.150000、Recall@10为1.000000、F1@10为0.257576、MRR@10为1.000000、nDCG@10为0.959861。关键词、全文检索、确定性哈希向量、图谱增强和混合方法均保存完整排名与分信号。由于未标候选被暂按不相关处理，这些数值可能系统性偏高或偏低，只能说明入口可运行并帮助定位排序问题，不能说明生产准确率或方法优越性。",
    )
    replace_paragraph(
        find_paragraph(document, "下一轮检索实验必须在当前546条岗位快照上重新建立候选池"),
        "统一评测已经在当前546条岗位快照上落地：关键词、全文BM25、128维确定性哈希向量、图谱增强和当前混合方法共享同一查询与候选集合，并统一计算Precision@10、Recall@10、F1@10、MRR@10和nDCG@10。向量方案是项目现有离线回退思想对应的特征哈希，不是预训练语义向量；证据包对此单独标明，避免把离线基线夸大为大模型语义检索。",
    )
    replace_paragraph(
        find_paragraph(document, "消融实验依次移除岗位与技能归一"),
        "消融已按移除图谱增强、移除证据约束、移除规则评分层和完整系统运行。残存标签下，完整系统、去图谱和去证据的诊断nDCG@10均为0.959861，样本不足以区分图谱与证据约束的独立贡献；去规则层降至0.825460，但同样不能据此形成正式贡献结论。失败案例中仅确认1个确定性哈希向量top-10漏检，归为排序错误；同义表达、证据缺失、文本过短和错误归一化尚无足够标签统计。",
    )
    replace_paragraph(
        find_paragraph(document, "这四组实验分别回答"),
        "双人标注工具已经按16个查询、369个池化query-job对生成A/B独立随机化工作簿、标注说明、仲裁表和一致性脚本。当前完整有效配对为0，Cohen's kappa和加权kappa均保持为空，未宣称完成双人标注。最小补充方案是两人独立标注、第三人仲裁、生成只含当前岗位ID的正式qrels，再由同一入口重跑；只有formal_readiness.ready=true时才发布正式结论。",
    )

    replace_paragraph(
        find_paragraph(document, "TalentMatch的主创新是证据链约束的可解释人岗匹配"),
        "TalentMatch的主创新是证据链约束的可解释人岗匹配机制：数据质量、岗位能力图谱、分层检索、规则评分、模型增强和人工复核共同约束每项结论必须携带岗位依据、候选人证据、缺口性质、数据版本和复核状态。该创新目前得到工程可运行性、来源回查与正式指标阻断机制的支持；它是机制与系统设计主张，不是已经得到充分统计验证的算法领先主张。",
    )
    replace_paragraph(
        find_paragraph(document, "该机制的不可替代性来自招聘场景中的证据责任"),
        "该机制的价值来自招聘场景中的证据责任。相似度能够排序，却不能单独处理来源版本、必备条件、材料缺失与人工终审；图谱能够组织关系，却不能替代事实源和标注；生成式模型能够组织语言，却不能承担未经校验的录用判断。本次诊断运行显示规则层可能影响排序，但在补齐双人标注前，图谱、证据约束和规则层各自的统计贡献均保持待验证状态。",
    )
    replace_paragraph(
        find_paragraph(document, "当前数据集中于四个企业渠道"),
        "当前数据集中于4个企业渠道，薪资字段非空记录为0。旧检索qrels有37/40条岗位ID过期，只有2个查询和3个相关标签可用于诊断；新标注池包含16个查询和369个query-job对，但双人标注完整配对仍为0。项目尚无正式性能、安全、公平性或真实用户效果报告。上述限制约束的是效果结论和推广范围，不否定已经形成的工程链路。",
    )
    replace_paragraph(
        find_paragraph(document, "下一阶段按证据依赖排序"),
        "下一阶段按证据依赖排序：两位标注者先独立完成369个池化对，第三人仲裁分歧并运行一致性统计；随后生成只包含当前546条岗位ID的正式qrels，重跑五类基线、四组消融与失败分类；最后开展招聘任务测试、分数校准、性能、安全与公平性评估。只有正式指标非空且逐案例证据可复核后，才把“机制可运行”推进为“效果优于常规方案”。",
    )
    replace_paragraph(
        find_paragraph(document, "当前546条岗位快照、334个图谱节点"),
        "当前546条岗位快照、1796条技能证据、334个图谱节点和1130条关系已经完成冻结与哈希审计；统一入口已运行五类方法和四组消融，并保存19656条逐案例结果。审计同时发现37/40条旧qrels岗位ID过期，因此正式指标被程序化阻断。下一项决定竞赛说服力的工作不是继续润色数字，而是完成369个池化对的双人独立标注与仲裁，再用同一入口重跑。",
    )

    # Table 0-1: replace stale evidence claims while preserving the four-row layout.
    table = document.tables[0]
    table0 = [
        ["证据链约束的可解释匹配", "结论携带岗位依据、候选人证据、缺口、未知项与复核状态", "统一入口已运行；正式指标不足时自动阻断", "从分项结论跳回岗位原文与材料片段"],
        ["可信岗位能力底座", "来源登记、质量门禁、岗位与技能归一、图谱版本", "546条岗位；1796条技能证据；334个节点与1130条关系", "核对来源、版本、关系与异常记录"],
        ["统一评测与消融", "五类方法共享查询、546条候选全集、指标和固定随机种子", "19656条逐案例结果；4组消融；正式指标为null", "复跑入口并检查逐案例分信号"],
        ["双标注就绪与边界", "A/B随机化标注、仲裁和一致性脚本", "16个查询、369个池化对；当前完整双标注为0", "检查标注独立性、分歧和kappa状态"],
    ]
    for row_index, row in enumerate(table0, 1):
        for col_index, value in enumerate(row):
            set_cell(table, row_index, col_index, value)

    # Table 6-1: current frozen evaluation results.
    table = document.tables[4]
    table6 = [
        ["冻结与哈希审计", "546条岗位；输入、代码与输出SHA-256", "岗位数与唯一ID均为546", "支持在同一快照复跑"],
        ["岗位ID有效性", "旧qrels：4查询、40条判断", "3条有效；37条过期", "过期标注不进入指标"],
        ["五类方法诊断", "同查询、同546候选、top-10", "混合方法MRR=1.000000；nDCG=0.959861", "仅2查询/3相关标签，不支持优越性结论"],
        ["双人标注准备", "16查询、369个池化对；A/B独立随机化", "完整双标注0；kappa=null", "工具已就绪，人工标注仍是阻塞项"],
    ]
    for row_index, row in enumerate(table6, 1):
        for col_index, value in enumerate(row):
            set_cell(table, row_index, col_index, value)

    replace_figure_before_caption(
        document,
        "图 6-1",
        evidence_dir / "evaluation_summary.png",
        "图 6-1 当前冻结快照的统一评测与正式指标阻断状态",
    )

    # Table 7-1: make the evaluation guard an explicit mechanism difference.
    table = document.tables[5]
    set_cell(table, 5, 0, "效果主张")
    set_cell(table, 5, 1, "常在不完整标签上直接报告单一分数")
    set_cell(table, 5, 2, "岗位ID过期或双标注不足时formal_metrics保持为空")

    # Appendix A evidence inventory.
    table = document.tables[6]
    appendix_rows = [
        ["E3", "旧qrels岗位ID审计", "确认40条判断中仅3条有效、37条过期", "qrel_id_audit.csv + SHA-256"],
        ["E4", "统一五方法与四消融输出", "保存汇总指标、分信号与19656条逐案例结果", "evaluation_report + per_case_results"],
        ["E5", "诊断汇总工作簿与图表", "呈现正式阻断状态和诊断指标", "evaluation_summary.xlsx + PNG"],
        ["E6", "双人独立标注工具", "16查询、369池化对、A/B随机化与仲裁", "annotation/工作簿与说明"],
        ["E7", "一致性统计脚本试运行", "空白表返回incomplete，kappa=null", "agreement_dry_run/agreement_report.json"],
    ]
    for row_index, row in enumerate(appendix_rows, 3):
        for col_index, value in enumerate(row):
            set_cell(table, row_index, col_index, value)

    # Appendix claim/evidence/status table.
    table = document.tables[7]
    appendix_claims = [
        ["形成从岗位来源到匹配解释的可运行工程链路", "架构、代码、界面与逐案例评测输出", "支持"],
        ["当前快照包含546条岗位及1796条技能证据", "ETL清单、行数复算与SHA-256", "支持"],
        ["图谱包含334个节点、1130条关系、497条别名和1172条趋势", "图谱CSV与manifest复算", "支持"],
        ["混合方法优于关键词、全文、向量和图谱增强", "旧标签37/40过期；双标注未完成", "阻塞，不作主张"],
        ["图谱、证据约束和规则层各自产生独立贡献", "消融已运行，但仅2查询/3相关标签可诊断", "阻塞，不作主张"],
        ["系统提高真实招聘任务效率", "尚无授权真实用户任务测试", "待实验"],
    ]
    for row_index, row in enumerate(appendix_claims, 1):
        for col_index, value in enumerate(row):
            set_cell(table, row_index, col_index, value)

    prevent_table_row_splits(document)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    document.save(output_path)

    number_audit = {
        "status": "verified_against_frozen_files",
        "source_document": {"path": str(input_path), "sha256": sha256(input_path)},
        "final_document": {"path": str(output_path), "sha256": sha256(output_path)},
        "counts": counts,
        "qrel_audit": manifest["snapshot"],
        "diagnostic_metrics_used_in_document": report["diagnostic_metrics"],
        "formal_metrics": report["formal_metrics"],
        "formal_readiness": report["formal_readiness"],
        "notes": [
            "All ranking values in the document are explicitly labelled diagnostic-only.",
            "No expired qrel is used in a metric denominator.",
            "No completed two-annotator study is claimed.",
        ],
    }
    (evidence_dir / "document_number_audit.json").write_text(json.dumps(number_audit, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(output_path), "sha256": sha256(output_path), "counts": counts}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
