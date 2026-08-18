from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Pt


SOURCE = Path(r"D:\2\TalentMatch2_仅第六章测试内容版_正文及图片优化定稿版.docx")
OUTPUT = Path(r"D:\2\TalentMatch2_仅第六章测试内容版_测试环境修订版.docx")
OLD_START = "本轮测试的操作系统为 Windows 11"
NEW_TEXT = (
    "本轮测试在统一的本地开发环境中完成，前端、后端及自动化测试使用相同的代码版本、依赖配置和测试数据。"
    "测试过程中同步记录运行日志、测试报告和界面截图，用于复核各项功能的执行过程与实际结果，从而保证"
    "本章测试内容具有一致性和可复现性。"
)


doc = Document(SOURCE)
matched = 0
for paragraph in doc.paragraphs:
    if paragraph.text.strip().startswith(OLD_START):
        for run in list(paragraph.runs):
            run._element.getparent().remove(run._element)
        run = paragraph.add_run(NEW_TEXT)
        run.font.name = "Times New Roman"
        run.font.size = Pt(12)
        fonts = run._element.get_or_add_rPr().get_or_add_rFonts()
        fonts.set(qn("w:ascii"), "Times New Roman")
        fonts.set(qn("w:hAnsi"), "Times New Roman")
        fonts.set(qn("w:cs"), "Times New Roman")
        fonts.set(qn("w:eastAsia"), "宋体")
        paragraph.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        paragraph.paragraph_format.first_line_indent = Pt(24)
        paragraph.paragraph_format.line_spacing = 1.5
        paragraph.paragraph_format.space_after = Pt(0)
        matched += 1

if matched != 1:
    raise RuntimeError(f"Expected exactly one environment paragraph, found {matched}")

doc.save(OUTPUT)
print(OUTPUT)
