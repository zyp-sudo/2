# TalentMatch 546 条岗位冻结快照竞赛评测证据包

## 结论先行

本包已建立统一、离线、确定性评测入口，并在同一组查询、同一 546 条候选全集和同一指标定义下运行 5 类方法与 4 组消融。现有人工标签不能支持正式竞赛结论：旧 qrels 共 40 条，其中 37 条岗位 ID 已不在当前快照；4 个查询中有 2 个没有任何存续标签；元数据仅声明 1 名标注者。因此 `formal_metrics` 保持为 `null`，所有现有数值均标记为诊断值。

## 一键运行

在项目根目录执行：

```powershell
& "C:\Users\34254\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe" scripts\run_competition_evaluation.py --output-dir outputs\competition_evidence_546
```

如果本机已正确安装项目支持的 Python 3.11-3.12，也可执行：

```powershell
python scripts\run_competition_evaluation.py --output-dir outputs\competition_evidence_546
```

运行器会验证岗位数必须为 546、审计全部 qrels 岗位 ID、生成逐案例排名、诊断指标、消融结果、失败案例和随机化标注池。排序用 `score desc, job_record_id asc` 固定破同分，随机种子为 `20260812`。

## 方法边界

- 关键词：查询短语与中英文词元的字段加权命中。
- 全文检索：离线 BM25，避免依赖外部 Elasticsearch 状态。
- 向量检索：项目现有离线回退思想对应的 128 维 SHA-256 特征哈希向量。它不是预训练语义向量，不能被表述为大模型语义检索。
- 图谱增强：BM25 与 `role -> requires -> skill` 图谱信号融合。
- 当前混合方法：BM25、哈希向量、图谱、证据覆盖与规则层融合，并对证据不足结果施加确定性约束。

## 文件说明

- `freeze_manifest.json`：Git 版本、工作树状态、输入计数、SHA-256 与依赖关系。
- `evaluation_report.json`：正式就绪状态、诊断汇总、逐查询指标。
- `per_case_results.jsonl`：全部 4 查询 × 9 配置 × 546 候选的逐案例结果和分信号。
- `qrel_id_audit.csv`：每个标注岗位 ID 的存续检查；过期项未进入任何指标。
- `failure_cases.csv` / `failure_analysis.md`：失败个案与分类口径。
- `summary_metrics.csv` / `ablation_metrics.csv`：可直接引用的诊断汇总表，均带状态边界。
- `evaluation_summary.xlsx` / `evaluation_summary.png`：汇总工作簿与图表。
- `annotation/`：双人独立随机化标注表、说明、仲裁模板；当前没有声称完成双人标注。
- `output_hashes.json`：证据包文件哈希。
- `package_manifest.json` / `TalentMatch_竞赛评测证据包_546.zip`：最终提交清单与压缩包。

如更新了说明书或工作簿，最后执行以下命令刷新哈希并重新封装：

```powershell
python scripts\finalize_competition_evidence.py --evidence-dir outputs\competition_evidence_546
```

## 正式评测最小补充方案

1. 将 `annotation/annotator_A.xlsx` 与 `annotation/annotator_B.xlsx` 分别交给两位互不查看对方结果的标注者。
2. 完成 369 个池化 query-job 对的 0-3 级相关性、证据充分性和简短理由；不得参考任何方法分数或机器排名。
3. 分别导出 CSV 后运行 `scripts/check_annotation_agreement.py`；对分歧交由第三人仲裁。
4. 生成只包含当前 546 条岗位 ID 的正式 qrels，元数据写明两位标注者和仲裁状态，再重跑统一入口。
5. 只有 `formal_readiness.ready=true` 且 `formal_metrics` 非空时，才可把方法优越性与消融贡献写入说明书。

## 依赖

核心评测只使用 Python 标准库与项目内 `scripts.job_taxonomy`。图表/工作簿使用 Codex 桌面应用固定版本的 `@oai/artifact-tool` 生成；DOCX 更新使用固定 Python 文档运行时并通过逐页渲染核验。
