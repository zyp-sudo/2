from __future__ import annotations

import copy
import sys
import zipfile
from pathlib import Path

from lxml import etree as ET


W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"


REPLACEMENTS = [
    (
        "Precision@10为0.150000、Recall@10为1.000000、F1@10为0.257576、MRR@10为1.000000、nDCG@10为0.959861",
        "前10位精确率为0.150000、前10位召回率为1.000000、前10位F1值为0.257576、平均倒数排名为1.000000、前10位归一化增益为0.959861",
        1,
    ),
    (
        "Precision@10、Recall@10、F1@10、MRR@10和nDCG@10",
        "前10位精确率、前10位召回率、前10位F1值、平均倒数排名和前10位归一化增益",
        1,
    ),
    (
        "混合方法MRR=1.000000；nDCG=0.959861",
        "平均倒数排名（MRR）=1.000000；归一化增益（nDCG）=0.959861",
        1,
    ),
    ("图谱、qrels、评测入口", "图谱、相关性标注集（qrels）、评测入口", 1),
    ("记录SHA-256", "记录哈希算法（SHA-256）", 1),
    ("输出SHA-256", "输出哈希值（SHA-256）", 1),
    ("同一top-10截断", "同一前10位截断", 1),
    ("哈希向量top-10漏检", "哈希向量前10位漏检", 1),
    ("同查询、同546候选、top-10", "同查询、同546候选、前10位", 1),
    ("固定的job_record_id破", "固定的岗位编号（job_record_id）破", 1),
    ("Python标准库", "编程语言（Python）标准库", 1),
    ("Elasticsearch", "全文检索（Elasticsearch）", 1),
    ("Milvus", "向量库（Milvus）", 1),
    ("Neo4j", "图库（Neo4j）", 1),
    ("岗位ID审计", "岗位标识（ID）审计", 1),
    ("3条岗位ID仍", "3条岗位标识仍", 1),
    ("旧qrels包含", "旧标注集包含", 1),
    ("formal_metrics写为null", "正式指标（formal_metrics）置空", 1),
    ("diagnostic_only", "仅诊断（diagnostic_only）", 1),
    ("全文BM25", "全文检索（BM25）", 1),
    ("nDCG@10均", "前10位归一化增益均", 1),
    ("池化query-job对", "池化查询—岗位对", 1),
    ("生成A/B独立", "生成甲/乙组独立", 1),
    ("Cohen's kappa和加权kappa", "科恩一致性系数（Cohen's kappa）和加权一致性系数", 1),
    ("当前岗位ID的正式qrels", "当前岗位标识的正式标注集", 1),
    ("formal_readiness.ready=true", "正式就绪状态为真", 1),
    ("唯一ID均", "唯一标识均", 1),
    ("岗位ID有效性", "岗位标识（ID）有效性", 1),
    ("旧qrels：", "旧标注集：", 1),
    ("A/B独立随机化", "甲/乙组独立随机化", 1),
    ("kappa=null", "一致性系数为空", 1),
]


def visible_text(element: ET.Element) -> str:
    return "".join(node.text or "" for node in element.iter(f"{W}t"))


def replace_in_element(element: ET.Element, old: str, new: str) -> int:
    text_nodes = list(element.iter(f"{W}t"))
    original = "".join(node.text or "" for node in text_nodes)
    starts: list[int] = []
    cursor = 0
    while True:
        found = original.find(old, cursor)
        if found < 0:
            break
        starts.append(found)
        cursor = found + len(old)

    for start in reversed(starts):
        end = start + len(old)
        offsets: list[tuple[int, int, ET.Element]] = []
        offset = 0
        for node in text_nodes:
            node_text = node.text or ""
            offsets.append((offset, offset + len(node_text), node))
            offset += len(node_text)

        touched = [(a, b, node) for a, b, node in offsets if b > start and a < end]
        if not touched:
            raise RuntimeError(f"Unable to map replacement: {old!r}")
        first_a, _, first_node = touched[0]
        _, last_b, last_node = touched[-1]
        first_text = first_node.text or ""
        last_text = last_node.text or ""
        prefix = first_text[: start - first_a]
        suffix = last_text[len(last_text) - (last_b - end) :] if last_b > end else ""
        first_node.text = prefix + new + suffix
        if first_node.text.startswith(" ") or first_node.text.endswith(" "):
            first_node.set(XML_SPACE, "preserve")
        for _, _, node in touched[1:]:
            node.text = ""
    return len(starts)


def edit_document_xml(xml_bytes: bytes) -> tuple[bytes, dict[str, int]]:
    parser = ET.XMLParser(remove_blank_text=False, resolve_entities=False)
    root = ET.fromstring(xml_bytes, parser=parser)
    body = root.find(f"{W}body")
    if body is None:
        raise RuntimeError("word/document.xml has no body")

    in_chapter = False
    chapter_blocks: list[ET.Element] = []
    for block in list(body):
        text = visible_text(block).strip()
        if block.tag == f"{W}p" and text == "实验设计与结果":
            in_chapter = True
        if block.tag == f"{W}p" and text == "创新、应用价值与边界":
            in_chapter = False
            break
        if in_chapter:
            chapter_blocks.append(block)

    if not chapter_blocks:
        raise RuntimeError("Chapter 6 boundaries were not found")

    counts: dict[str, int] = {}
    for old, new, expected in REPLACEMENTS:
        total = sum(replace_in_element(block, old, new) for block in chapter_blocks)
        counts[old] = total
        if total != expected:
            raise RuntimeError(f"Unexpected count for {old!r}: expected {expected}, got {total}")

    return ET.tostring(root, encoding="utf-8", xml_declaration=True, standalone=True), counts


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit("usage: edit_talentmatch2_ch6.py INPUT.docx OUTPUT.docx")
    source = Path(sys.argv[1])
    output = Path(sys.argv[2])
    temp = output.with_suffix(output.suffix + ".tmp")

    with zipfile.ZipFile(source, "r") as src:
        original_xml = src.read("word/document.xml")
        edited_xml, counts = edit_document_xml(original_xml)
        with zipfile.ZipFile(temp, "w") as dst:
            for info in src.infolist():
                payload = edited_xml if info.filename == "word/document.xml" else src.read(info.filename)
                dst.writestr(copy.copy(info), payload)

    temp.replace(output)
    print("edited", output)
    for old, count in counts.items():
        print(f"{old}: {count}")


if __name__ == "__main__":
    main()
