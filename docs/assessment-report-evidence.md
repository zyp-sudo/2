# 评估报告导出实现与验收证据

## 已实现能力

- 统一报告模型汇总目标岗位、数据时间、简历解析状态、匹配总分、维度分、命中证据、关键缺口、风险提示、学习建议和辅助评估声明。
- 单份报告支持 PDF 与 DOCX；批量接口可将最多 50 条评估记录合并为同一格式文件。
- 默认使用 `redacted` 隐私模式，候选人姓名替换为匿名展示名和不可逆报告引用，邮箱、手机、固话、身份证号及证据片段中的同类内容均执行脱敏。
- 生成前执行必需字段清单校验和隐私残留扫描；下载响应使用 `private, no-store`、`nosniff`，并返回报告数量、隐私模式与生成耗时。
- 简历上传产生的解析器、页数、OCR、布局和质量状态随评估记录持久化；旧记录缺少审计元数据时，报告明确显示 `text_saved_without_parse_audit`，不伪造解析成功状态。
- 报告醒目标注“仅作为辅助评估材料”，不输出自动录用结论或职业资格证明。

## 接口

```text
GET  /api/assessments/:id/report?format=pdf|docx&privacy=redacted|internal
POST /api/assessments/reports/batch
```

批量请求示例：

```json
{
  "ids": ["assessment-id-1", "assessment-id-2"],
  "format": "pdf",
  "privacy": "redacted"
}
```

两个接口均限定为当前登录用户的评估记录；发现记录越权、字段缺失或脱敏残留时会阻断下载。

PDF 生成需要可嵌入的中文字体。Windows 会自动发现微软雅黑或 Noto Sans SC；Web 容器安装 `fonts-noto-cjk`。其他部署环境可通过 `REPORT_FONT_PATH` 显式指定字体文件，缺少中文字体时接口会阻断生成而不是输出缺字报告。

## 自动化与性能验收

`npm run test:assessment-report` 包含 5 项专项测试：

1. 必需字段完整性和辅助决策声明；
2. 姓名、邮箱、手机号及证据片段脱敏；
3. DOCX 可读性、章节完整性和敏感信息残留；
4. PDF 文件结构和中文字体嵌入；
5. 最大 50 份报告的批量 DOCX+PDF 生成性能。

当前环境中 5/5 通过，50 份 DOCX 与 PDF 并行生成约 384 ms，低于 10 秒工程验收阈值。该数据是本机确定性回归结果，生产容量仍应结合部署 CPU、并发数、字体文件和存储性能进行压测。

## 产物与视觉检查

- `outputs/assessment-reports/TalentMatch_评估报告_脱敏样例.docx`
- `outputs/assessment-reports/TalentMatch_评估报告_脱敏样例.pdf`
- `outputs/assessment-reports/TalentMatch_评估报告_脱敏样例.audit.json`

DOCX 经 Word 后台导出为两页 QA PDF并逐页检查；服务器直接生成的 PDF 为一页。两种格式均未出现中文缺字、文本截断、表格溢出或页脚错位。结构化复核确认规定字段齐全，姓名、邮箱、手机号和个人作者元数据无残留。

## 验收边界

字段、隐私和本机批量性能的工程验收已经完成。报告结论的业务有效性仍继承匹配模型自身的评测边界；导出成功不等于评分已获得真实招聘结果校准，也不能替代人工招聘决策。
