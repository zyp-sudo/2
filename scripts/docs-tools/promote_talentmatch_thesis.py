from pathlib import Path
import shutil


FINAL_DIR = Path(__file__).resolve().parents[2] / "docs" / "final"
QA_DOCX = FINAL_DIR / "TalentMatch_thesis_QA.docx"
QA_PDF = FINAL_DIR / "TalentMatch_thesis_QA.pdf"
FINAL_DOCX = FINAL_DIR / "TalentMatch_岗位能力图谱与人才智能匹配平台_总体技术文档_大论文版.docx"
FINAL_PDF = FINAL_DIR / "TalentMatch_岗位能力图谱与人才智能匹配平台_总体技术文档_大论文版.pdf"


def main() -> None:
    shutil.copy2(QA_DOCX, FINAL_DOCX)
    shutil.copy2(QA_PDF, FINAL_PDF)
    print(FINAL_DOCX)
    print(FINAL_PDF)


if __name__ == "__main__":
    main()
