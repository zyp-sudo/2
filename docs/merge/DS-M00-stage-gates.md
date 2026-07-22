# DS-M00：合并工程阶段门禁

> 版本：1.1（DS-M00R 复核修复）
> 日期：2026-07-20
> 阶段：DS-M00 / P0——基线审计（已完成 / 已通过）

## 阶段总览

串行规则：A 是实现，B 是对应阶段的独立验收与最小修复；没有 B 通过，不得进入下一阶段 A。

| 编号 | 阶段职责 | 状态 |
| --- | --- | --- |
| DS-M00 | P0 合并工程总控与基线审计 | **已完成 / 已通过** |
| DS-M01A | P1 契约与目录骨架实现 | 待进入 |
| DS-M01B | P1 独立验收与修复 | 待进入 |
| DS-M02A | P2 已工作适配器迁移：腾讯/美团/华为/百度 | 待进入 |
| DS-M02B | P2 解析与兼容验收 | 待进入 |
| DS-M03A | P3 可靠性与 raw store 实现 | 待进入 |
| DS-M03B | P3 故障注入验收 | 待进入 |
| DS-M04A | P4 ETL 增强实现 | 待进入 |
| DS-M04B | P4 数据质量反证验收 | 待进入 |
| DS-M05A | P5 趋势证据通道实现 | 待进入 |
| DS-M05B | P5 真实性与追溯验收 | 待进入 |
| DS-M06A | P6 存储与索引集成 | 待进入 |
| DS-M06B | P6 幂等与回滚验收 | 待进入 |
| DS-M07A | P7 流水线、API 和必要展示实现 | 待进入 |
| DS-M07B | P7 集成与响应式验收 | 待进入 |
| DS-M08 | P8 总终验、文档与旧代码清理 | 待进入 |

---

## P0：合并工程总控与基线审计（已完成 / 已通过）

### 目标

建立可信基线、冻结合并边界、形成架构决策记录和后续阶段门禁。

### 输入

- F 主项目完整仓库（`F:\20260706\talentmatch`）
- E 参考项目只读副本（`E:\20267201813\数据采集\data_collection`）
- 计划参考值（岗位数、来源分布、质量等级等）

### 产出

1. `docs/merge/DS-M00-baseline-audit.md` — 基线审计报告
2. `docs/merge/ADR-0001-data-collection-merge-guardrails.md` — 合并护栏 ADR
3. `docs/merge/DS-M00-e-reference-classification.md` — E 项目 A/B/C 分类清单
4. `docs/merge/DS-M00-stage-gates.md` — 阶段门禁文档（本文档）

### 退出门禁（DS-M00 验收标准）

- [x] 1. 已确认唯一 Git 根目录和 HEAD，初始工作树状态有证据
- [x] 2. F 当前真实岗位、统一岗位、技能证据、来源分布、质量等级和关键哈希已记录
- [x] 3. 计划参考值与当前值逐项比较，差异已记录且未通过改数据掩盖
- [x] 4. F 的采集、ETL、图谱、存储、API、前端和测试所有权已明确
- [x] 5. E 的所有 Python 源文件及非代码产物均完成 A/B/C 分类
- [x] 6. ADR 锁定所有固定红线，且与总计划一致
- [x] 7. 测试与构建有真实命令和结果；未运行项已明确写原因
- [x] 8. 没有访问真实采集网站/API，没有启动或修改服务、容器、数据库、索引
- [x] 9. 没有修改 F 的业务代码、数据、配置、依赖、Schema 和现有文档
- [x] 10. 没有创建 `scripts/data_collection/` 或任何 P1 代码/测试/fixture
- [x] 11. 没有修改 E 参考项目
- [x] 12. 最终 Git diff 仅包含 `docs/merge/` 的四份文档
- [x] 13. 四份文档之间的项目路径、数据基线、Schema 单位、分类结论和 P1 进入条件一致

### 禁止提前事项

以下事项明确属于 P1+，P0 阶段不得执行：
- 创建 `scripts/data_collection/` 目录
- 编写 contracts、settings、registry、pipeline、adapter、fixture 或测试骨架
- 迁移任何 E 代码到 F
- 修改 F 的任何业务代码、数据、配置、依赖
- 启动 Docker 容器或服务
- 访问真实外部网站/API
- 运行采集、ETL、图谱构建或数据导出脚本

### 失败回退点

如 P0 审计发现以下任一情况，立即停止：
- Git 根目录不是 `F:\20260706\talentmatch`
- 无法读取关键数据文件（`collected_jobs.csv`、`unified_jobs.csv`、`mysql_schema.sql`）
- 四份目标文档与用户已有改动冲突且无法安全解决
- 出现非预期 tracked 变更
- 修改了禁止范围的文件

---

## P1：契约与目录骨架实现（DS-M01A）

### 目标

基于 DS-M00 的 ADR 护栏和 E 分类清单，建立 `scripts/data_collection/` 最小目录骨架、`CollectedJob` 数据契约、采集配置、来源注册表和对应离线测试。

### 输入

- `DS-M00-baseline-audit.md`：F 当前数据和技术栈基线
- `ADR-0001-data-collection-merge-guardrails.md`：所有固定红线
- `DS-M00-e-reference-classification.md`：B 类组件的吸收路径
- F 现有采集代码（`crawl_jobs_100k.py`、`crawl_tencent_jobs.py`、`etl_unify_jobs.py` 等）

### 允许的计划产出（P1 才创建，本 P0 文档仅描述边界）

- `docs/merge/DS-M01A-collection-contracts.md`：采集契约文档
- `scripts/data_collection/__init__.py`：包初始化（空或仅含版本）
- `scripts/data_collection/contracts.py`：`CollectedJob` 契约（必须与 F 当前 `JOB_FIELDS` 兼容）
- `scripts/data_collection/settings.py`：采集专用配置
- `scripts/data_collection/registry.py`：来源注册表
- `tests/data_collection/`：契约测试和最小离线 fixture

### 允许范围

- 编写上述 contract、settings、registry 文件和目录骨架。
- 编写对应离线 pytest 测试和 fixture。
- `CollectedJob` 必须与 F 当前 `JOB_FIELDS`（`crawl_jobs_100k.py` 第 44-63 行）兼容。
- `EvidenceDocument` 只定义独立契约（趋势证据通道），不能进入岗位表。

### 禁止范围

- 不得实现任何真实来源适配器（= DS-M02A）。
- 不得修改 `crawl_jobs_100k.py`、`etl_unify_jobs.py`、`build_full_pipeline.py` 或任何现有运行入口。
- 不得修改 `data/` 下任何文件。
- 不得访问网络，不得运行真实采集。
- 不得创建 `scripts/data_collection/adapters/`、`scripts/data_collection/spiders/` 或任何爬虫实现目录。
- 不得修改 F 的 `app/`、`backend/`、`talentmatch-frontend/` 中任何文件。
- KG 55,110 vs 546 差异明确在 P1 范围外；不得重建、恢复或选择数据基线。

### 进入条件（必须全部满足）

1. DS-M00 四份文档齐全且互相一致，已通过 DS-M00 退出门禁。
2. 当前数据和 Git 基线已记录（`DS-M00-baseline-audit.md`）。
3. E 所有组件完成 A/B/C 分类（`DS-M00-e-reference-classification.md`）。
4. 数据真实性、岗位/证据分流、Schema/存储单一所有者等护栏已被 ADR 锁定。
5. 最终 Git diff 只有 `docs/merge/` 的 P0 文档。
6. 阶段编号与本门禁的唯一合法路线图一致。

### 退出门禁

- [ ] 采集契约文档明确了 F 契约优先原则。
- [ ] `CollectedJob` 契约与 F 的 `JOB_FIELDS` 和 unified_jobs.csv Schema 完全兼容。
- [ ] `EvidenceDocument` 契约独立于岗位表，不进入 `job_postings`。
- [ ] 所有 B 类组件有明确的 DS-M02A 重写计划和验收标准。
- [ ] `scripts/data_collection/` 目录仅包含允许的 contracts/settings/registry/`__init__.py` 文件，无适配器或爬虫实现。
- [ ] 离线 pytest 可通过（不依赖网络、数据库或外部服务）。
- [ ] 最终 Git diff 不包含对 `data/`、`app/`、`backend/`、`scripts/`（除 `scripts/data_collection/` 允许文件外）的修改。

---

## DS-M01B：P1 独立验收与修复

### 目标

对 DS-M01A 产出进行独立验收，确认契约与 F 现有体系兼容，修复发现的问题。B 阶段不增加新功能。

### 输入

- DS-M01A 全部产出
- DS-M00 四份文档作为验收基准

### 进入条件

- DS-M01A 退出门禁全部通过

### 退出门禁

- [ ] 契约文档、contracts.py、settings.py、registry.py 与 ADR-0001 所有红线一致。
- [ ] `CollectedJob` 字段逐字段与 F 的 `JOB_FIELDS` 对齐（可追加，不可删除或重命名）。
- [ ] `EvidenceDocument` 确认独立于岗位表存储。
- [ ] 所有离线测试通过，无网络依赖。
- [ ] 未出现适配器实现代码、数据修改或对 F 现有入口的改动。
- [ ] 验收发现的问题全部修复并记录。

### 禁止提前事项

- 不得开始 DS-M02A（适配器迁移）。
- 不得修改 F 现有业务代码或数据。

---

## DS-M02A：P2 已工作适配器迁移（腾讯/美团/华为/百度）

### 目标

将 F 已验证的腾讯、美团、华为、百度四个适配器拆分为独立模块，基于 DS-M01A 契约实现，并以离线 fixture 验证。

### 进入条件

- DS-M01B 退出门禁全部通过
- 每个适配器的契约和 fixture 已在 DS-M01A 中定义

### 退出门禁

- [ ] 四个适配器独立可测，各自有离线 fixture（不从真实网站抓取）
- [ ] 适配器输出与 F 的 `JOB_FIELDS` 兼容，输出格式与 `CollectedJob` 契约一致
- [ ] `crawl_jobs_100k.py` 的 `--offline` 模式可通过所有契约测试
- [ ] 代码覆盖率 ≥ 70%
- [ ] 不得新增未在 `source_registry.csv` 中标记为 `active` 的来源
- [ ] 不得移除 `ALLOW_FOREIGN_SOURCES=0` 防护

---

## DS-M02B：P2 解析与兼容验收

### 目标

独立验收 DS-M02A 适配器的解析正确性和向后兼容性。不新增来源或功能。

### 进入条件

- DS-M02A 退出门禁全部通过

### 退出门禁

- [ ] 离线 fixture 的适配器输出与旧 `crawl_jobs_100k.py` 同来源输出等价（SHA-256 对账）
- [ ] 解析边界 case（空字段、错误编码、缺失字段）处理一致
- [ ] `content_hash` 生成逻辑与 F 现有 `etl_unify_jobs.py` 一致
- [ ] 验收发现的问题全部修复并记录

---

## DS-M03A：P3 可靠性与 raw store 实现

### 目标

实现重试、限速、代理策略增强和真正的原始 HTTP 响应缓存（raw store）。

### 进入条件

- DS-M02B 退出门禁全部通过

### 退出门禁

- [ ] raw storage 保存完整 HTTP 响应（非 UnifiedJobSchema），支持离线回放
- [ ] 重试、限速、代理注入有可测接口
- [ ] `ALLOW_FOREIGN_SOURCES=0` 仍有效
- [ ] 不改变 F 已有数据契约

---

## DS-M03B：P3 故障注入验收

### 目标

通过故障注入验证可靠性实现：超时、HTTP 错误、格式异常、代理不可用。

### 进入条件

- DS-M03A 退出门禁全部通过

### 退出门禁

- [ ] 所有故障注入 case 通过，错误模式与 ADR 预期的降级行为一致
- [ ] 无静默吞错（空数组返回不等于来源可用）
- [ ] 验收发现的问题全部修复

---

## DS-M04A：P4 ETL 增强实现

### 目标

基于 ADR 护栏，引入 E 的多维质量评分概念作为补充维度（不替换 F 的 0～100 扣分制），评估近似去重作为第三层。

### 进入条件

- DS-M03B 退出门禁全部通过
- 所有已迁移适配器输出数据与旧 `crawl_jobs_100k.py` 输出等价

### 退出门禁

- [ ] ETL 输出与 DS-M02B 基线记录一致（SHA-256 对账）
- [ ] 质量分仍为 0～100 扣分制
- [ ] 去重逻辑向后兼容（已有记录不被误删或误合并）
- [ ] `quality_score` 的对外 API 语义未被破坏

---

## DS-M04B：P4 数据质量反证验收

### 目标

独立验证 ETL 增强未引入质量评分回归，反证新增维度未破坏现有等级分布。

### 进入条件

- DS-M04A 退出门禁全部通过

### 退出门禁

- [ ] 质量等级分布（A/B/C/D）与 DS-M00 基线（535 A / 11 B / 0 C / 0 D）一致
- [ ] 反证 case（最低质量记录、重复内容）处理正确
- [ ] 验收发现的问题全部修复

---

## DS-M05A：P5 趋势证据通道实现

### 目标

实现 `EvidenceDocument` 独立通道：政策、学术论文、行业报告数据进入独立表/索引，永久与岗位数据分流。

### 进入条件

- DS-M04B 退出门禁全部通过

### 退出门禁

- [ ] `EvidenceDocument` 写入独立 MySQL 表和 ES 索引
- [ ] 岗位查询、技能统计、图谱构建、匹配评估不引用证据表中数据
- [ ] 每个证据记录必须带 `source_url` 和 `collected_at`
- [ ] 证据表不参与 `quality_score` 评分

---

## DS-M05B：P5 真实性与追溯验收

### 目标

独立验收证据通道：确认岗位表无证据数据污染，每条证据可追溯到原始来源。

### 进入条件

- DS-M05A 退出门禁全部通过

### 退出门禁

- [ ] `job_postings` 表 `source_type` 全部为招聘来源（`official_enterprise_api` / `official_enterprise_site`）
- [ ] 证据表所有记录有非空 `source_url` 和 `collected_at`
- [ ] 证据表无 `example.com` 或 demo 数据
- [ ] 验收发现的问题全部修复

---

## DS-M06A：P6 存储与索引集成

### 目标

确保新采集架构和证据通道的存储写入与 F 的增量同步机制兼容。

### 进入条件

- DS-M05B 退出门禁全部通过

### 退出门禁

- [ ] 新版采集数据可被 `bootstrap_storage.py --sync` 正常对账
- [ ] ES 同步正确检测新增/变更/删除
- [ ] Neo4j 图谱基于当前基线数据可重建
- [ ] 互斥锁和状态文件机制未被绕过

---

## DS-M06B：P6 幂等与回滚验收

### 目标

验证同步幂等性和回滚安全性。连续两轮同步应为零变更；异常中断后可安全恢复。

### 进入条件

- DS-M06A 退出门禁全部通过

### 退出门禁

- [ ] 连续两轮 `--sync` 零变更（SHA-256 状态文件不变）
- [ ] 异常中断后恢复不丢数据、不重复
- [ ] 全栈健康检查（MySQL + ES + Neo4j）通过
- [ ] `/api/health` 在全服务在线时返回 `ok`

---

## DS-M07A：P7 流水线、API 和必要展示实现

### 目标

集成前端展示、API 响应和端到端流水线。

### 进入条件

- DS-M06B 退出门禁全部通过

### 退出门禁

- [ ] `/api/jobs`、`/api/real-jobs`、`/api/data-quality` 响应正确反映当前数据基线
- [ ] `/api/kg-summary` 和 `/api/graph` 反映当前 KG 产物（546 基线）
- [ ] 前端页面数据与 API 一致
- [ ] 来源筛选、质量等级筛选功能正常
- [ ] `npm run lint && npm run build` 通过

---

## DS-M07B：P7 集成与响应式验收

### 目标

全栈集成验收，包括受控真实网络验证和前端响应式检查。

### 进入条件

- DS-M07A 退出门禁全部通过
- 明确测试范围（最多 1-2 个来源，每个 ≤ 10 页，写入隔离数据目录）

### 退出门禁

- [ ] 至少 1 个来源成功采集并经验证（格式与契约一致）
- [ ] 未触发反爬封锁或法律风险
- [ ] 生产数据未被覆盖
- [ ] 前端页面在 1920px、1280px、768px 宽度下通过基本交互检查
- [ ] 验收发现的问题全部修复

---

## DS-M08：P8 总终验、文档与旧代码清理

### 目标

全量终验、归档 E 参考项目引用、清理临时文件、更新 README、合并分支。

### 进入条件

- DS-M07B 退出门禁全部通过

### 退出门禁

- [ ] `docs/merge/` 文档反映最终状态
- [ ] 所有 DS-M00 基线数据可复现（SHA-256 一致）
- [ ] E 引用已从 F 代码中移除（如有临时引用）
- [ ] Git 历史干净，merge commit 可审计
- [ ] README 和 PROJECT_README 已更新

---

## 全局禁止提前事项（适用所有阶段）

以下事项在任何阶段被明确授权前均不得执行：

1. 修改 F 的 `quality_score` 0～100 对外语义
2. 创建平行 `job_records` 主表或第二套 ES client
3. 使用随机 UUID 作为跨运行幂等键
4. 将政策/论文/行业报告计入岗位数量
5. 伪造、复制或生成数据满足数量目标
6. 在生产数据目录写入 demo/mock/synthetic 数据
7. 删除或重建 `collected_jobs.csv`、`unified_jobs.csv` 等基线文件
8. 未经审查直接接入外部 API（含 BOSS、51job、拉勾等）

## 跨阶段一致性检查清单

在下阶段开始前，确认以下项目与 DS-M00 基线一致：

- [ ] 数据库名仍为 `job_kg`（非 `job_graph`）
- [ ] 不得创建第三套 `job_records` 主表；F 现有两套表体系不变：
  - 在线业务 ORM 表 `jobs`（`app/models/job.py`，`__tablename__ = "jobs"`）
  - 分析/导入表 `job_postings`（`data/warehouse/mysql_schema.sql`，`bootstrap_storage.py` 目标）
- [ ] ES 索引名为 `job_index`（非 `job_positions`）
- [ ] `quality_score` 为 INT 类型 0～100
- [ ] `record_id` 非 UUID v4
- [ ] 岗位事实与政策/报告数据分表/分索引存储
- [ ] 政策/论文/行业报告不得计入岗位数量
- [ ] `ALLOW_FOREIGN_SOURCES=0` 默认生效
