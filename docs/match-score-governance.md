# 匹配分数校准、招聘结果关联与公平性审计

## 实现范围

`scripts/evaluate_match_governance.py` 提供可复现的离线治理管线：

- 将冻结版本的规则分与合法获得的面试、Offer 或录用结果按评估记录关联；
- 使用候选人级确定性 80/20 留出集拟合等距回归映射，并报告 Brier 分数、期望校准误差、校准曲线和 AUC；
- 对显式提供且已去标识化的 `group_*` 字段报告选择率、四分之五比率、机会均等差异、假阳性率和置信区间；
- 样本量、正负样本或群体人数不足时返回 `insufficient_*`，不输出“已校准”或“公平”的结论。

在线计分使用 `required_preferred_weighted_coverage_v2`：必备技能覆盖分最高 90 分，加分技能最高 10 分；没有配置加分项的岗位仍按 100 分制计算必备技能覆盖。规则会过滤英文子串误命中、中英文否定表达、学习计划和求职意向等非能力证据。配套 12 类困难样本回归当前全部通过，报告位于 `outputs/match_engine_hard_cases.json`。该结果是策划对抗样例回归，不是独立样本准确率。

敏感属性不得从姓名、照片或简历文本中推断，也不得进入匹配评分。群体字段只能用于经过授权的离线聚合审计，报告不能替代法律审查或人工复核。

## 输入

模板位于 `data/benchmarks/match_governance_template.csv`。`outcome` 接受：

- 正例：`hired`、`offered`、`1`；
- 负例：`rejected`、`0`；
- 撤回、待定和缺失结果不进入结果校准。

每条结果需保留 `outcome_observed_at` 和 `outcome_source`。校准必须在同一 `score_version` 内进行；输入混有多个版本时程序会阻断计算，需通过 `--score-version` 明确选择冻结版本。

Web 网关提供以下登录后接口完成真实结果关联：

- `PUT /api/assessments/:id/outcome`：记录结果、观察时间和来源；
- `GET /api/assessments/governance-export`：导出去标识化评估分与结果，不包含姓名或敏感属性。

结果时间不得早于评估时间。群体属性应在独立审计环境中按授权关联，不能写回简历或用于在线评分。

## 运行

```powershell
python scripts/evaluate_match_governance.py `
  --input data/benchmarks/match_governance_template.csv `
  --output outputs/match_governance_report.json `
  --score-version required_preferred_weighted_coverage_v2 `
  --protected group_gender,group_age_band
```

默认至少需要 100 条已关联结果，且正负样本各不少于 20 条；每个公平性比较群体至少需要 30 条记录。这些是工程阻断阈值，不代表统计结论已经充分。

当前模板没有真实结果记录，`outputs/match_governance_report.json` 因此返回 `no_records`。这证明样本门禁生效，但不能提供 Brier、ECE、AUC 或公平性结论。
