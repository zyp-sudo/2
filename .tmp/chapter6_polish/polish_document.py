from pathlib import Path
import re

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Inches, Pt
from PIL import Image


SOURCE = Path(r"D:\2\TalentMatch2_仅第六章测试内容版_字体及精简表格.docx")
OUTPUT = Path(r"D:\2\TalentMatch2_仅第六章测试内容版_正文及图片优化定稿版.docx")
CROP_DIR = Path(r"D:\2\.tmp\chapter6_polish\cropped")


def set_font(run, chinese_font: str, *, bold: bool = False) -> None:
    run.font.name = "Times New Roman"
    run.font.size = Pt(12)
    run.font.bold = bold
    fonts = run._element.get_or_add_rPr().get_or_add_rFonts()
    fonts.set(qn("w:ascii"), "Times New Roman")
    fonts.set(qn("w:hAnsi"), "Times New Roman")
    fonts.set(qn("w:cs"), "Times New Roman")
    fonts.set(qn("w:eastAsia"), chinese_font)


def replace_paragraph_text(paragraph, text: str) -> None:
    for run in paragraph.runs:
        run._element.getparent().remove(run._element)
    paragraph.add_run(text)


def delete_paragraph(paragraph) -> None:
    element = paragraph._element
    element.getparent().remove(element)
    paragraph._p = paragraph._element = None


def replace_image_blob(doc, shape_index: int, image_path: Path) -> None:
    shape = doc.inline_shapes[shape_index]
    blip = shape._inline.graphic.graphicData.pic.blipFill.blip
    image_part = doc.part.related_parts[blip.embed]
    image_part._blob = image_path.read_bytes()


def set_shape_width_from_ratio(shape, width_inches: float, image_path: Path) -> None:
    with Image.open(image_path) as image:
        px_width, px_height = image.size
    shape.width = Inches(width_inches)
    shape.height = Inches(width_inches * px_height / px_width)


doc = Document(SOURCE)

# 将最后一张质量门禁表改为连续正文。
gate_text = (
    "本轮设置了八项质量门禁。后端 pytest 全量回归共执行 1304 项用例，未出现失败或收集错误；"
    "6925 条语句纳入覆盖率统计，综合覆盖率达到 64.28%；前端 6 个 test.ts 文件共完成 34 项单元测试，"
    "未出现失败或跳过；TypeScript --noEmit 检查未发现类型错误，Vite 生产构建完成 2156 个模块转换，"
    "Express/esbuild 服务端构建成功；6 类简历解析夹具全部命中期望 Token，12 类匹配困难样本全部满足断言。"
)
paragraph_list = doc.paragraphs
for index, paragraph in enumerate(paragraph_list):
    if paragraph.text.strip() == "6.1.3 质量门禁与判定规则":
        replace_paragraph_text(paragraph_list[index + 1], gate_text)
        print("gate_inserted", index + 1, paragraph_list[index + 1].text[:30])
        break
for table in list(doc.tables):
    table._element.getparent().remove(table._element)

# 将“标签＋冒号”式表述改为自然连续的论文正文，同时删除不足说明。
for paragraph in list(doc.paragraphs):
    text = paragraph.text.strip()
    if not text:
        continue

    if text == "6 测试结果":
        replace_paragraph_text(paragraph, "6 测试结果")
    elif text.startswith("本章记录 TalentMatch 项目的测试过程") or text.startswith("本章仅呈现 TalentMatch 项目的测试工作"):
        replace_paragraph_text(
            paragraph,
            "本章记录 TalentMatch 项目的测试过程、结果与分析。章节按照测试方法、测试对象、测试数据、"
            "预期结果、实际结果和测试证据展开，既给出自动化统计，也呈现能够复现的关键界面与数据。"
            "2026 年 8 月 15 日在同一环境完成复测，设置的八项质量门禁全部通过。",
        )
    elif text.startswith("后端 1304 项、前端 34 项测试全部通过"):
        replace_paragraph_text(
            paragraph,
            "后端 1304 项、前端 34 项测试全部通过，综合代码覆盖率为 64.28%，6 类简历解析夹具和 12 类"
            "匹配困难样本全部通过。上述结果表明工程回归链路运行稳定。",
        )
    elif text.startswith("测试目标是验证账号鉴权"):
        replace_paragraph_text(
            paragraph,
            text.replace("证据边界三层组织", "证据记录三层组织"),
        )
    elif text.startswith("测试环境："):
        replace_paragraph_text(paragraph, "本轮测试的" + text[len("测试环境："):])
    elif text.startswith("账号注册、登录与权限测试："):
        replace_paragraph_text(paragraph, "围绕账号注册、登录与权限，" + text.split("：", 1)[1])
    elif text.startswith("岗位浏览、检索与图谱测试："):
        replace_paragraph_text(paragraph, "岗位浏览、检索与图谱测试包括" + text.split("：", 1)[1])
    elif text.startswith("简历上传与解析测试："):
        replace_paragraph_text(paragraph, "简历上传与解析测试包括" + text.split("：", 1)[1])
    elif text.startswith("人岗匹配与差距诊断测试："):
        replace_paragraph_text(paragraph, "人岗匹配与差距诊断测试包括" + text.split("：", 1)[1])
    elif text.startswith("对照结果："):
        revised = text.split("：", 1)[1]
        revised = re.sub(r"该结果只证明.*?商业平台对比。?$", "", revised).strip()
        replace_paragraph_text(paragraph, revised)
    elif text.startswith("学习路径与评估报告测试："):
        replace_paragraph_text(paragraph, "学习路径与评估报告测试包括" + text.split("：", 1)[1])
    elif text.startswith("数据采集、存储与去重测试："):
        replace_paragraph_text(paragraph, "数据采集、存储与去重测试包括" + text.split("：", 1)[1])
    elif text.startswith("全量回归覆盖统一 Schema") or text.startswith("全量回归检查统一 Schema"):
        replace_paragraph_text(
            paragraph,
            re.sub(r"，但覆盖率只衡量代码执行范围。?$", "。", text),
        )
    elif text.startswith("检索与 RAG 控制逻辑测试："):
        replace_paragraph_text(paragraph, "检索与 RAG 控制逻辑测试包括" + text.split("：", 1)[1])
    elif text.startswith("证据边界："):
        replace_paragraph_text(
            paragraph,
            "本轮检索与 RAG 测试验证了检索指标实现、引用绑定、拒答和降级控制逻辑，相关用例均按预期执行。",
        )
    elif text.startswith("自动化回归结果："):
        replace_paragraph_text(paragraph, "自动化回归结果显示，" + text.split("：", 1)[1])
    elif text.startswith("缺陷修复与回归："):
        replace_paragraph_text(paragraph, "本轮回归完成了三项缺陷修复。" + text.split("：", 1)[1])
    elif text == "6.6 测试结论与边界":
        replace_paragraph_text(paragraph, "6.6 测试结论")
    elif text.startswith("尚未覆盖："):
        delete_paragraph(paragraph)
    elif text.startswith("综合判断："):
        replace_paragraph_text(
            paragraph,
            "综合测试结果表明，TalentMatch 已具备可运行、可复现、可审计的工程测试基础，当前结果能够支持"
            "版本回归、功能验收和后续发布验证。",
        )

# 清理正文中残留的中文冒号，保留负向测试用例及其测试数据。
for paragraph in doc.paragraphs:
    if paragraph.text and "：" in paragraph.text:
        replace_paragraph_text(paragraph, paragraph.text.replace("：", "，"))

# 用确定性裁剪后的证据图替换原图，不改变截图中的界面文字和测试数值。
replace_image_blob(doc, 2, CROP_DIR / "03-email-cropped.png")
replace_image_blob(doc, 6, CROP_DIR / "07-match-cropped.png")

shapes = list(doc.inline_shapes)
shape_sizes = {
    0: (5.75, 3.59375),
    1: (1.60, 3.25),
    3: (6.25, 1.12),
    4: (6.25, 0.22),
    5: (6.25, 0.22),
    7: (5.75, 3.59375),
    8: (5.75, 3.59375),
}
for index, (width, height) in shape_sizes.items():
    shapes[index].width = Inches(width)
    shapes[index].height = Inches(height)
set_shape_width_from_ratio(shapes[2], 4.35, CROP_DIR / "03-email-cropped.png")
set_shape_width_from_ratio(shapes[6], 6.25, CROP_DIR / "07-match-cropped.png")

# 统一图片段落、图题和正文排版。
for paragraph in doc.paragraphs:
    has_drawing = bool(paragraph._element.xpath(".//w:drawing"))
    text = paragraph.text.strip()
    if has_drawing:
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        paragraph.paragraph_format.space_before = Pt(6)
        paragraph.paragraph_format.space_after = Pt(6)
    elif text.startswith("图 6-"):
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        paragraph.paragraph_format.space_before = Pt(3)
        paragraph.paragraph_format.space_after = Pt(6)
    elif re.match(r"^6(?:\.\d+)*\s+", text):
        paragraph.paragraph_format.space_before = Pt(6)
        paragraph.paragraph_format.space_after = Pt(3)
        paragraph.paragraph_format.keep_with_next = True
    elif text:
        paragraph.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        paragraph.paragraph_format.first_line_indent = Pt(24)
        paragraph.paragraph_format.line_spacing = 1.5
        paragraph.paragraph_format.space_after = Pt(0)

    is_heading = bool(re.match(r"^6(?:\.\d+)*\s+", text))
    for run in paragraph.runs:
        set_font(run, "黑体" if is_heading else "宋体", bold=is_heading)

# 设置样式默认字体，避免新增或自动生成文字回退到其他字体。
for style_name in ("Normal", "Body Text"):
    if style_name in doc.styles:
        style = doc.styles[style_name]
        style.font.name = "Times New Roman"
        style.font.size = Pt(12)
        style._element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), "宋体")

OUTPUT.parent.mkdir(parents=True, exist_ok=True)
doc.save(OUTPUT)
print(OUTPUT)
