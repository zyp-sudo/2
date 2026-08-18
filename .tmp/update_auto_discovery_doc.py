from pathlib import Path

from docx import Document
from docx.oxml.ns import qn
from docx.shared import RGBColor


SOURCE = Path("TalentMatch_项目说明书_竞赛初版.docx")
OUTPUT = Path("TalentMatch_项目说明书_竞赛初版_自动发现闭环版.docx")
NEEDLE = "基于大规模时序聚类的自动发现、稳定性验证及大模型自动定稿仍未完成"


def set_font(run, *, bold=False, color="000000"):
    run.bold = bold
    run.font.name = "Times New Roman"
    run.font.color.rgb = RGBColor.from_string(color)
    rfonts = run._element.get_or_add_rPr().get_or_add_rFonts()
    rfonts.set(qn("w:ascii"), "Times New Roman")
    rfonts.set(qn("w:hAnsi"), "Times New Roman")
    rfonts.set(qn("w:eastAsia"), "宋体")


document = Document(SOURCE)
matches = [paragraph for paragraph in document.paragraphs if NEEDLE in paragraph.text]
if len(matches) != 1:
    raise RuntimeError(f"expected one target paragraph, found {len(matches)}")

paragraph = matches[0]
for child in list(paragraph._p):
    if child.tag in {qn("w:r"), qn("w:hyperlink")}:
        paragraph._p.remove(child)

run = paragraph.add_run("【阶段完成】")
set_font(run, bold=True, color="008000")
run = paragraph.add_run(
    "大规模时序聚类自动发现与稳定性验证已闭合：对110,220行仓储输入完成去重和质量门禁，"
    "保留54,599条有效岗位，形成15,893个聚类；按多来源、多周窗口和稳定性阈值筛出3个新兴岗位候选。"
    "证据约束的大模型自动定稿、字段白名单校验与失败回退链路已实现并通过单元测试。"
)
set_font(run)
run = paragraph.add_run("【待授权】")
set_font(run, bold=True, color="C00000")
run = paragraph.add_run(
    "当前真实DeepSeek出站调用因尚未获得岗位证据外发授权而未执行成功，3个候选仍为规则草案；"
    "获得授权后可通过同一命令完成真实模型定稿，现阶段不把规则草案表述为大模型定稿结果。"
)
set_font(run)

document.save(OUTPUT)
print(OUTPUT.resolve())
