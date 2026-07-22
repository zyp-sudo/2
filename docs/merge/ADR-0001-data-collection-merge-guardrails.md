# ADR-0001：数据采集合并工程护栏

> 架构决策记录（Architecture Decision Record）
> 编号：ADR-0001
> 日期：2026-07-20
> 阶段：DS-M00 / P0

## Status

**已采纳（Accepted）**。P0 基线审计期间通过，P1 进入前不得修改。

## Context

TalentMatch 主项目（F）已具备完整的岗位采集、ETL、知识图谱、匹配评估和存储运行时。参考项目（E，`data_collection`）是一个独立的数据采集原型，采用模块化 ETL Pipeline 设计并实现了 5 类 Spider（recruitment、enterprise、policy、academic、industry_report），但其运行证据全部来自 `--demo` 模式，数据包含 `example.com` 伪造来源、UUID v4 随机 ID 和 0～1 质量分体系。

两项目在以下关键维度存在不可调和差异：

| 维度 | F 主项目 | E 参考项目 |
| --- | --- | --- |
| 质量分范围 | 0～100（INT） | 0～1（FLOAT） |
| 质量分方法 | 扣分制（100 起扣） | 加权评分（completeness 40% + freshness 35% + consistency 25%） |
| 主键策略 | 业务 ID（`source + postId`、`content_hash`） | 随机 UUID v4 |
| 去重策略 | 精确键 + content_hash | 精确键 + MinHash LSH 近似去重 |
| MySQL 在线 ORM 表 | `jobs`（`app/models/job.py`，`__tablename__`） | 不适用 |
| MySQL 分析/导入表 | `job_postings`（`data/warehouse/mysql_schema.sql`） | `job_records` |
| MySQL 数据库 | `job_kg` | `job_graph` |
| ES 索引名 | `job_index` | `job_positions` |
| 岗位/证据分流 | 当前生产数据均为招聘来源；独立的 `EvidenceDocument` 通道尚未实现 | **未分流**（政策/报告混入岗位表） |
| 数据真实性 | 真实企业域名（Tencent、Meituan、Huawei、Baidu） | 全部来自 `demo_data.generate_demo_records()`，含 `example.com` |

若不加护栏直接合入 E 代码，将导致：SQLAlchemy 表冲突、ES 索引冲突、质量分语义断裂（0-1 数据写入 0-100 列）、UUID 主键破坏 F 的 `source+postId` 去重幂等性、demo 数据污染生产基线。

## Decision

### 红线（不可协商）

1. **F 是唯一主项目、唯一 Schema 所有者、唯一存储真相源**。E 的任何代码不得覆盖、替换或平行部署 F 的 MySQL 表、ES 索引、Neo4j 图谱或 API。
2. **E 仅作为设计参考（design-only reference）**，不整体复制。每个 E 组件必须经过 A/B/C 分类（见 `DS-M00-e-reference-classification.md`），只有 B 类（重写后采用）可在 P1+ 阶段以 F 契约为起点重新实现。
3. **先迁移 F 已工作的腾讯、美团、华为、百度适配器**，经契约测试和离线夹具验证后，再考虑新增来源。不得为追求数量而接入未验证的通用 Spider。
4. **岗位事实（recruitment/enterprise）与政策/论文/行业报告趋势证据永久分流**。E 当前将政策报告、学术论文、行业报告混入 `job_records` 表的行为是设计错误，不得继承。当前 F 的 546 条生产数据全部来自招聘来源（`source_type` 为 `official_enterprise_api` / `official_enterprise_site`），但独立的趋势证据通道（`EvidenceDocument`）尚未实现。未来所有政策/论文/行业报告数据必须以独立的 `EvidenceDocument` 契约、独立 MySQL 表和独立 ES 索引存储，不得进入 `jobs`、`job_postings` 或参与岗位数量、匹配评估、技能统计和图谱构建。
5. **`quality_score` 保留 0～100 语义**（INT 类型，扣分制）。E 的 0～1 加权评分思想和三维度概念可作为参考，但数值体系不得合入。
6. **不创建第三套 `job_records` 主表或第二套 ES client**。F 现有两套表体系均为唯一实现，不得新增 E 的 `job_records` 替代：（1）在线业务 ORM 表 `jobs`（`app/models/job.py`，`__tablename__ = "jobs"`）；（2）分析/导入表 `job_postings`（`data/warehouse/mysql_schema.sql`，`bootstrap_storage.py` 目标表）。`app/services/es_client.py` 和 `app/services/sync_service.py` 是唯一 ES 和同步实现。
7. **使用稳定业务 ID 做跨运行幂等键**（`source + postId`、`content_hash`）。禁止使用随机 UUID v4 作为 `record_id`。E 的 `uuid.uuid4()` 方案属于 C 类（禁止合入）。
8. **CI 默认离线**：先夹具（fixture）和契约测试（contract test），再受控真实网络测试。所有采集适配器必须支持 `--offline` / mock backend 模式。
9. **不伪造、不复制、不生成数据满足数量目标**。10w+ 是工程目标而非硬性指标，`collection_report.json` 的 `gap` 字段已记录差额。

### 技术对齐要求

- 所有 P1+ 新采集适配器必须输出 F 的 `JOB_FIELDS`（`crawl_jobs_100k.py` 第 44-63 行）。
- 所有 P1+ 新 ETL 逻辑必须以 `etl_unify_jobs.py` 的 `transform()` 函数为契约入口。
- 所有 P1+ 新存储写入必须通过 `bootstrap_storage.py --sync` 的增量对账，不得绕过 SHA-256 快照比较和互斥锁。
- ES 索引 mapping 必须以 `app/services/es_mappings.py` 为唯一定义。

## Consequences

### 正面影响

- F 的 Schema、API、存储和前端向后兼容，当前 546 条真实岗位数据集不受影响。
- 质量分 0～100 语义不变，现有 `GET /api/data-quality` 和前端质量页面无需重写。
- 增量同步、互斥锁、SHA-256 对账和两阶段 ES 同步机制保持不变。
- 每个 E 组件有明确的吸收路径（A/B/C），避免"全部复制"或"全部丢弃"的二元决策。

### 需付出的工程代价

- P1 阶段必须为每个 B 类组件编写明确的 F 契约（contract）、夹具（fixture）和测试（test），不能直接搬运 E 代码。
- 政策/论文/报告数据需要全新的 Schema 设计（独立表），无法复用 E 的 `job_records` 结构。
- MinHash LSH 近似去重需要重新设计以兼容 F 的 `content_hash` 精确去重体系。
- E 的 `BaseSpider` 使用 `requests` 库而非 Scrapy，P1 若决定升级到 Scrapy 需额外工程。

## Rejected Alternatives

| 方案 | 否决原因 |
| --- | --- |
| 整体复制 E 到 F | E 使用不同数据库名、表名、索引名、质量分体系、ID 策略；demo 数据会污染生产基线 |
| 以 E 为起点替换 F 采集 | F 的腾讯/美团/华为/百度适配器已验证工作，替换成本高于增量吸收 |
| E 的 0～1 质量分替代 F 的 0～100 | 会破坏 F 已有 API、前端和 ETL 治理文档 |
| 保持 E 的 UUID v4 主键 | 无法支持跨运行幂等 upsert，每次运行产生重复记录 |
| 政策/报告与岗位混合存储 | 污染岗位搜索、技能统计和匹配准确率 |
| 直接使用 E 的 MySQL/ES client | 与 F 现有实现冲突（表名、索引名、连接参数） |

## P1 Entry Criteria

以下全部满足后 DS-M01A 方可开始：

1. DS-M00 四份文档（本 ADR、基线审计、E 分类、阶段门禁）齐全且互相一致。
2. 阶段编号与本 ADR 和阶段门禁引用的唯一合法路线图（DS-M00 至 DS-M08）一致。
3. 当前数据和 Git 基线已记录（`DS-M00-baseline-audit.md`），546 条为当前真实岗位契约基线。
4. E 所有组件完成 A/B/C 分类（`DS-M00-e-reference-classification.md`）。
5. 本 ADR 所有红线已被阶段门禁引用为检查项。
6. KG 55,110 vs 546 差异已登记为未决事项并明确排除在 P1 范围外；不要求 P1 做数据选择、重建或恢复。
7. 最终 Git diff 仅包含 `docs/merge/` 的 P0 文档。
