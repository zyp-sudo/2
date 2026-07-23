# TalentMatch 文档导航

项目安装、启动和服务地址统一以仓库根目录 [`README.md`](../README.md) 为准。这里按用途整理设计、运行和验证资料。

## 产品与架构

- [`project-master-plan.md`](project-master-plan.md)：项目目标、建设原则与整体规划
- [`requirements-summary.md`](requirements-summary.md)：需求范围与评分导向
- [`architecture.md`](architecture.md)：系统分层、组件和数据流
- [`mvp-scope.md`](mvp-scope.md)：当前可验收能力与明确降级项

## 数据与运行

- [`data-pipeline.md`](data-pipeline.md)：采集、ETL 与知识图谱脚本
- [`etl-governance.md`](etl-governance.md)：数据治理和质量评分
- [`storage-runtime.md`](storage-runtime.md)：MySQL、Elasticsearch 与 Neo4j 接入
- [`storage/data_storage_design.md`](storage/data_storage_design.md)：数据存储设计
- [`match-ai-api.md`](match-ai-api.md)：匹配 AI 接口约定
- [`score-calibration-proposal.md`](score-calibration-proposal.md)：匹配评分校准方案
- [`competition-evaluation-guide.md`](competition-evaluation-guide.md)：赛事评测方法

## 验收与审计报告

- [`reports/delivery-verification.md`](reports/delivery-verification.md)：整体交付链路验证
- [`reports/frontend-final-acceptance-2026-07-18.md`](reports/frontend-final-acceptance-2026-07-18.md)：前端最终验收
- [`reports/competition-ui-acceptance.md`](reports/competition-ui-acceptance.md)：赛事前端专项验收
- [`reports/p1-remediation.md`](reports/p1-remediation.md)：P1 修复与 Cleanroom 验证
- [`reports/project-completion-audit.md`](reports/project-completion-audit.md)：数据规模、质量与指标审计

`merge/` 保存数据采集模块的合并决策和阶段门禁记录，属于维护过程资料。
