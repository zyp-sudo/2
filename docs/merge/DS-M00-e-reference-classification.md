# DS-M00：E 参考项目内容分类清单

> 审计日期：2026-07-20
> 参考项目路径：`E:\20267201813\数据采集\data_collection`
> 分类规则：
> - **A：思想采用**（design-only，不复制实现）
> - **B：重写后采用**（以 F 现有实现和契约为起点重新实现）
> - **C：禁止合入**

## 分类总览

### Python 源文件逐文件分类（25 个 `.py` 文件，每个恰好出现一次）

| # | 文件路径 | 分类 | 对应条目 | 说明 |
| --- | --- | --- | --- | --- |
| 1 | `config/__init__.py` | C | C12 | 空包初始化文件，无业务逻辑可采纳 |
| 2 | `config/settings.py` | B | B1 | 全局配置数据类，需以 F 的 Pydantic Settings 为起点重写 |
| 3 | `config/schema.py` | B | B2 | 统一 Schema 契约，字段须与 F 的 JOB_FIELDS 对齐 |
| 4 | `crawlers/__init__.py` | C | C12 | 空包初始化文件 |
| 5 | `crawlers/spiders/__init__.py` | C | C12 | 空包初始化文件 |
| 6 | `crawlers/spiders/academic.py` | B | B7 | 学术论文爬虫，需分流到独立 Evidence 通道 |
| 7 | `crawlers/spiders/base.py` | B | B3 | BaseSpider 基类，UUID 需替换，重试逻辑缺失需实现 |
| 8 | `crawlers/spiders/enterprise.py` | B | B5 | 企业官网爬虫，URL 模式参考，与 F 现有 adapter 需统一入口 |
| 9 | `crawlers/spiders/industry_report.py` | B | B8 | 行业报告爬虫，需分流到独立 Evidence 通道 |
| 10 | `crawlers/spiders/policy.py` | B | B6 | 政策文件爬虫，需分流到独立 Evidence 通道 |
| 11 | `crawlers/spiders/recruitment.py` | B | B4 | 招聘平台爬虫，URL 模式参考，实现须重写 |
| 12 | `etl/__init__.py` | C | C12 | 空包初始化文件 |
| 13 | `etl/cleaner.py` | B | B9a | 数据清洗逻辑，需以 F 的 normalize_text() 为契约重写 |
| 14 | `etl/deduplicator.py` | A | A3 | MinHash LSH 近似去重策略——仅采纳设计思想，不复制实现 |
| 15 | `etl/normalizer.py` | B | B9b | 数据规范化逻辑，需以 F 的 job_taxonomy.py 词表为唯一真相源 |
| 16 | `etl/quality.py` | A | A2 | 多维质量评分概念——仅采纳三维度思想，数值体系禁止合入 |
| 17 | `main.py` | A | A1 | 模块化入口 + --demo 模式架构——仅采纳设计模式 |
| 18 | `pipeline.py` | A | A1+A4 | Pipeline 分阶段编排 + raw/normalized 分层——仅采纳设计模式 |
| 19 | `storage/__init__.py` | C | C12 | 包初始化文件（396 B，含简单导出，F 有自己的存储模块结构） |
| 20 | `storage/es_client.py` | B | B12 | ES 客户端，F 已有唯一实现，索引 mapping 可参考 |
| 21 | `storage/file_storage.py` | B | B10 | 文件存储，需对齐 F 的 data/ 目录和 CSV 交换格式 |
| 22 | `storage/models.py` | B | B11a | SQLAlchemy ORM，F 已有 app/models/，不能创建平行实现 |
| 23 | `storage/mysql_client.py` | B | B11b | MySQL 客户端，F 已有 app/db/，不能创建平行实现 |
| 24 | `utils/__init__.py` | C | C12 | 空包初始化文件（0 B） |
| 25 | `utils/demo_data.py` | C | C4 | 合成数据生成器——所有输出含 example.com，禁止合入 |

**逐文件计数**：A=4，B=14，C=7，合计 25。✓

### 设计模式（概念级别，独立于文件计数）

| 模式 | 来源文件 | 分类 | 说明 |
| --- | --- | --- | --- |
| 模块化 Pipeline 分阶段架构 | `pipeline.py` | A | Crawlers → ETL → Storage 管道 |
| 多维质量评分概念 | `etl/quality.py` | A | completeness + freshness + consistency |
| 近似去重策略 | `etl/deduplicator.py` | A | MinHash LSH + fuzzy matching |
| Raw/Normalized 数据分层 | `pipeline.py`, `file_storage.py` | A | 原始产物与处理后数据分离 |

**设计模式计数**：4。

### 非代码产物组（独立于 Python 文件计数）

| 产物组 | 分类 | 说明 |
| --- | --- | --- |
| `data/processed/*`（7 个 JSON/JSONL 文件） | C | 全部来自 demo 模式，含 example.com |
| `data/raw/` | C | 空目录，无真实 HTTP 缓存 |
| `logs/*`（1 个日志文件） | C | Running in DEMO mode |
| `__pycache__/` + `*.pyc`（所有目录） | C | Python 字节码缓存 |
| `requirements.txt`（E 项目依赖） | C | 与 F 依赖集不同，禁止合并 |

**非代码产物组计数**：5。

### 汇总

| 口径 | A | B | C | 合计 |
| --- | --- | --- | --- | --- |
| Python 文件（25 个 `.py`） | 4 | 14 | 7 | 25 |
| 设计模式（概念级别） | 4 | — | — | 4 |
| 非代码产物组 | — | — | 5 | 5 |

---

## A 类：思想采用（Design-Only）

### A1. 模块化 Pipeline 架构

- **来源**：`pipeline.py` — `DataPipeline` 类
- **功能**：Crawlers → Cleaner → Normalizer → Deduplicator → QualityScorer → Storage
- **证据**：pipeline.py 第 97-259 行，分阶段执行
- **采用理由**：分阶段 ETL 管道设计清晰，各阶段职责单一，便于测试和替换
- **限制**：
  - F 已有 `etl_unify_jobs.py` 和 `build_full_pipeline.py`，不复制 E 的实现
  - F 的管道入口和输出契约不能改变
  - E 的"保存 raw"实为保存 processed（非原始 HTTP 响应），F 若需要真正的 raw storage 需全新设计

### A2. 多维质量评分概念

- **来源**：`etl/quality.py` — `QualityScorer` 类
- **功能**：completeness（40%）+ freshness（35%）+ consistency（25%）
- **证据**：quality.py 第 21-27 行维度权重定义
- **采用理由**：三维度思想可作为 F 未来质量评分升级的参考方向
- **限制**：
  - **不得改变 F 的 0～100 扣分制体系**
  - **不得改变 F 的 A/B/C/D 等级阈值（≥85 / 70-84 / 55-69 / <55）**
  - E 的 0～1 评分范围、指数衰减新鲜度公式与 F 不兼容
  - 三维度（completeness/freshness/consistency）仅作为未来可选的补充维度，不替换现有 12 条扣分规则

### A3. 近似去重策略

- **来源**：`etl/deduplicator.py` — `Deduplicator` 类
- **功能**：MinHash LSH + fuzzy text matching（相似度阈值 0.85）
- **证据**：deduplicator.py 第 19-58 行
- **采用理由**：近似去重是处理跨平台重复岗位的有效策略
- **限制**：
  - F 已有两层精确去重（`source + postId`、`title + company + city + responsibility 前 300 字`）
  - 近似去重应在精确去重之后作为第三层补充，不得替换现有两层
  - P1 实现时必须使用 F 的 `content_hash` 体系，不能引入新的哈希策略
  - similarity_threshold 需经 F 的数据集校准

### A4. Raw/Normalized 数据分层概念

- **来源**：`pipeline.py` 第 150-154 行，`file_storage.py` 目录结构
- **功能**：将原始爬取产物与清洗后数据分开存储
- **证据**：`data/raw/` 和 `data/processed/` 目录结构
- **采用理由**：raw/normalized 分层是可审计的数据治理模式
- **限制**：
  - E 的 "raw" 实际保存的是爬取后未经 ETL 处理的 UnifiedJobSchema 记录，不是真正的 HTTP 响应体
  - F 若需要真正的 raw storage（HTTP 响应缓存），需全新设计，不能复用 E 的实现
  - F 当前已有 `data/raw/china_jobs/` 目录结构

---

## B 类：重写后采用（以 F 契约为起点）

### B1. `config/settings.py`

- **功能**：全局配置数据类，含 crawler、proxy、Playwright、storage、ETL 参数
- **证据**：settings.py 第 8-55 行，使用 `@dataclass`
- **分类理由**：配置集中管理是良好实践，但 F 已有 `app/core/config.py`（Pydantic Settings），需以 F 的配置模型为起点
- **未来吸收方式**：
  - 新增采集专用配置类（如 `CrawlSettings`），继承 F 的环境变量模式
  - E 的 `retry_times`、`download_delay`、`concurrent_requests` 参数可参考，但需对齐 F 已有环境变量（`TENCENT_JOB_WORKERS` 等）
  - `proxy_enabled`、`playwright_headless` 在 F 实际接入 Scrapy/Playwright 前保持为计划参数
- **主要风险**：E 的 Settings 使用 `os.getenv` 硬编码默认值，与 F 的 Pydantic Settings 模式不一致

### B2. `config/schema.py`

- **功能**：UnifiedJobSchema dataclass、DataSourceType enum、DataFormat enum、QualityGrade enum
- **证据**：schema.py，定义统一数据契约
- **分类理由**：统一 Schema 是 E 最核心的设计贡献，但字段定义必须与 F 对齐
- **未来吸收方式**：
  - 以 F 的 `JOB_FIELDS`（crawl_jobs_100k.py 第 44-63 行）和 unified_jobs.csv 表头为唯一字段真值
  - E 的 `DataSourceType` enum 可参考但需对齐 F 的 `source_registry.csv` 中的 `sourceType` 分类
  - 新增字段只能追加（additive），不得删除或重命名 F 已有字段
  - `QualityGrade` enum 阈值必须使用 F 的 0-100 体系
- **主要风险**：E 的 Schema 包含 F 不存在的字段（`salary_min/max` 单位为 K 而非元/月，`abilities` 字段等）

### B3. `crawlers/spiders/base.py`

- **功能**：BaseSpider 基类，含 HTTP session 管理、rate limit、HTML 解析辅助、record 构建
- **证据**：base.py 第 27-144 行
- **分类理由**：Spider 基类抽象是有价值的设计，但实现使用 `requests` 库而非 Scrapy
- **未来吸收方式**：
  - F 的 `crawl_jobs_100k.py` 中 `SOURCE_CONFIGS` 字典和各类 `fetch_*` 函数是现有适配器契约
  - 新 BaseSpider 必须以 F 的 `JOB_FIELDS` 为输出契约
  - E 的 `_rate_limit()`、`_make_record()` 模式可参考
  - `_make_record()` 中的 `uuid.uuid4()` 必须替换为 F 的 `source + postId` 去重体系
  - 如果 F 决定升级到 Scrapy，`BaseSpider` 应继承 `scrapy.Spider` 而非 `requests.Session`
- **主要风险**：
  - E 声称支持 `retry_times=3`、`proxy_enabled`、`playwright_headless`，但 **BaseSpider 代码中未实际实现 retry 循环和 proxy 注入**
  - `_get()` 方法仅做单次请求 + `raise_for_status()`，无重试逻辑

### B4. `crawlers/spiders/recruitment.py`

- **功能**：RecruitmentSpider — 51job、BOSS Zhipin、Lagou 平台爬虫
- **证据**：recruitment.py 第 18-260 行
- **分类理由**：包含真实平台 URL 模式和 API 参数结构，但 fetch 实现是示例性质的
- **未来吸收方式**：
  - 各平台的 URL 模式和 API 参数（`PLATFORMS` 字典）可作为参考
  - `_parse_salary()` 的中国薪资格式解析逻辑设计良好，可重写后吸收
  - F 当前不包含 51job/BOSS/Lagou 适配器，这是新的来源拓展方向
  - 实现时必须使用 F 的 `JOB_FIELDS` 输出格式
- **主要风险**：
  - CSS 选择器（`div.el`、`p.t1 span`、`span.t2 a`）是硬编码的静态规则，各平台 DOM 变更后即失效
  - BOSS Zhipin 的 WAP API 已有反爬升级，当前 `_fetch_boss()` 使用的 `/wapi/zpgeek/search/joblist.json` 端点可能已失效
  - 仅抓取 3 页，单次运行覆盖率极低
  - `_extract_skills()` 是静态关键词匹配（37 个硬编码关键词），非 NER

### B5. `crawlers/spiders/enterprise.py`

- **功能**：EnterpriseSpider — 企业官网招聘页面爬虫
- **证据**：enterprise.py
- **分类理由**：企业官网招聘页面的爬取模式有参考价值
- **未来吸收方式**：F 已有腾讯/美团/华为/百度企业适配器，E 的模式可作为新增企业来源（如字节跳动、网易、阿里）的参考
- **主要风险**：与 F 的 `company_targets.csv` 和 `official_html` adapter 模式存在功能重叠，需统一入口

### B6. `crawlers/spiders/policy.py`

- **功能**：PolicySpider — 政策文件爬虫
- **证据**：policy.py
- **分类理由**：政策数据采集的概念有价值，但必须与岗位数据永久分流
- **未来吸收方式**：
  - 政策数据进入独立表（如 `policy_documents`），不得写入 `job_postings`
  - 使用 F 的独立 ES 索引
  - 岗位匹配、技能统计、图谱构建不得引用政策数据
- **主要风险**：E 将政策文件混入 `job_records` 表（`source_type=policy`），这是设计错误，不得继承

### B7. `crawlers/spiders/academic.py`

- **功能**：AcademicSpider — 学术论文爬虫
- **证据**：academic.py
- **分类理由**：同 B6，学术数据需永久分流
- **未来吸收方式**：同 B6，独立表/索引，不参与岗位匹配

### B8. `crawlers/spiders/industry_report.py`

- **功能**：IndustryReportSpider — 行业报告爬虫
- **证据**：industry_report.py
- **分类理由**：同 B6，行业报告数据需永久分流
- **未来吸收方式**：同 B6，独立表/索引，可作为趋势分析的补充数据源，但不计入岗位数量

### B9. `etl/cleaner.py` + `etl/normalizer.py`

- **功能**：数据清洗和规范化
- **证据**：cleaner.py (3530 B), normalizer.py (10915 B)
- **分类理由**：清洗/规范化逻辑有参考价值，但 F 已有 `etl_unify_jobs.py` 中的 `normalize_text()` 和 `transform()` 函数
- **未来吸收方式**：
  - 以 F 的 `job_taxonomy.py`（SKILL_ALIASES、SKILL_DIMENSIONS、CAPABILITY_GROUPS、ROLE_RULES）为唯一技能和分类词表
  - E 的 HTML 标签清理、空白规范化等辅助函数可参考
- **主要风险**：重复实现可能导致两套规范化逻辑不一致

### B10. `storage/file_storage.py`

- **功能**：文件系统存储，JSON 和 JSONL 格式输出
- **证据**：file_storage.py (6160 B)
- **分类理由**：文件存储是基础能力，但需对齐 F 的目录结构
- **未来吸收方式**：
  - 使用 F 的 `data/` 目录结构，不创建平行的 `data/processed/` 和 `data/raw/`
  - F 已有 CSV 为主要交换格式，JSON/JSONL 补充格式需与 CSV 保持数据一致
  - 秒级文件名（`jobs_20260515_161423.json`）可能导致同一秒多次运行覆盖，F 应采用更稳定的命名策略
- **主要风险**：E 使用相对路径（`./data/processed`），F 使用 `Path(__file__).resolve().parents[1] / "data"` 绝对路径

### B11. `storage/models.py` + `storage/mysql_client.py`

- **功能**：SQLAlchemy ORM 模型和 MySQL 客户端
- **证据**：models.py (5088 B), mysql_client.py (5229 B)
- **分类理由**：F 已有完整的 SQLAlchemy 模型（`app/models/`）和数据库会话管理（`app/db/`）
- **未来吸收方式**：不创建平行实现。F 的现有模型和客户端是唯一实现。E 的 `from_schema()` 转换模式和批量 upsert 逻辑可作为代码组织参考。
- **主要风险**：
  - 表名冲突：E 用 `job_records`，F 用 `job_postings`
  - 数据库名冲突：E 用 `job_graph`，F 用 `job_kg`
  - E 的 `session.merge()` 基于 ORM 主键（UUID v4），每次都插入新记录，**实际上不是 upsert**
  - F 的 `bootstrap_storage.py --sync` 使用 SHA-256 快照比较 + 临时表 upsert，机制完全不同

### B12. `storage/es_client.py`

- **功能**：Elasticsearch 客户端
- **证据**：es_client.py (13164 B)
- **分类理由**：F 已有 `app/services/es_client.py`（86 行）和 `app/services/es_mappings.py`
- **未来吸收方式**：不创建平行 ES client。F 的 `es_client.py` 是唯一实现。E 的索引 mapping 定义（如 `job_positions` 的字段结构）可作为 F 索引优化的参考，但索引名、字段名、分析器必须与 F 现有定义一致。
- **主要风险**：
  - 索引名冲突：E 用 `job_positions`，F 用 `job_index`
  - F 的 ES mapping 使用 IK 分词器（生产需安装），E 未定义分词器

---

## C 类：禁止合入

### C1. 数据产物（全部禁止）

| 路径/模式 | 禁止原因 | 证据 |
| --- | --- | --- |
| `data/processed/*.json` | demo 数据，含 `example.com` 域名 | `source_url: "https://report.example.com/0"` |
| `data/processed/*.jsonl` | demo 数据，UUID v4 主键 | `record_id: "73a388f7-9156-4fef-8e99-7995046ee472"` |
| `data/processed/*_demo_final.jsonl` | 文件名含 `demo`，明确标注为合成数据 | 文件名自证 |
| `data/processed/*_test.jsonl` | 测试数据 | 文件名含 `test` |
| `data/raw/` | 空目录 | 无实际内容 |

### C2. 日志文件（全部禁止）

| 路径 | 禁止原因 |
| --- | --- |
| `logs/pipeline_20260515.log` | 首行明确记录 "Running in DEMO mode with synthetic data" |
| 所有历史日志 | 全部来自 `--demo` 模式，无真实采集运行证据 |

### C3. 缓存与编译产物（全部禁止）

| 模式 | 禁止原因 |
| --- | --- |
| `__pycache__/`（所有目录） | Python 字节码缓存，不可作为实现依据 |
| `*.pyc` | 同上 |

### C4. `utils/demo_data.py`（21640 B）

- **禁止原因**：合成数据生成器。生成 200 条包含 `example.com`、UUID v4、随机技能列表的假岗位记录。其存在证实了 E 项目没有真实采集运行证据。
- **证据**：`main.py` 第 58 行 `from utils.demo_data import generate_demo_records`，`--demo` 模式调用 `generate_demo_records(count=200)`

### C5. `requirements.txt`（E 项目）

- **禁止原因**：E 的依赖集（`requests`、`beautifulsoup4`、`lxml`、`sqlalchemy`、`elasticsearch`、`pymysql`、`python-dateutil`、`numpy`）与 F 的 `requirements.txt` 不同。直接合并会导致依赖冲突。F 的 `requirements.txt` 是唯一依赖声明。

### C6. UUID v4 主键策略

- **来源**：`base.py` 第 108 行 `record_id=str(uuid.uuid4())`
- **禁止原因**：随机 UUID 无法支持跨运行幂等 upsert。每次运行生成新 UUID → 每次都是新记录 → 不可能去重。F 使用 `source + postId` 和 `content_hash` 做确定性去重。

### C7. 0～1 质量分体系

- **来源**：`etl/quality.py`、`storage/models.py` 第 56 行 `quality_score = Column(Float)`
- **禁止原因**：与 F 的 0～100 INT 体系不兼容。直接合入会导致 0.85 被截断为 0 或 85（语义完全错误）。

### C8. 政策/报告/论文与岗位混存

- **来源**：E 的 Pipeline 将 `recruitment`、`enterprise`、`policy`、`academic`、`industry_report` 五种来源全部写入同一 `job_records` 表
- **禁止原因**：污染岗位搜索、技能统计、匹配评估。E 的 processed 数据中包含"中国数字经济就业发展研究报告"作为 job_title 的记录，这是严重的设计错误。

### C9. 全局 Root Logger Handler 操作

- **来源**：`pipeline.py` 第 286-290 行 `root_logger.handlers.clear()` + `root_logger.addHandler()`
- **禁止原因**：清除全局 root logger 的所有 handler 会影响同一进程中其他库的日志输出。F 使用 `app/core/logging_config.py` 统一管理日志。

### C10. 秒级文件名策略

- **来源**：`file_storage.py` — 使用 `datetime.now().strftime('%Y%m%d_%H%M%S')` 生成文件名
- **禁止原因**：同一秒内多次运行会覆盖文件。

### C11. `hash(url)` 用于存储路径

- **来源**：`file_storage.py`
- **禁止原因**：Python 的 `hash()` 在不同进程间不稳定（PYTHONHASHSEED），不能作为持久化路径键。

### C12. 空 `__init__.py` 包初始化文件（共 6 个）

- **来源**：`config/__init__.py`、`crawlers/__init__.py`、`crawlers/spiders/__init__.py`、`etl/__init__.py`、`storage/__init__.py`、`utils/__init__.py`
- **分类理由**：这些文件是 E 的包结构初始化模块。`config/__init__.py`、`crawlers/__init__.py`、`crawlers/spiders/__init__.py`、`etl/__init__.py`、`utils/__init__.py` 均为空文件（0 B）；`storage/__init__.py` 含 396 B 的简单模块导出。F 已有自己的 `app/` 包结构（`app/__init__.py`、`app/models/__init__.py` 等），E 的包初始化文件不具备独立业务逻辑，不得复制或覆盖 F 的包结构。
- **禁止原因**：F 的包组织由现有模块职责决定，不得引入 E 的包层次或 `__init__.py` 导出。

---

## 跨切面注意事项

### 所有 Spider 的共性判断

5 个 Spider（recruitment、enterprise、policy、academic、industry_report）的 `crawl()` 方法均声称爬取真实平台，但代码中的 fetch 实现是**示例性质**的通用 selector，未经验证能在真实平台上稳定运行。全部作为 B 类处理——保留其 URL 模式、API 参数结构和解析思路，但实现必须重写。

### E 项目运行证据总结

- 唯一日志文件（`pipeline_20260515.log`）首行："Running in DEMO mode with synthetic data"
- 7 个 processed JSON/JSONL 文件，全部含 `example.com` 或文件名含 `demo`/`test`
- 无任何真实 HTTP 响应缓存（`data/raw/` 为空目录）
- 结论：**E 项目没有真实采集运行证据**。所有输出均来自 `generate_demo_records(count=200)`。

### 不可能直接复制的根本原因

1. **数据真实性为零**：E 的所有输出都是合成数据。
2. **质量分体系不可调和**：0～1 vs 0～100。
3. **ID 策略不可调和**：UUID v4 vs 业务 ID。
4. **存储 Schema 冲突**：表名、数据库名、索引名均不同。
5. **数据分类错误**：政策/报告/论文混入岗位表。
6. **依赖集不同**：E 用 `requests` + `bs4`，F 的长期路线是 Scrapy + Playwright。
