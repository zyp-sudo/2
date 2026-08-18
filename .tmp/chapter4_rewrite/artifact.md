# TalentMatch 第四章起重写执行契约

- Reference: `D:\2\TalentMatch_项目说明书_竞赛初版.docx`
- SHA-256: `90C0E36B442BBFF215442D21CFEE3E08E88C7768E55CEF66108A25BE033481D3`
- Size: 4,893,174 bytes
- Recorded page count: 42 (`docProps/app.xml`); one section.
- Render status: packaged renderer could not run because LibreOffice/soffice is not installed. Structural and image audits were completed; final visual verification will use Word COM if available, otherwise this limitation must be disclosed.
- Evidence: `.tmp/chapter4_rewrite/template-style-evidence.json`, section audit output, images audit output, and read-only package at `.tmp/chapter4_rewrite/reference_unzip`.

## Page system

- US Letter portrait, 8.50 × 11.00 inches.
- Margins: left 1.10 in, right 1.02 in, top 1.00 in, bottom 1.00 in.
- One section; no distinct first page; headers and footers linked normally.

## Typography and paragraph roles

- Body: 宋体 for East Asian text, Times New Roman for Latin text, 12 pt, black, 1.5-line spacing, 0.74 cm first-line indent, justified, 6 pt after.
- Chapter heading: 黑体 16 pt bold, 12 pt before, 8 pt after.
- Section heading: 黑体 14 pt bold, 8 pt before, 8 pt after.
- Subsection heading: 黑体 12 pt bold, 8 pt before, 8 pt after.
- Table text: 10.5 pt, Table Grid; header row bold.
- Existing document relies on direct formatting rather than Word Heading styles. The rebuild must reuse the builder's exact roles and preserve Chapters 1–3, references, and appendices.

## Figure treatment

- Inline placement only, centered.
- New figure source: `D:\2\TalentMatch_项目功能全景图_黑白.svg`; raster fallback for DOCX embedding: `.tmp\TalentMatch_项目功能全景图_黑白_预览.png`.
- Figure width must not exceed the 6.4 in usable content area.
- Caption immediately after the image, centered, 宋体 10.5 pt: `图4-1 TalentMatch 项目功能全景图`.

## Content flow and slot map

- Preserve cover, contents outline, Chapters 1–3, reference list, appendices, headers, footers, and existing media.
- Rewrite Chapter 4 through Chapter 7.
- Chapter 4 follows the five-stage business flow shown in Figure 4-1 and adds the unified semantic/data contract plus trustworthy RAG foundation.
- Chapter 5 explains advantages in reader-friendly language without claiming unmeasured algorithmic superiority.
- Chapter 6 separates deterministic regression, diagnostic holdout, retrieval/RAG evaluation, UI verification, and pending formal evaluation.
- Chapter 7 summarizes current value and gives staged next steps.
- Update the plain-text contents outline from `4.1—4.6` to `4.1—4.7`.

## Fidelity gates

- Retained reference must remain unchanged.
- Final output path must differ from the reference.
- No existing figures, references, appendices, or first-three-chapter text may be removed.
- New prose must retain technical terms but explain them in ordinary language on first use.
- Claims about trend prediction, RAG, OCR, formal qrels, score calibration, and production performance must match current project evidence.
- No placeholder text, fake production metrics, or unsupported “fully automatic” claims.
