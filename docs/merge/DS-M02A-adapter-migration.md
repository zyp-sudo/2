# DS-M02A / DS-M02B：P2 适配器迁移与独立验收

> 版本：2.1（经 DS-M02BR 终验收口纠偏）
> 日期：2026-07-21
> 阶段：DS-M02BR（P2 终验收口修复 + 独立审计）
> 状态：**修复后通过**（22/22 门禁满足）

## 1. 目标

将 F 项目 `crawl_jobs_100k.py` 和 `crawl_tencent_jobs.py` 中已验证的腾讯、美团、华为、百度四个岗位采集逻辑，迁移到 `scripts/data_collection/adapters/` 下独立的、可离线测试的适配器模块，并完成 DS-M02B 独立验收 + 最小修复。

## 2. 非目标

- 不实现真实 HTTP transport（→ P3/DS-M03A）
- 不实现重试、限速、raw store、manifest、原子写（→ P3）
- 不修改旧入口（`crawl_jobs_100k.py`、`crawl_tencent_jobs.py`）
- 不写 `data/` 目录
- 不新增第五来源或海外来源
- 不实现 dedupe（跨来源全局）、normalizer、content_hash 生产字段（→ ETL/P4）；Tencent 来源内 PostId 去重（匹配旧 `collect_post_ids`）属本阶段
- 不开始 DS-M03A

## 3. P0/P1 护栏

- P0 四文档、P1 十二文件、四个旧 oracle、八个关键数据文件——28 项受保护基线，DS-M02B 结束前后 SHA-256 完全一致（逐项确认）
- 所有 P0/P1 约束保持有效

## 4. 四来源 Registry 与旧实现映射

| registry sourceId | sourceName | type | status | 旧函数位置 |
|---|---|---|---|---|
| `tencent_careers` | Tencent Careers | official_enterprise_api | active | `crawl_tencent_jobs.py::write_outputs` |
| `meituan_careers` | Meituan Careers | official_enterprise_api | active | `crawl_jobs_100k.py::meituan_rows` |
| `huawei_careers` | Huawei Careers | official_enterprise_api | active | `crawl_jobs_100k.py::huawei_rows` |
| `baidu_careers` | Baidu Careers | official_enterprise_site | active | `crawl_jobs_100k.py::baidu_rows` |

## 5. Base/Transport/Adapter/Error 设计

### 5.1 AdapterRequest

不可变 dataclass（`frozen=True, slots=True`）：source_id, stage, method, url, params, body, headers, page。纯数据，不执行 I/O。

**DS-M02B 修复**：params/body/headers 通过 `__post_init__` 防御性复制为 `MappingProxyType`，调用方无法在构造后修改请求，原始输入 dict 后续变化不影响已构造的请求。测试反证确认：构造后修改原始 dict → 请求不变；直接对 req.params[key] 赋值 → TypeError。

### 5.2 AdapterTransport (Protocol)

注入式接口：`fetch(request: AdapterRequest) -> object`。生产实现在 DS-M03A 提供（真实 HTTP client）。测试使用内存 fake。

### 5.3 JobAdapter (Protocol)

`source_id: str`, `source_name: str`, `collect(transport, *, limit, fetched_at) -> List[CollectedJob]`。

### 5.4 AdapterError 层次

- `AdapterError`（基类）：含 source_id、stage 上下文
- `TransportError`：包装 transport 异常，链式保留 cause
- `ParseError`：响应结构/类型错误
- `SelectionError`：适配器选择/分发失败
- `ContractError`：CollectedJob 契约验证失败

所有错误包含 source_id 和 stage。错误消息不含 cookie、authorization、token、完整响应正文或真实凭据。

### 5.5 不实现 live transport 的原因

Transport Protocol 只定义接口。真实 HTTP client、重试、限速、代理、并发等属于 DS-M03A 的职责。P2 的"offline"由注入式 Transport + synthetic fixture + socket guard 实现。

## 6. 四来源请求/响应/18 字段映射

### 6.1 TencentAdapter

- **Query**: GET `careers.tencent.com/tencentcareer/api/post/Query` → `Data.Posts`（array）
- **Detail**: GET `.../ByPostId?postId=...` → `Data`（object）
- **两阶段**: Query 收集 PostId（按 PostId 去重），Detail 获取完整字段
- **Skills**: 使用旧 `crawl_tencent_jobs.py` 的简单子串匹配算法（`SKILL_ALIASES` + `alias.lower() in lowered`），**不使用** `etl_unify_jobs.extract_skills`（taxonomy regex）。这是刻意保留的旧语义——腾讯已采集数据依赖此算法。文本组合使用旧三字段 `\n`.join（标题、职责、要求），与 `write_outputs()` 完全一致。
- **Cleaning**: 使用旧 `crawl_tencent_jobs.py::clean()`（`\r`→`\n` 后 collapse whitespace）而非 `normalize_text`。
- **URL**: 使用旧 `tencent_job_url`（PostURL 空时 fallback `http://careers.tencent.com/jobdesc.html?postId=...`）。
- **字段映射**: 与 `crawl_tencent_jobs.py::write_outputs()` 逐字节一致——18 字段名称、顺序、值完全相同；旧 SHA-256 = 新 SHA-256（见 §9）。
- **分页终止**: 首响应 `Data.Count` 控制总页数（Count=20 且首页满 20 → 不再请求第 2 页；Count=21 → 请求第 2 页）；非法 Count（非数字、bool、负数）→ ParseError；`len(posts) < 20` 为兜底终止。Count 语义与旧 `collect_all_posts()` 一致。
- **并发顺序**: 旧 `fetch_details()` 使用 `concurrent.futures`，detail 完成顺序非确定性。adapter 以 PostId 顺序确定性请求 details，因此端到端 row 顺序与旧代码不保证一致。oracle 比较见 §9。
- **Non-dict item**: 抛 ParseError（含 index + page 上下文），不静默跳过

### 6.2 MeituanAdapter

- **请求**: POST `zhaopin.meituan.com/api/official/job/getJobList`
- **响应**: `data.list`（array）；`data.page.totalPage`
- **字段**: cityList/department `|` 拼接，jobDuty/desc → responsibility，jobRequirement/highLight/otherInfo fallback 顺序
- **时间**: `firstPostTime/refreshTime` 毫秒转 ISO（`millis_to_iso`；None → `""`）
- **分页终止**: `page_no >= data.page.totalPage`（page 缺失/None/{} → `len(items) < page_size` 兜底；page 为非 dict → ParseError；totalPage 非法值：非数字字符串、float、bool、负数、0、>200 → ParseError，不抛裸 ValueError，不长循环）
- **Non-dict item**: 抛 ParseError
- **错误**: data/list 缺失/类型错误、非法分页元数据 → ParseError

### 6.3 HuaweiAdapter

- **请求**: GET `career.huawei.com/reccampportal/.../page/{size}/{no}`
- **响应**: `result`（array）；`pageVO.totalPages`
- **字段**: title=jobname/nameCn/externalJobName fallback；postId=positionReqCode/advertisementCode/jobId fallback
- **城市**: `extract_city_parts`（与旧函数完全一致）
- **分页终止**: `page_no >= pageVO.totalPages`（pageVO 缺失/None/{} → `len(items) < page_size` 兜底；pageVO 为非 dict → ParseError；totalPages 非法值：非数字字符串、float、bool、负数、0、>100 → ParseError，不抛裸 ValueError，不长循环）
- **Non-dict item**: 抛 ParseError

### 6.4 BaiduAdapter

- **请求**: GET `talent.baidu.com/jobs/social-list?pageNum=...`
- **响应**: HTML 字符串，通过 `extract_json_array_after` 提取 JSON array
- **三态语义（DS-M02B 修复）**：
  - Marker 未找到 → 返回 `[]`（合法：此 marker 无数据）
  - Marker 找到 + 合法 JSON array → 返回解析后的 list（可能为 `[]`）
  - Marker 找到 + 解析失败/结构损坏（`[` 缺失、JSON 非法、数组未终止）→ ParseError
- **Marker 优先级**: `"listDetailData"` → `"jobList"`。Primary 有数据 → 忽略 secondary；Primary 空 `[]` + secondary 有数据 → 使用 secondary（匹配旧 `or` 语义）；Primary 缺失 + secondary 有数据 → 使用 secondary；Primary malformed → ParseError（不 fallback 到 secondary）
- **响应类型**: 必须为 str（HTML），bytes/dict → ParseError
- **JSON 提取**: 正确处理字符串、转义、嵌套括号、`undefined→null`
- **Marker 完全缺失** → ParseError（结构变化）
- **合法空数组** → 正常终止分页
- **分页终止**: `len(items) < page_size(10)` 或 无新增 row
- **Non-dict item**: 抛 ParseError

## 7. 分页/limit/空页/malformed 语义（DS-M02B 完整矩阵）

| 场景 | 行为 | 覆盖 |
|---|---|---|
| `limit <= 0` | 返回空列表，不调用 transport | 四来源 |
| 合法空页（list=[], result=[], Posts=[], array=[]） | 正常终止分页，返回已收集结果 | 四来源 |
| 第一页非空、第二页空 | 结果顺序和请求页码正确 | legacy equiv |
| 跨页场景（≥2 页，足量 items） | 通过 legacy equiv + 多页 fixture 验证 | legacy equiv |
| `limit=1 / page_size / page_size+1 / 大于总量` | 按旧行为截断 | 适配器测试 |
| Malformed（缺失 key、类型错误） | 抛 ParseError（含 source_id + stage） | 四来源 |
| Non-dict item | 抛 ParseError（含 index + page），不 continue | 四来源 |
| 非法 totalPage/totalPages 元数据 | 抛 ParseError，保留 cause | Meituan/Huawei |
| Transport 异常（query/list/detail 各 stage） | 链式抛 TransportError（含 cause + source/stage） | 四来源 |
| Baidu marker 缺失/`[`缺失/截断/非法 JSON | ParseError，不伪装空页 | Baidu |
| 响应类型错误（bytes、null 等） | ParseError | 四来源 |

## 8. Fixture 清单

全部位于 `tests/data_collection/fixtures/adapters/`，**完全合成数据，不含生产数据，不声明真实 API 当前可用**。

| Fixture | 用途 | 内容 |
|---|---|---|
| `tencent_query_page1.json` | Query 阶段 | 2 岗位（fixture-tc-001, 002） |
| `tencent_query_empty.json` | Query 空页 | Posts=[] |
| `tencent_query_malformed.json` | Query 无 Data | 只有 Code/Message |
| `tencent_detail_tc001.json` | Detail（含全部字段） | fixture-tc-001 |
| `tencent_detail_tc002.json` | Detail（ComName 空、PostURL 空） | fixture-tc-002 |
| `meituan_page1.json` | Meituan 有效页 | 2 岗位 + totalPage=1 |
| `meituan_page_empty.json` | Meituan 空页 | list=[] |
| `meituan_malformed.json` | Meituan 无 data | 只有 code/msg |
| `huawei_page1.json` | Huawei 有效页 | 2 岗位 + totalPages=1 |
| `huawei_page_empty.json` | Huawei 空页 | result=[] |
| `huawei_malformed.json` | Huawei 无 result | 只有 errorCode |
| `baidu_page1.html` | Baidu 有效页 | 2 岗位（含 listDetailData） |
| `baidu_page_empty.html` | Baidu 空页 | listDetailData=[] |
| `baidu_malformed.html` | Baidu 无 marker | 500 error HTML |

所有 ID 使用 `fixture-*` 前缀，时间戳使用占位值（`1751467200000`），URL 均为自由构造。

## 9. 新旧 Oracle 对账（DS-M02B 真实验证）

### 方法

对四种来源使用 monkeypatch 将旧函数的 **网络 request helper**、**`now_iso`**、**`time.sleep`** 和 **输出目录** 替换。**旧 `extract_skills`、`clean`、`tencent_job_url`、字段映射、fallback 或任何解析/规范化算法均未 monkeypatch**。

新适配器通过注入式 Transport 消费相同 synthetic fixture。比较原始行数、原始顺序、18 字段名称/大小写/顺序和值（不排序、不删字段、不二次归一化）。

### 结果

| 来源 | 岗位数 | 旧 SHA-256 | 新 SHA-256 | 对账 |
|---|---|---|---|---|
| Meituan | 2 | `8cabd00a6692b506a2cac3672497ddb6e4746e57cda9b2ebe34d294f0b12200c` | `8cabd00a6692b506a2cac3672497ddb6e4746e57cda9b2ebe34d294f0b12200c` | ✅ |
| Huawei | 2 | `a7e9a63525807afb62178df85962197ad1bb66dd715e39d938142a3bbd524eb5` | `a7e9a63525807afb62178df85962197ad1bb66dd715e39d938142a3bbd524eb5` | ✅ |
| Baidu | 2 | `3c200a883a2b584dfc081d74d6824a394596bc82baa81c7fae8a7f8ae4cd5db7` | `3c200a883a2b584dfc081d74d6824a394596bc82baa81c7fae8a7f8ae4cd5db7` | ✅ |
| Tencent | 2 | `32a117e1fa0f2594aed8c2788ecb365ff8f7742ae14ca815a6fd2fd37bbd571a` | `32a117e1fa0f2594aed8c2788ecb365ff8f7742ae14ca815a6fd2fd37bbd571a` | ✅ |

### Tencent skills 关键差异

旧 `crawl_tencent_jobs.py::extract_skills` 使用 `SKILL_ALIASES`（来自 `job_taxonomy.SKILL_ALIASES`）的简单子串匹配（`alias.lower() in lowered`）。新 TencentAdapter **内联复制了相同算法**——不从 `etl_unify_jobs` 导入 extract_skills，而是自包含 `_tencent_extract_skills` 函数 + `scripts.job_taxonomy.SKILL_ALIASES`（只读引用）。

**DS-M02B 验证**：旧 `write_outputs()` 的 skills 未 monkeypatch；新 adapter 的 `_tencent_extract_skills` 输出与旧 `extract_skills` 逐字节一致。Tencent 的旧 skills 语义被保留，不统一为其他三来源的 ETL 提取算法。

## 10. Registry 选择与不可变映射（DS-M02B 修复）

### 10.1 真实选择验证

```python
settings = CollectionSettings.from_env({})
registry = load_registry()
adapters = select_adapters(settings, registry)
# → [tencent_careers, meituan_careers, huawei_careers, baidu_careers]
```

**DS-M02B 修复**：`SourceStatus` 是 `str, Enum`，`str(SourceStatus.ACTIVE)` 为 `'SourceStatus.ACTIVE'` 而非 `'active'`。修复使用 `status.value` 比较。

### 10.2 错误处理

- `SOURCE_ADAPTER_MAP` 使用 `MappingProxyType`，写入或删除触发 TypeError
- unknown source → SelectionError（不是 silent skip）
- registry 缺失 → SelectionError（不是 silent skip）
- non-active/unimplemented → SelectionError（不是 silent skip）
- `ALLOW_FOREIGN_SOURCES=0` 阻止 disabled_foreign；设为 1 也不凭空产生本阶段未实现的海外 adapter
- default `china` 不启用 Alibaba、NetEase、公共就业、planned 或 supported 来源

## 11. Import 副作用（DS-M02BR 终验修正）

- `base.py` 不再对 `sys.path` 做任何 `insert/append/remove` 操作——ZERO path mutation
- `normalize_text` 内联实现于 `base.py`（三行标准库），与旧 `etl_unify_jobs.normalize_text` 逐参数一致
- `extract_skills` 通过正常包导入 `scripts.job_taxonomy`（无需路径 hack）
- 子进程 sys.path Spy 测试确认：生产模块导入期间 insert/append/remove 事件 = 0
- 子进程 guard 测试确认：socket.create_connection、socket.connect、connect_ex、urllib.urlopen 调用 = 0
- os.environ 完整 key+value 快照前后相同（非仅 key 集合）
- 8 项 data 文件路径/长度/SHA-256 不变
- 14 项 fixture 文件路径/长度/SHA-256 不变

## 12. content_hash 所有权

- adapter 只输出 18 字段 legacy row，**未新增 `content_hash` 字段**
- 同一组新旧等价行经现有 `scripts.etl_unify_jobs.py::content_hash()` 产生相同 digest
- 覆盖：四来源普通 fixture 各 2 行 + 四来源空 ID 各 1 行 + Tencent 2 行 → 全部新旧逐对一致
- 固定 synthetic 回归快照：`{'title': 'Java Developer', 'company': 'TestCorp', 'city': 'Beijing', 'responsibility': 'Develop backend services', 'requirement': 'Java Spring MySQL'}` → `8161ac41f56e0d9b2607eee6`
- `content_hash` 所有权仍在现有 ETL；本阶段只验证一致性

## 13. 旧入口/本地导入/merge/reset 保留

- `crawl_jobs_100k.py`、`crawl_tencent_jobs.py`、`etl_unify_jobs.py`、`job_taxonomy.py` 字节级不变
- 旧入口继续作为回滚路径
- 旧入口仍未切换到新 adapter——此切换属于后续阶段
- `crawl_jobs_100k.py --offline` 仍禁止运行且并未实现

## 14. `crawl_jobs_100k.py --offline` 历史门禁冲突

`DS-M00-stage-gates.md` 第 195 行残留"`crawl_jobs_100k.py` 的 `--offline` 模式可通过所有契约测试"表述。

**事实**：
1. 当前旧脚本没有 argparse 或 `--offline` 参数；额外 argv 被忽略
2. 直接运行旧脚本可能触发真实采集和数据写入
3. 本阶段严禁联网和改数据

**处理**：绝对没有运行 `python scripts/crawl_jobs_100k.py --offline`。本阶段的"offline"由注入式 Transport + synthetic fixture + socket guard 实现。

## 15. P3 归属

以下能力明确属于 DS-M03A/P3，本阶段未实现：
- 真实 HTTP client（urllib/requests/httpx/aiohttp）
- 重试、限速、sleep、代理、并发、熔断
- raw store / manifest / 原子写
- 生产 transport.py / pipeline.py / cli.py
- ETL 增强、数据库或索引
- 旧入口切换

## 16. DS-M02B 已修复的 12 类缺陷

| # | 缺陷 | 根因 | 修复 |
|---|---|---|---|
| 1 | Registry 选择返回 0 适配器 | `str(SourceStatus)` ≠ `"active"` | 使用 `status.value` 比较 |
| 2 | Registry 错误被静默跳过 | `continue` 吞错 | missing/non-active/unimplemented → SelectionError |
| 3 | SOURCE_ADAPTER_MAP 可变 | 普通 `dict` | `MappingProxyType` |
| 4 | `sys.path` 被修改 | `insert(0, ...)` | **DS-M02BR 终验修正**：完全移除所有 sys.path 操作；normalize_text 内联实现；spy 测试确认 import 期间 sys.path 事件 = 0 |
| 5 | `millis_to_iso(None)` → `"None"` | `str(None)` | `str(value or "")` |
| 6 | Tencent skills monkeypatch 换 oracle | 旧 extract_skills 被替换 | 新 adapter 内联旧算法 |
| 7 | Baidu malformed → 空页 | 三态未区分 | 三态 `extract_json_array_after` |
| 8 | Non-dict item 静默跳过 | `continue` | ParseError with index/page |
| 9 | 非法 pagination → 裸 ValueError | 直接 `int()` | try/except → ParseError with cause |
| 10 | 空 ID sourceUrl 潜在不一致 | 未对账 | legacy equiv 覆盖 + SHA-256 一致 |
| 11 | AdapterRequest 浅层 frozen | mutable dict inside frozen | `__post_init__` 防御性复制 + MappingProxyType |
| 12 | 文档夸大 | 多处不实声明 | 本文档已修正 |

## 17. 文件清单（29 个 P2 文件，结束指纹见 §18）

### 生产代码（7）
| 文件 | 说明 |
|---|---|
| `scripts/data_collection/adapters/__init__.py` | 适配器映射、select_adapters、MappingProxyType、foreign guard |
| `scripts/data_collection/adapters/base.py` | AdapterRequest（深度只读）、Transport/JobAdapter Protocol、Error 层次、通用 helpers |
| `scripts/data_collection/adapters/tencent.py` | TencentAdapter：旧 skills/clean/URL |
| `scripts/data_collection/adapters/meituan.py` | MeituanAdapter：non-dict error、pagination guard |
| `scripts/data_collection/adapters/huawei.py` | HuaweiAdapter：non-dict error、pagination guard |
| `scripts/data_collection/adapters/baidu.py` | BaiduAdapter：三态 JSON 解析 |
| `docs/merge/DS-M02A-adapter-migration.md` | 本文件（DS-M02B 更新） |

### 测试代码（8）
| 文件 | 说明 |
|---|---|
| `tests/data_collection/adapters/__init__.py` | Package init |
| `tests/data_collection/adapters/test_base.py` | AdapterRequest 深度只读、millis_to_iso、真实 registry 选择、SOURCE_ADAPTER_MAP 不可变 |
| `tests/data_collection/adapters/test_tencent.py` | TencentAdapter |
| `tests/data_collection/adapters/test_meituan.py` | MeituanAdapter + non-dict/pagination error |
| `tests/data_collection/adapters/test_huawei.py` | HuaweiAdapter + non-dict/pagination error |
| `tests/data_collection/adapters/test_baidu.py` | BaiduAdapter + 三态 JSON + malformed 集成 |
| `tests/data_collection/adapters/test_legacy_equivalence.py` | 四来源新旧对账（未替换旧 skills/clean/URL/fallback） |
| `tests/data_collection/adapters/test_offline_guard.py` | Socket/urllib/data 门禁 |

### Fixtures（14）
14 个合成 fixture 文件（见 §8），全部使用 `fixture-*` 占位 ID。

## 18. DS-M02BR 终验收口验证结果

### 测试统计
- **Adapter 测试**: 227 passed, 0 failed, 0 error, 0 skip
- **Adapter 覆盖率**: 90.05%（Meituan 91%, Huawei 93%, Tencent 86%, Baidu 93%, base 92%, `__init__` 84%）
- **Data collection 测试**: 381 passed
- **完整项目**: 602 passed, 1 failed（仅 P0 baseline: `test_fastapi_search_analysis_storage_happy_paths` — health degraded，Milvus/ES 未连接）
- **完整项目覆盖率**: 68.24%

### Canonical SHA-256（18 字段插入顺序，无 sort_keys，无归一化）

| 来源 | 场景 | 行数 | 旧 SHA-256 | 新 SHA-256 |
|------|------|------|-----------|-----------|
| Meituan | normal (2 jobs) | 2 | `26fd68ed158a2b351cf174d0f459d666582d219fdac2342a1245fda43ceb171e` | 同 |
| Meituan | empty ID | 1 | `f7f9851f0497b475714e1c8c336dd52621c6cab1b08d0f35a6649534a6cadb9e` | 同 |
| Huawei | normal (2 jobs) | 2 | `757aa37aaa82b83b065e0d8dcf820b9dc33244cd095ae25b21236b2aeb8ab04c` | 同 |
| Huawei | empty ID | 1 | `d3335fad6a290e8f4d30d2b18610a326f6bd5aacf954a07c2be6d7d0ab795c9f` | 同 |
| Baidu | normal (2 jobs) | 2 | `279aeca0f0908ac323ed529d8c9f61fca9596c05d5d50d84889fdefb896153e9` | 同 |
| Baidu | empty ID | 1 | `96f96a9ec79db177511a93ec809371ce938c4356c15dcf252764b8ca8c4a33d1` | 同 |
| Tencent | normal (2 jobs) | 2 | `0c745d6f554971b8d56ccc5b3184110efccbfa62acb42490f32c693368c64950` | 同 |

多页 SHA-256 通过 `_assert_rows_match` 验证一致（Meituan 101 行、Huawei 101 行、Baidu 11 行、Tencent 21 行），值见测试断言。

### 22 条退出门禁：22/22 通过

### 16 类缺口关闭状态
全部 16 类缺口已在本轮关闭：selection non-active fail-fast、sys.path zero-op、SOURCE_ADAPTER_MAP 不可变、AdapterRequest 递归 deep-freeze、空 ID URL 一致、四来源真实多页、Tencent Count 页数语义、真重复 ID 去重/保留、pagination 全边界 guard、Baidu primary→secondary fallback、TransportError 安全消息、ContractError 包装、18 字段 canonical SHA、content_hash 全场景、offline guard 强化、文档真实性。

## 19. 已知限制（P2 范围外 / P3 归属）

1. 未实现跨来源 limit 均衡分配（旧 `china_company_rows` 的递增分配逻辑）
2. 旧 Tencent 并发 `fetch_details()` 完成顺序非确定性——adapter 以确定性顺序请求 details，端到端顺序不完全一致（已文档记录）
3. 真实 HTTP transport、重试、限速、代理、并发、raw store、manifest、原子写 → P3/DS-M03A
4. 旧入口切换属于后续阶段

## 20. 下一步

DS-M02BR 终验收口纠偏完成。22/22 门禁满足。具备生成 DS-M03A 提示词的条件，需显式授权。
