# DS-M01A：采集子系统契约与目录骨架

> 阶段：DS-M01A / P1
> 日期：2026-07-20
> 状态：已完成
> 父文档：ADR-0001、DS-M00-baseline-audit、DS-M00-e-reference-classification、DS-M00-stage-gates

## 1. 目标与非目标

### 目标

1. 以 F 主项目现有 `JOB_FIELDS`、`UNIFIED_JOB_FIELDS`、`source_registry.csv` 和 ADR-0001 为唯一事实源，建立采集子系统最小类型契约。
2. 新建 `scripts/data_collection/` 包，实现 contracts、settings、registry 三个模块。
3. 定义岗位采集记录（CollectedJob）、原始文档元数据（RawDocument）和趋势证据文档（EvidenceDocument）之间不可混淆的边界。
4. 用完全离线的 pytest 固定兼容性、默认安全策略、序列化和无副作用行为。
5. 编写本文档，为 DS-M01B 独立验收提供逐项证据。

### 非目标

- 不迁移腾讯、美团、华为、百度或任何真实来源适配器（DS-M02A）。
- 不实现 HTTP 可靠性、raw store、manifest、原子写入（DS-M03A）。
- 不实现 cleaner/normalizer/去重/质量明细（DS-M04A）。
- 不实现政策/论文/行业报告 Evidence 通道（DS-M05A）。
- 不实现 MySQL/ES/Neo4j 存储集成（DS-M06A）。
- 不处理 KG 55,110/546 未决事项。
- 不修改任何现有代码、数据、配置、依赖或 P0 文档。

### P0 护栏引用

- ADR-0001：F 是唯一 Schema 所有者；quality_score 0～100；禁止 UUID v4；岗位/Evidence 永久分流。
- DS-M00-baseline-audit：546 条真实岗位基线。
- DS-M00-e-reference-classification：E 组件 A/B/C 分类。
- DS-M00-stage-gates：阶段串行规则与退出门禁。

## 2. JOB_FIELDS 字段类型、空值语义与映射

### 2.1 LEGACY_JOB_FIELDS（18 字段）

`scripts/data_collection/contracts.py::LEGACY_JOB_FIELDS` 与 `crawl_jobs_100k.py::JOB_FIELDS` 逐字节一致，以不可变 tuple 暴露，禁止追加、删除或修改元素。

| # | 字段名 | 类型 | 空值语义 | 来源 |
|---|--------|------|----------|------|
| 1 | source | str | "" = 未知来源 | 适配器直接填写 |
| 2 | postId | str | "" = 无原始 ID | 来源系统原始 ID |
| 3 | title | str | "" = 稀疏岗位（允许进入质量评分） | 来源系统 |
| 4 | company | str | "" = 稀疏岗位 | 来源系统 |
| 5 | bg | str | "" = 无部门信息 | 来源系统/适配器 |
| 6 | product | str | "" = 无产品线 | 来源系统/适配器 |
| 7 | category | str | "" = 未分类 | 来源系统/适配器推断 |
| 8 | country | str | "" = 未指定 | 适配器 |
| 9 | province | str | "" = 未知 | 来源系统/适配器 |
| 10 | city | str | "" = 未知 | 来源系统/适配器 |
| 11 | jobType | str | "" = 未指定 | 来源系统 |
| 12 | workYears | str | "" = 不限 | 来源系统 |
| 13 | lastUpdateTime | str | "" = 未知 | 来源系统 |
| 14 | responsibility | str | "" = 无描述 | 来源系统 |
| 15 | requirement | str | "" = 无要求 | 来源系统 |
| 16 | skills | str | "" = 未提取；`|` 分隔 | `extract_skills()` 输出 |
| 17 | sourceUrl | str | "" = 无来源 URL | 来源系统 |
| 18 | fetchedAt | str | "" = 未记录 | 采集时刻 ISO-8601 |

**关键约束**：
- 所有字段均为字符串语义；日期、薪资、技能在采集边界不得擅自改型。
- `skills` 使用 `|` 分隔交换语义，不做技能规范化（属于 DS-M04A）。
- 空 title/company 是合法的稀疏岗位，不在契约层报错（属于质量评分层）。

### 2.2 CollectedJob 映射

`CollectedJob` dataclass 逐字段对应上述 18 个 key，字段名使用 camelCase（与 legacy key 拼写完全一致）：

- `from_legacy_row(row, allow_extra=False)` — 工厂方法
- `to_legacy_row()` — 返回 `Dict[str, str]`，key 顺序与 LEGACY_JOB_FIELDS 一致
- 缺失字段 → `""`；None → `""`
- 非空未知字段默认抛出 `ContractValidationError`
- 不生成 `record_id`（属于 ETL 层）

## 3. CollectedJob → UNIFIED_JOB_FIELDS 字段流向

UNIFIED_JOB_FIELDS 为 41 字段（`etl_unify_jobs.py:35-76`）。以下为采集层 18 字段 → 统一层 41 字段的流向：

### 3.1 直接映射（采集字段 → 统一字段）

| 采集字段 | 统一字段 | 说明 |
|----------|----------|------|
| source | source_name | 经 `source_id()` 规范化后存入 `source_id` |
| postId | origin_record_id | 与 source_id 组合生成 record_id |
| title | job_title | — |
| company | company | — |
| bg | department | 名称变化 |
| product | product | — |
| category | category | — |
| country | country | — |
| province | province | — |
| city | city | — |
| jobType | job_type | — |
| workYears | work_years | — |
| lastUpdateTime | published_at | — |
| responsibility | responsibility | — |
| requirement | requirement | — |
| skills | normalized_skills | 经 `parse_skills()` 处理 |
| sourceUrl | source_url | — |
| fetchedAt | collected_at | — |

### 3.2 由 source registry 补充

| 统一字段 | 来源 |
|----------|------|
| source_id | `source_id(source_name)` 函数 |
| source_type | `registry[source_id].sourceType` |

### 3.3 由 ETL 派生（采集层不可得）

| 统一字段 | 派生方式 |
|----------|----------|
| record_id | `{source_id}:{origin_record_id}` |
| normalized_category | `classify_job()` via job_taxonomy |
| role_id, role_name | `infer_role()` via job_taxonomy |
| education | `extract_education(requirement)` |
| salary_min/max/text | `extract_salary(text)` |
| raw_text | title + responsibility + requirement |
| skill_count, skill_evidence | 基于 normalized_skills |
| capability_dimensions/scores | 基于 skills via job_taxonomy |
| quality_score/level/flags | 扣分制质量评分 |
| content_hash | SHA-256 前 24 位 |
| estimated_application_success_probability | 候选评分 |
| relative_ability_score | 候选评分 |

### 3.4 暂不可得（当前 ETL 未填充）

| 统一字段 | 状态 |
|----------|------|
| scoring_basis | 仅在候选评分存在时填充 |

**结论**：两个 Schema 不同——采集层 18 字段是入口，统一层 41 字段是 ETL 出口。兼容通过明确映射 + 无损入口保证，非字段等同。

## 4. RawDocument 与 EvidenceDocument

### 4.1 RawDocument

元数据契约，描述后续 P3 raw store 所需边界。无 I/O、无文件系统访问。

| 字段 | 类型 | 约束 |
|------|------|------|
| source_id | str | 非空（构造时强制） |
| source_url | str | — |
| fetched_at | str | 预期为 ISO-8601（P1 不强制校验格式，格式校验由 DS-M03A 实现） |
| http_status | int | — |
| content_type | str | — |
| content_sha256 | str | 64 字符小写十六进制 |
| headers | Dict[str,str] \| None | 仅接受 None 或 dict；合法时每个 key 和 value 必须是 str；禁止包含 credentials（authorization/cookie/set-cookie/x-api-key），大小写不敏感；错误的容器类型、非字符串 key/value 和凭据键均抛出 ContractValidationError |
| metadata | Dict[str,Any] \| None | 仅接受 None 或 dict；内容必须按严格 JSON 规则可序列化（json.dumps(..., allow_nan=False)）；NaN、Infinity、-Infinity、set、自定义对象和错误的容器类型均抛出 ContractValidationError |

- `RawDocument.compute_hash(data: bytes) -> str`：纯函数，返回 SHA-256 十六进制摘要。
- 无 `write()` / `save()` / `store()` 方法。
- 无 HTTP 请求、无重试逻辑、无文件命名。

### 4.2 EvidenceDocument

独立趋势证据契约，不继承 CollectedJob，不提供 `to_legacy_row()`。

| 字段 | 类型 | 约束 |
|------|------|------|
| evidence_id | str | 调用方提供或基于稳定字段生成；禁止 UUID v4 |
| evidence_kind | EvidenceKind | policy / academic / industry_report |
| source_id | str | — |
| source_name | str | — |
| source_url | str | — |
| title | str | — |
| content | str | — |
| published_at | str | — |
| collected_at | str | 预期为 ISO-8601（P1 不强制校验格式，格式校验由 DS-M03A 实现） |
| content_sha256 | str | 64 字符小写十六进制 |
| license_note | str | 默认 "" |
| metadata | Dict[str,Any] \| None | 仅接受 None 或 dict；内容必须按严格 JSON 规则可序列化（json.dumps(..., allow_nan=False)）；NaN、Infinity 和错误的容器类型均抛出 ContractValidationError |

- `to_dict()` 输出必须明确是 evidence，不含完整 18 个岗位字段。
- 本阶段不定义 MySQL 表、ES 索引，不实现写入。
- 永久不得进入 `jobs` / `job_postings` 表或参与岗位数量统计。

### 4.3 永久分流说明

| 维度 | CollectedJob | EvidenceDocument |
|------|-------------|------------------|
| 用途 | 招聘岗位匹配 | 趋势/政策/学术分析 |
| 存储目标表 | jobs + job_postings | 独立 evidence 表（DS-M06A） |
| ES 索引 | job_index | 独立 evidence_index（DS-M06A） |
| to_legacy_row() | 有（18 字段） | 无 |
| 参与匹配/统计 | 是 | 否 |
| 质量评分 | quality_score 0-100 | 不适用 |

## 5. Settings 环境变量

### 5.1 变量表

| 环境变量 | 类型 | 默认值 | 校验 |
|----------|------|--------|------|
| CHINA_JOB_TARGET | int | 100000 | > 0 |
| CHINA_JOB_REQUEST_SLEEP | float | 0.5 | >= 0 |
| CHINA_JOB_RETRIES | int | 3 | >= 1 |
| JOB_REGIONS | list[str] | ["china"] | 去除空白，保持顺序 |
| CHINA_JOB_SOURCES | list[str] | ["china"] | 去除空白，保持顺序 |
| ALLOW_FOREIGN_SOURCES | bool | False | 见布尔语义 |
| CHINA_JOB_BALANCED | bool | True | 默认启用；与 ALLOW_FOREIGN_SOURCES 相同布尔映射 |
| CRAWL_RESET | bool | False | 见布尔语义 |
| USE_RAW_CACHE | bool | False | 见布尔语义 |

### 5.2 布尔语义

| 值 | 含义 |
|----|------|
| 1, true, yes, on（大小写不敏感） | True |
| 0, false, no, off（大小写不敏感） | False |
| 空字符串 / 未设置 | False（ALLOW_FOREIGN_SOURCES/CRAWL_RESET/USE_RAW_CACHE）/ True（CHINA_JOB_BALANCED） |
| 其他值 | 抛出 SettingsError |

### 5.3 兼容性

- `from_env(mapping)` — 接受 `Mapping[str, str]`，不读 `os.environ` 除非显式传入。
- `to_legacy_env()` — 返回遗留环境变量 dict，可被 `from_env()` 无损 round-trip。
- 项目根路径基于 `__file__` 解析，不依赖 `os.getcwd()`。
- 不读取密码/Token，不修改 `app/core/config.py`。

## 6. Registry CSV 字段与状态

### 6.1 字段

| # | 字段名 | 说明 |
|---|--------|------|
| 1 | sourceId | 主键，唯一，非空 |
| 2 | sourceName | 可读名称，非空 |
| 3 | sourceType | 来源类型（official_enterprise_api 等） |
| 4 | status | 见状态表 |
| 5 | baseUrl | 来源基础 URL |
| 6 | collectionMethod | 采集方法 |
| 7 | updateFrequency | 更新频率 |
| 8 | trustWeight | 信任权重（0～1 浮点，CSV 保持 2 位小数稳定格式） |
| 9 | licenseNote | 许可说明 |

当前基线 CSV：**9 列**表头、**17 条**数据记录、**18 行**物理文件（含表头行）。

### 6.2 状态语义

| 状态值 | 含义 | P2+ 适配器可筛选？（P1 不实现） |
|--------|------|-------------------------------|
| active | CSV 中标记为活跃的来源；仅表示状态事实，不证明本轮已联网可采集，P1 不实现自动选择 | 否（P2+ 适配器实现后可按 status + settings 筛选） |
| supported | 用户提供的文件导入通道 | 按需 |
| planned | 计划中但 API 签名未验证 | 否 |
| disabled_foreign | 境外来源，项目策略禁用 | 否 |

**关键规则**：
- 不把 planned 当 active。
- 不把 supported 当 active。
- 不把 disabled_foreign 自动启用。
- 不根据 baseUrl 域名猜国家/地区。
- `ALLOW_FOREIGN_SOURCES` 的过滤策略由适配器层实现（DS-M02A），registry 只保留状态事实。

### 6.3 唯一性

- sourceId 必须唯一且非空。
- sourceName 必须非空。
- 重复 sourceId 抛出 `RegistryError`，消息包含两次出现的 sourceName。
- 空 sourceId 或空 sourceName 抛出 `RegistryError`。

### 6.4 Foreign guard 边界

- `disabled_foreign` 状态在 CSV 中已标记 6 个来源（Google、Apple、RemoteOK、Arbeitnow、Greenhouse ATS、Lever ATS）。
- `CollectionSettings.allow_foreign_sources` 默认 False。
- 本阶段不实现基于 status 的自动过滤；DS-M02A 适配器层负责检查 settings + registry status。

## 7. 错误分类

### 7.1 结构错误（ContractValidationError）

| 场景 | 触发条件 | 错误包含 |
|------|----------|----------|
| 未知非空字段 | from_legacy_row() 收到不在 LEGACY_JOB_FIELDS 中的非空 key | 字段名 |
| 非法 content_sha256 | 非 64 字符十六进制 | 字段名 + 实际值 |
| 非法 evidence_kind | 不在 EvidenceKind 枚举中 | 字段名 + 允许值 |
| 空 evidence_id | evidence_id 为空或仅空白 | 字段名 |
| evidence_id 为 UUID v4 | evidence_id 匹配 UUID v4 模式（禁止随机 UUID） | 字段名 + 实际值 |
| RawDocument 含凭据 | headers 含 authorization/cookie/set-cookie/x-api-key（大小写不敏感） | 字段名 |
| headers 容器类型错误 | headers 既非 None 也非 dict（如 list/tuple） | 字段名 |
| headers 键/值类型错误 | headers 的 key 或 value 非 str | 字段名 |
| metadata 容器类型错误 | metadata 既非 None 也非 dict（如 list/tuple） | 字段名 |
| metadata 不可严格 JSON 序列化 | RawDocument/EvidenceDocument 的 metadata 无法通过 json.dumps(..., allow_nan=False)，包括含 NaN/Infinity/set/自定义对象 | 字段名 |

### 7.2 配置错误（SettingsError）

| 场景 | 触发条件 |
|------|----------|
| 非法布尔值 | 不在 true/false/yes/no/on/off/1/0 |
| target <= 0 | 非正整数 |
| request_sleep < 0 | 负数 |
| retries < 1 | 小于 1 |
| 非数字 target/sleep/retries | int/float 转换失败 |

### 7.3 注册表错误（RegistryError）

| 场景 | 触发条件 |
|------|----------|
| 重复 sourceId | 同一 sourceId 出现两次 |
| 空 sourceId | sourceId 为空或仅空白 |
| 空 sourceName | sourceName 为空或仅空白 |
| 未知 status | status 值不在 SourceStatus 枚举中 |
| 非法 trustWeight | 非数字字符串、NaN、Infinity、-Infinity |
| trustWeight 越界 | 不在 [0, 1] 闭区间 |
| CSV 表头不匹配 | 实际表头与 SOURCE_REGISTRY_FIELDS 不一致 |
| 空/无表头 CSV | CSV 文件为空或无表头行 |

### 7.4 业务稀疏数据（不报错）

| 场景 | 行为 |
|------|------|
| 空 title | 允许，质量评分扣 25 分 |
| 空 company | 允许，质量评分扣 5 分 |
| 空 postId | 允许（以 content_hash 替代去重） |
| 空 skills | 允许，后续 ETL 从文本提取 |
| 空未知字段（值为 ""） | 静默丢弃 |

## 8. 输入/输出示例

以下示例使用 `.invalid` 保留域名，均为 test fixture 数据。

### 8.1 CollectedJob round-trip

```python
row = {
    "source": "TestSource",
    "postId": "POST-001",
    "title": "Software Engineer",
    "company": "TestCorp",
    "bg": "Engineering",
    "product": "TestProduct",
    "category": "Development",
    "country": "China",
    "province": "Guangdong",
    "city": "Shenzhen",
    "jobType": "full_time",
    "workYears": "3-5 years",
    "lastUpdateTime": "2026-07-15",
    "responsibility": "Develop and maintain systems.",
    "requirement": "3+ years Python experience.",
    "skills": "Python|SQL|Docker",
    "sourceUrl": "https://test.invalid/jobs/001",
    "fetchedAt": "2026-07-20T10:00:00+08:00",
}
job = CollectedJob.from_legacy_row(row)
assert job.to_legacy_row() == row  # full round-trip
```

### 8.2 EvidenceDocument 序列化（fixture）

```python
ev = EvidenceDocument(
    evidence_id="policy-china-2026-ai-talent",
    evidence_kind=EvidenceKind.POLICY,
    source_id="policy_src",
    source_name="Test Policy Source",
    source_url="https://policy.invalid/doc/2026",
    title="AI Talent Policy 2026",
    content="China's AI talent development strategy...",
    published_at="2026-01-01",
    collected_at="2026-07-20T10:00:00+08:00",
    content_sha256=RawDocument.compute_hash(b"policy content"),
    license_note="Public domain.",
)
d = ev.to_dict()
assert "evidence_id" in d
assert "evidence_kind" in d
assert "to_legacy_row" not in dir(ev)
```

### 8.3 Registry fixture（minimal_registry.csv）

```csv
sourceId,sourceName,sourceType,status,baseUrl,collectionMethod,updateFrequency,trustWeight,licenseNote
test_active,Test Active Source,official_enterprise_api,active,https://test-active.invalid/api,public_api,daily,0.90,Test active source - fixture only.
test_supported,Test Supported Source,local_file_import,supported,file://data/imports/,csv_import,on_demand,0.75,Test supported source - fixture only.
test_planned,Test Planned Source,public_employment_service,planned,https://planned.invalid/,public_site,daily,0.88,Test planned source - fixture only.
test_disabled,Test Disabled Source,remote_job_board_api,disabled_foreign,https://disabled.invalid/api,public_api,disabled,0.84,Test disabled_foreign source - fixture only.
```

## 9. B 类内容后续阶段归属

按总路线图分流（纠正 P0 残留措辞）：

| 后续阶段 | 内容 | 说明 |
|----------|------|------|
| DS-M02A | P2 适配器迁移：腾讯/美团/华为/百度 | 以本阶段契约为基础 |
| DS-M03A | P3 HTTP 可靠性、raw store、manifest、原子写入 | RawDocument 是入口 |
| DS-M04A | P4 ETL 增强（cleaner/normalizer/去重/质量明细） | 不改 0～100 quality_score |
| DS-M05A | P5 独立 Evidence 通道 | EvidenceDocument 是唯一契约 |
| DS-M06A | P6 MySQL/ES/Neo4j 存储集成 | 复用 F 现有 owner |
| E 的 demo/UUID/0-1/平行 clients | **永久禁止** | — |

## 10. DS-M02A 契约与验收边界

DS-M02A 迁移腾讯/美团/华为/百度适配器时必须遵守：

### 10.1 必须遵守的契约

1. 所有适配器输出必须通过 `CollectedJob.from_legacy_row()` 验证，默认 `allow_extra=False`。
2. 适配器输出字段必须完整覆盖 18 个 `LEGACY_JOB_FIELDS`。
3. 不得生成 `record_id` 或 `content_hash`（属于 ETL）。
4. 不得使用 UUID v4 作为 `postId`。
5. `skills` 必须使用 `|` 分隔符。
6. `fetchedAt` 必须是 ISO-8601 格式含时区。
7. 必须支持 `--offline` / mock backend 模式（CI 默认离线）。
8. 所有新增适配器提供 fixture 测试。

### 10.2 验收项

- [ ] 每个适配器 round-trip 测试通过 `CollectedJob.from_legacy_row()`。
- [ ] 离线 fixture 覆盖：合法 row、缺失字段、skills 分隔符保留。
- [ ] 不引入新的 HTTP 库或依赖。
- [ ] 不修改 `crawl_jobs_100k.py`。
- [ ] 不修改 `data/source_registry.csv`（如新增来源需经 DS-M00 流程）。

**本阶段不提供适配器实现代码。**

## 11. 已知限制

| 限制 | 影响 | 归属 |
|------|------|------|
| KG 55,110 vs 546 未决 | 旧 manifest 声称的 55,110 快照来源未证明 | DS-M00 已登记，P1 不处理 |
| `/api/health` 测试因服务未启动返回 degraded | 全量回归 1 failure（与 P0 一致） | 需启动存储服务后自行修复 |
| 前端依赖未安装 | 前端测试不可运行 | 不在 P1 范围内 |
| EvidenceDocument 无存储实现 | Evidence 数据尚不可写入 | DS-M05A + DS-M06A |
| RawDocument 无文件系统实现 | 原始响应尚不可存储 | DS-M03A |
| source_registry.csv 被动读取 | 新增来源需手动编辑 CSV | DS-M02A 后可扩展 |

## 附录 A：文件清单

### 本轮新增

```
scripts/data_collection/__init__.py
scripts/data_collection/contracts.py
scripts/data_collection/settings.py
scripts/data_collection/registry.py
tests/data_collection/__init__.py
tests/data_collection/test_contracts.py
tests/data_collection/test_settings.py
tests/data_collection/test_registry.py
tests/data_collection/test_import_side_effects.py
tests/data_collection/fixtures/minimal_registry.csv
docs/merge/DS-M01A-collection-contracts.md
```

### 未修改的 P0 文档

```
docs/merge/ADR-0001-data-collection-merge-guardrails.md   (未修改)
docs/merge/DS-M00-baseline-audit.md                        (未修改)
docs/merge/DS-M00-e-reference-classification.md            (未修改)
docs/merge/DS-M00-stage-gates.md                           (未修改)
```

## 附录 B：测试结果

- 目标测试（tests/data_collection）：**99 passed**，0 failed
- 全量回归：**463 passed，1 failed**
- 唯一失败：`test_fastapi_search_analysis_storage_happy_paths` — `/api/health` 返回 `degraded`（存储服务未启动），与 P0 基线一致
- 无新增失败
- compileall：通过
- import 检查：通过
