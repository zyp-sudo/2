"""CJK + English OCR via RapidOCR (https://github.com/RapidAI/RapidOCR).

Default models are PP-OCRv6 small ONNX detectors/recognizers with mixed
Chinese and English support. Used by the resume image pipeline.
"""

from __future__ import annotations

import logging
import re
import threading
from io import BytesIO
from typing import Any

import numpy as np
from PIL import Image

logger = logging.getLogger(__name__)

_ENGINE = None
_LOCK = threading.Lock()
_NAME_BLACKLIST = re.compile(
    r"简历|个人|电话|手机|邮箱|学校|大学|公司|岗位|职位|专业|学历|工程师|经理|主管|总监|"
    r"专员|开发|前端|后端|算法|测试|运维|产品|设计|运营|技术|项目|经验|教育|工作|能力|技能"
)
_SURNAMES = (
    "李王张刘陈杨赵黄周吴徐孙马胡朱郭何罗高林郑梁谢唐许冯宋韩邓彭曹曾田萧潘袁蔡蒋余于杜叶程魏苏吕丁任卢姚钟姜崔谭陆范汪廖石金韦贾夏付方白邹孟熊秦邱江尹薛闫段雷侯龙史陶黎贺顾毛郝龚邵万钱严覃武戴莫孔沈董傅康乔文聂柳申向温樊安殷邢欧颜庄岳齐辛翟鲁褚阮童"
)


def get_engine():
    global _ENGINE
    if _ENGINE is not None:
        return _ENGINE
    with _LOCK:
        if _ENGINE is None:
            from rapidocr import RapidOCR

            _ENGINE = RapidOCR()
    return _ENGINE


def _item_from_box(text: str, box: Any, score: float) -> dict[str, Any]:
    pts = list(box) if box is not None else []
    xs = [float(p[0]) for p in pts] if pts else [0.0]
    ys = [float(p[1]) for p in pts] if pts else [0.0]
    return {
        "text": str(text or "").strip(),
        "score": float(score or 0.0),
        "x0": min(xs),
        "y0": min(ys),
        "x1": max(xs),
        "y1": max(ys),
    }


def _items_from_result(result: Any) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    if result is None:
        return items

    txts = getattr(result, "txts", None)
    boxes = getattr(result, "boxes", None)
    scores = getattr(result, "scores", None)
    if txts is not None:
        txt_list = list(txts or [])
        box_list = list(boxes) if boxes is not None else []
        score_list = list(scores) if scores is not None else [0.0] * len(txt_list)
        for idx, text in enumerate(txt_list):
            box = box_list[idx] if idx < len(box_list) else [[0, 0], [0, 0], [0, 0], [0, 0]]
            score = score_list[idx] if idx < len(score_list) else 0.0
            item = _item_from_box(text, box, score)
            if item["text"]:
                items.append(item)
        return items

    raw = result[0] if isinstance(result, (list, tuple)) and result else None
    if not raw:
        return items
    for row in raw:
        if not row or len(row) < 2:
            continue
        item = _item_from_box(row[1], row[0], row[2] if len(row) > 2 else 0.0)
        if item["text"]:
            items.append(item)
    return items


def reconstruct_lines(items: list[dict[str, Any]], page_w: float) -> tuple[str, str]:
    usable = [item for item in items if item["text"]]
    if not usable:
        return "", "unknown"

    full = [item for item in usable if (item["x1"] - item["x0"]) >= page_w * 0.68]
    full_ids = {id(item) for item in full}
    narrow = [item for item in usable if id(item) not in full_ids]

    def cx(item: dict[str, Any]) -> float:
        return (item["x0"] + item["x1"]) / 2

    def cy(item: dict[str, Any]) -> float:
        return (item["y0"] + item["y1"]) / 2

    left = [item for item in narrow if cx(item) < page_w * 0.48]
    right = [item for item in narrow if cx(item) > page_w * 0.52]
    left_ids = {id(item) for item in left}
    right_ids = {id(item) for item in right}
    is_multi = len(left) >= 2 and len(right) >= 2
    yx = lambda item: (cy(item), cx(item))

    if is_multi:
        first_y = min(cy(item) for item in narrow)
        last_y = max(cy(item) for item in narrow)
        header = sorted([item for item in full if cy(item) <= first_y], key=yx)
        footer = sorted([item for item in full if cy(item) >= last_y], key=yx)
        header_ids = {id(item) for item in header}
        footer_ids = {id(item) for item in footer}
        middle = sorted(
            [item for item in full if id(item) not in header_ids and id(item) not in footer_ids],
            key=yx,
        )
        center = sorted(
            [item for item in narrow if id(item) not in left_ids and id(item) not in right_ids],
            key=yx,
        )
        ordered = header + sorted(left, key=yx) + middle + center + sorted(right, key=yx) + footer
        layout = "multi_column"
    else:
        ordered = sorted(usable, key=yx)
        layout = "plain"
    return "\n".join(item["text"] for item in ordered), layout


def pick_header_name(items: list[dict[str, Any]], page_h: float) -> str:
    band = page_h * 0.24 if page_h else 0
    top = [item for item in items if item["y0"] <= band]
    if not top:
        top = sorted(items, key=lambda item: item["y0"])[:8]
    candidates: list[tuple[float, float, str]] = []
    for item in top:
        compact = re.sub(r"\s+", "", item["text"])[:24]
        height = item["y1"] - item["y0"]
        for match in re.finditer(r"[\u4e00-\u9fff]{2,4}", compact):
            sub = match.group(0)
            if _NAME_BLACKLIST.search(sub) or sub[0] not in _SURNAMES:
                continue
            candidates.append((height, -item["y0"], sub))
    if not candidates:
        return ""
    candidates.sort(reverse=True)
    return candidates[0][2]


def recognize_image_bytes(data: bytes, filename: str = "") -> dict[str, Any]:
    image = Image.open(BytesIO(data)).convert("RGB")
    result = get_engine()(np.array(image))
    items = _items_from_result(result)
    page_w = float(max(image.width, max((item["x1"] for item in items), default=1.0)))
    page_h = float(max(image.height, max((item["y1"] for item in items), default=1.0)))
    text, layout = reconstruct_lines(items, page_w)
    header_name = pick_header_name(items, page_h)
    head = re.sub(r"\s+", "", text[:48])
    if header_name and header_name not in head:
        text = f"{header_name}\n{text}"
    scores = [item["score"] for item in items if item["score"]]
    mean_score = sum(scores) / len(scores) if scores else 0.0
    return {
        "engine": "rapidocr",
        "text": text,
        "layout": layout,
        "confidence": round(mean_score, 4),
        "headerName": header_name,
        "lines": [
            {
                "text": item["text"],
                "score": round(item["score"], 4),
                "x0": round(item["x0"], 1),
                "y0": round(item["y0"], 1),
                "x1": round(item["x1"], 1),
                "y1": round(item["y1"], 1),
            }
            for item in items
        ],
    }
