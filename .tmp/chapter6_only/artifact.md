# TalentMatch 第六章独立文档执行约定

- Reference: `D:\2\TalentMatch2_第六章测试完善版.docx`
- Reference SHA-256: `6567F783560E21B64D2EEE8E46D6BABE9243D730C5D128BAEBDDD102F809CFB4`
- Reference render: `D:\2\.tmp\chapter6-final-render-v3`，58 页，已逐页检查。
- Reference structure evidence: `D:\2\.tmp\chapter6_only\template-style-evidence.json`；1 个纵向 Letter section。

## Page system

- Letter portrait, 8.50 x 11.00 inches.
- Margins: left 1.10, right 1.02, top 1.00, bottom 1.00 inches.
- Single column, no first-page header variant.

## Typography and components

- Chapter title: source-derived black bold hierarchy, Chinese font SimSun, 18 pt.
- Section headings: black bold, 15 pt; subsection headings: black bold, 12 pt.
- Body: SimSun for Chinese, Times New Roman for Latin, 11 pt, justified, 1.5 line spacing, first-line indent.
- Tables: repeated blue header band, explicit DXA geometry, 8.5-9 pt body, vertically centered cells, no fixed row height.
- Figures: centered screenshots no wider than 6.0 inches, caption centered in 9 pt SimSun, kept with the figure.
- Evidence-boundary notes: pale blue paragraph shading with left accent border.

## Content flow and slots

1. `6 项目测试`: opening purpose, scope, date, evidence statement.
2. `6.1 测试方案与环境`: environment, acceptance gates, evidence policy.
3. `6.2 功能测试内容`: concrete authentication, job/graph, resume parsing, matching, learning/report test cases.
4. `6.3 数据与算法测试内容`: collection, ETL, graph, retrieval/RAG control cases.
5. `6.4 自动化回归与构建结果`: backend/frontend/build/coverage results and screenshots.
6. `6.5 缺陷修复与回归闭环`: defects discovered, changes and verification.
7. `6.6 测试结论与边界`: supported conclusions and items not tested.

All content outside chapter 6 is intentionally removed by explicit user request. The original reference remains unchanged. The output must contain only chapter 6 and must include concrete inputs/actions, expected results, actual results and conclusions.

## Fidelity gates

- Preserve the reference page size, margins, restrained thesis-like black hierarchy and Chinese body typography.
- Preserve the three existing evidence screenshots and captions.
- Do not claim production load capacity, formal RAG accuracy, hiring outcome accuracy or full browser/WCAG coverage.
- Render every output page and verify no table clipping, image overflow, broken glyphs or orphan captions.
