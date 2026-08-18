# DS-M00 合并基线审计报告

> 阶段：DS-M00 / P0——合并工程总控与基线审计
> 审计日期：2026-07-20
> 审计人：P0 审计负责人（自动化）
> 状态：已完成

## 1. 审计标识

| 项目 | 值 |
| --- | --- |
| 工作目录 | `F:\20260706\talentmatch` |
| Git 根目录 | `F:/20260706/talentmatch` |
| 当前分支 | `merge/data-collection-p0-audit-20260720`（P0 审计专用分支） |
| HEAD | `23554cdc2821515824968d1984f02a4f44214829` |
| 最后提交 | `2026-07-20 15:20:35 +0800` — `7/20/15:20` |
| 初始工作树状态 | **干净**（无未提交变更） |
| 审计分支创建方式 | `git switch -c merge/data-collection-p0-audit-20260720`（从 main） |

## 2. 环境基线

| 工具 | 版本 | 状态 |
| --- | --- | --- |
| Python | 3.12.10 | 可用 |
| Node.js | v24.18.0 | 可用 |
| npm | 11.16.0 | 可用 |
| Java | 21.0.11 LTS | 可用 |
| Docker Engine | 29.4.3 | **daemon 未运行** |
| Docker Compose | v5.1.3 | 可用（config 校验通过） |

## 3. 技术栈识别

### 当前运行技术栈（正式入口）

| 层 | 技术 | 端口 | 说明 |
| --- | --- | --- | --- |
| 前端 | React 19 + TypeScript + Vite + Express | 3000 | `talentmatch-frontend/` |
| Python API | FastAPI + Pydantic + SQLAlchemy | 8080 | `app/` |
| Java 服务 | JDK 21 HTTP Server | 8081 | `backend/` |
| 业务数据库 | MySQL 8.4 | 3307 | `job_kg` |
| 搜索引擎 | Elasticsearch 8.13.4 | 9200 | `job_index` |
| 知识图谱 | Neo4j 5.26 Community | 7474/7687 | 岗位-技能-能力 |
| 向量数据库 | Milvus 2.6.19 | 19530/9091 | 人才向量检索 |
| 交换格式 | CSV（采集/ETL 交换层） | — | `data/` 目录 |

### 目标技术栈（尚未落地的后续路线）

| 模块 | 目标技术 | 当前状态 |
| --- | --- | --- |
| 数据采集 | Scrapy + Playwright | 当前使用 `urllib` + `requests` 适配器 |
| NLP | HanLP / LAC + DeepSeek API | `job_taxonomy.py` 规则提取 + DeepSeek dry-run |
| RAG | LangChain + ChromaDB | ChromaDB 数据已生成，无运行时检索链 |
| 前端 | React 19 + TypeScript | **已落地**（唯一正式入口） |
| 图谱可视化 | AntV G6 / ECharts | 待接入 |
| 简历解析 | Tesseract.js / pdf-parse / Mammoth | 当前版本已支持文本型与扫描/混合 PDF、DOCX、图片，并内置中英文 OCR 模型；正式大样本准确率待双人标注评测 |

## 4. F 项目目录与关键模块职责

```text
app/                    FastAPI 应用、API 路由、数据访问、服务层
  api/routes/           search, analysis, auth, admin, storage, vectors, AI hub
  services/             es_client, sync_service, storage_runtime, competition_core
  models/               SQLAlchemy ORM: company, job, skill, user, resume, match_result
  core/                 config.py (Settings), security, middleware
backend/                Java 分析服务 (com.xh202621)
talentmatch-frontend/   正式 React + TypeScript 前端 + Express 网关
scripts/                采集 (crawl_jobs_100k.py, crawl_tencent_jobs.py),
                        ETL (etl_unify_jobs.py), 图谱 (build_knowledge_graph.py),
                        流水线 (build_full_pipeline.py), 初始化 (bootstrap_storage.py),
                        导出 (export_architecture_artifacts.py),
                        验证 (verify_storage_counts.py), 技能分类 (job_taxonomy.py)
data/                   CSV/JSON 交换数据、ETL 产物、KG 产物、warehouse DDL/导入脚本
tests/                  Python 自动化测试 (29 个测试文件)
docs/                   架构、治理、MVP 范围、存储设计
deploy/                 竞赛部署配置 (.env.example)
```

## 5. 数据基线

### 5.1 记录计数

| 数据文件 | 记录数 | 参考值 | 差异 |
| --- | --- | --- | --- |
| `collected_jobs.csv` | 546 | 546 | 一致 |
| `collected_job_skills.csv` | 1522 | — | — |
| `unified_jobs.csv` | 546 | 546 | 一致 |
| `unified_job_skills.csv` | 1527 | 1527 | 一致 |
| `data_quality_report.csv` | 4（按来源聚合） | — | — |
| `job_candidate_scores.csv` | 1092 | — | — |
| `collected_sources.csv` | 4（活跃来源） | — | — |

### 5.2 来源分布

| 来源 | 记录数 | 参考值 | 差异 |
| --- | --- | --- | --- |
| Tencent Careers | 250 | 250 | 一致 |
| Meituan Careers | 250 | 250 | 一致 |
| Huawei Careers | 36 | 36 | 一致 |
| Baidu Careers | 10 | 10 | 一致 |
| **合计** | **546** | **546** | **一致** |

### 5.3 来源类型分布

| 来源类型 | 记录数 |
| --- | --- |
| `official_enterprise_api` | 536 (Tencent + Meituan + Huawei) |
| `official_enterprise_site` | 10 (Baidu) |

### 5.4 质量等级分布

| 等级 | 记录数 | 参考值 | 差异 |
| --- | --- | --- | --- |
| A (≥85) | 535 | 535 | 一致 |
| B (70-84) | 11 | 11 | 一致 |
| C (55-69) | 0 | — | — |
| D (<55) | 0 | — | — |

### 5.5 关键文件 SHA-256

| 文件 | SHA-256 | 大小 |
| --- | --- | --- |
| `data/collected_jobs.csv` | `c7f5864c...1b7d203b` | 831,320 B |
| `data/collected_job_skills.csv` | `fd36cb35...1cb1dcc4` | 1,925,976 B |
| `data/collected_sources.csv` | `67e27266...1bc246f4` | 810 B |
| `data/etl/unified_jobs.csv` | `29666a92...06563590` | 1,819,094 B |
| `data/etl/unified_job_skills.csv` | `3e817030...53e20204` | 1,865,795 B |
| `data/etl/data_quality_report.csv` | `83d2a454...512e0f4` | 706 B |
| `data/kg/nodes.csv` | `c8401c01...8d77904c` | 176,087 B |
| `data/kg/edges.csv` | `6da996d7...e4883af7` | 376,888 B |
| `data/warehouse/mysql_schema.sql` | `26d30e24...d536451c` | 3,900 B |

### 5.6 Manifest 对账

| Manifest | 声称记录数 | 当前实际记录数 | 差异 | 原因 |
| --- | --- | --- | --- | --- |
| `collection_report.json` | 546 | 546 | 一致 | 2026-07-20 生成 |
| `etl_manifest.json` | unified: 546, skill: 1527 | 546 / 1527 | 一致 | 2026-07-20 生成 |
| `kg_manifest.json` | job_records_read: **55110**, nodes: 907, edges: 1806 | unified_jobs: 546 | **54564 差异** | 2026-07-15 旧数据集 |
| `architecture_manifest.json` | jobs: **55110**, skill_evidence: 69291 | unified_jobs: 546 | **54564 差异** | 2026-07-15 旧数据集 |

**关键差异说明**：KG manifest 和 architecture manifest 的生成日期为 2026-07-15，引用了当时存在的 55110 条记录。当前采集基线（2026-07-20）仅有 546 条。旧 KG 产物（nodes/edges）仍基于 55110 条数据集构建。此差异不是数据错误，而是采集范围变更（从大规模全量采集收缩到四个活跃来源）导致的历史快照不一致。

**未决事项（明确排除在 P1 之外）**：
- 546 条是当前真实岗位契约基线（四个活跃来源，数据经真实性审计）。
- 55,110 条是 2026-07-15 旧 manifest 声称的历史快照——其来源组成、真实性验证和去重状态未在 P0 证明，**不得自动恢复为当前基线**。
- **DS-M01A / DS-M01B 禁止重建 KG、恢复旧数据或选择数据基线**。任何重建必须满足全部前置条件：（1）来源真实性经独立确认；（2）用户明确授权；（3）在适当后续阶段（DS-M06A 或更晚）执行。
- **不得通过修改数据来掩盖此差异**。

### 5.7 数据真实性审计

- `collected_jobs.csv`：未发现 `example.com`、`mock`、`synthetic`、`demo` 关键词。
- `unified_jobs.csv`：未发现上述污染关键词。
- `unified_job_skills.csv`：未发现污染。
- F 数据文件中的 `source_url` 字段包含真实企业域名（`careers.tencent.com`、`zhaopin.meituan.com`、`career.huawei.com`、`talent.baidu.com`）。
- `source_registry.csv` 与 `collected_sources.csv` 来源名称和来源 ID 一致。
- `collection_report.json` 的 `source_counts` 与 `collected_jobs.csv` 实际计数一致。
- 结论：**F 项目的 546 条生产数据未受 demo/mock/synthetic 污染**。

### 5.8 与计划参考值的差异汇总

| 指标 | 当前值 | 参考值 | 差异 | 解释 |
| --- | --- | --- | --- | --- |
| Git HEAD | `23554cdc` | `23554cdc` | 一致 | — |
| 真实岗位数 | 546 | 546 | 一致 | — |
| Tencent | 250 | 250 | 一致 | — |
| Meituan | 250 | 250 | 一致 | — |
| Huawei | 36 | 36 | 一致 | — |
| Baidu | 10 | 10 | 一致 | — |
| 统一岗位数 | 546 | 546 | 一致 | — |
| 统一技能证据 | 1527 | 1527 | 一致 | — |
| 质量 A | 535 | 535 | 一致 | — |
| 质量 B | 11 | 11 | 一致 | — |
| E Python 源文件 | 25 个 `.py` 文件（含 `__init__.py`） | 25 | 一致 | 经 `Get-ChildItem` 实测确认 |

## 6. 测试与构建基线

### 6.1 Python 测试

| 项目 | 结果 |
| --- | --- |
| 命令 | `python -m pytest` |
| 退出码 | 1（1 失败） |
| 耗时 | 52.21s |
| 通过 | 364 |
| 失败 | 1 |
| 跳过 | 0 |
| 覆盖率 | 68.61%（阈值 60%，通过） |
| 唯一失败 | `test_fastapi_search_analysis_storage_happy_paths`：`/api/health` 返回 `degraded` 而非 `ok` |
| 失败原因 | **MySQL、Elasticsearch、Neo4j 均未启动**。健康检查正确返回 `degraded`，这是环境缺失而非代码缺陷。测试预期全服务在线（`ok`），当前环境不满足。不视为 P0 阻塞。 |

### 6.2 前端 Lint

| 项目 | 结果 |
| --- | --- |
| 命令 | `npm.cmd run lint`（即 `tsc --noEmit`） |
| 退出码 | 1 |
| 结果 | **失败**：`tsc` 命令未找到 |
| 原因 | `node_modules` 未安装（`npm ci` 未执行） |
| 说明 | 未安装依赖，按照阶段规则不执行 `npm ci`。记录为环境限制。 |

### 6.3 前端 Build

| 项目 | 结果 |
| --- | --- |
| 状态 | **未运行** |
| 原因 | `node_modules` 未安装，`vite build` 不可用 |

### 6.4 Docker Compose 配置校验

| 项目 | 结果 |
| --- | --- |
| 命令 | `docker compose config --quiet` |
| 退出码 | 0 |
| 结果 | **通过**：`docker-compose.yml` 语法有效 |

## 7. 未运行项及原因

| 项目 | 原因 |
| --- | --- |
| `verify_storage_counts.py` | 要求 MySQL、ES、Neo4j 全服务在线；当前环境服务未启动。P0 不启动服务。 |
| 真实采集 smoke test | P0 禁止访问真实网站/API。 |
| 前端 build | `node_modules` 未安装。 |
| `docker compose up` | P0 禁止启动容器。 |
| ETL/采集重跑 | P0 禁止重写数据。 |
| `bootstrap_storage.py --sync` | P0 禁止修改数据库。 |

## 8. 当前已知基线风险

1. **KG/Architecture Manifest 与当前数据脱节**：KG 和 warehouse 产物基于 2026-07-15 的 55110 条旧数据集，当前仅 546 条。若直接使用旧 KG 产物会导致前端展示与实际采集数据不一致。
2. **Docker daemon 不可用**：无法验证全栈集成（MySQL、ES、Neo4j、Milvus 实际连接状态），但 Compose 配置语法有效。
3. **前端 node_modules 缺失**：无法验证 TypeScript 类型检查和 Vite 构建通过，但 `package.json` 和配置结构完整。
4. **单点失败测试**：`test_api_core.py` 失败仅因 MySQL/ES/Neo4j 均未启动（P0 不启动服务）。健康检查正确返回 `degraded`。P1 继续将此失败作为既有环境基线记录，不负责启动服务或验证全栈健康。全栈健康验证推迟到 DS-M06B（P6 幂等与回滚验收）或 DS-M07B（P7 集成与响应式验收）阶段，在 Docker daemon 可用且服务启动后执行。
5. **采集来源覆盖有限**：当前仅 4 个活跃来源，`source_registry.csv` 登记了 17 个来源但多数为 `disabled_foreign` 或 `planned` 状态。
6. **海外来源全部禁用**：`ALLOW_FOREIGN_SOURCES=0` 默认策略已生效，符合项目策略。

## 9. 阶段合规声明

- [x] 本轮未创建任何 P1 代码、目录或测试骨架（`scripts/data_collection/` 不存在）
- [x] 本轮未修改 F 项目任何业务代码、数据、配置、依赖、Schema
- [x] 本轮未修改 E 参考项目
- [x] 本轮未启动 Docker 容器或服务
- [x] 本轮未访问真实采集网站或 API
- [x] 本轮未运行 ETL、采集、图谱构建或数据导出
- [x] 本轮未安装、升级或删除任何依赖
- [x] 本轮未提交或推送 Git
- [x] 新增文件仅限于 `docs/merge/` 目录
