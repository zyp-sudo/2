# TalentMatch 招聘趋势洞察第二轮——退回补修提示词

## 审核结论

你提交的“最终结果：修复后通过”不予签收，退回补修。

本轮复核确认：64 项 taxonomy 自测、7 项 pytest、前端 lint/build 均通过；Java 源码也已使用 JDK 21 直接编译成功。但真实数据未重建、Java 刷新端点未实现、缓存版本策略未落地、前端仍有多处数据与绘图错误，因此不能宣称完成。

唯一工作目录：`F:\20260706\talentmatch-two`

禁止 `git reset`、`git checkout`、`git clean`，不得覆盖用户现有改动，不得提交或推送。

## 复核中已复现的阻断问题

### P0-1：生产读取的数据仍是污染数据

1. 当前 `data/kg/role_aliases.csv` 仍有 26,388 条别名映射为 `backend-engineer`，没有执行修复后的重建。
2. 当前 Java `/api/evolution?jobId=java-backend-engineer` 仍返回 20 个技能，包括 `Design、Marketing、Product、Security、Testing、Unity` 等明显受污染项。
3. 当前 `data/kg/kg_manifest.json` 仍是 2026-07-15 历史产物，且没有新 `input_hash`。
4. 用当前 546 条 ETL 在临时目录试构建只能得到 2025-12 至 2026-07、273 个角色；它不能无提示替代原 55,110 条、22 个月的历史趋势。
5. Git HEAD 中的 `data/etl/unified_jobs.csv` 也是 546 条，不是报告声称可直接选择的 55,110 条输入。必须实际定位或重建历史来源，而不是把“用户手动选择”留作交付后的任务。

修复要求：

- 查清 55,110 条历史数据可恢复来源。优先核对 `data/warehouse/elasticsearch_jobs.ndjson`、历史采集 CSV、Git 可用对象及去重规则。
- 在临时目录构造“历史 + 当前增量”的一致输入，记录来源、记录数、哈希、年月范围和去重结果。
- 先审计后原子发布，不得直接覆盖用户当前采集 CSV。
- 发布后重新统计强负例、各规范岗位数量、Top 技能、技能证据数和年月范围。
- 如果无法可靠恢复历史输入，则必须明确判定阻塞，不能改用 546 条后仍声称通过。

### P0-2：Java 刷新接口并不存在

`talentmatch-frontend/server.ts` 在 `refresh=1` 时请求 `${javaBase}/api/refresh`，但 `backend/src/com/xh202621/App.java` 没有注册 `/api/refresh`。

运行时已复现：请求 `/api/refresh` 返回的是根路由 `{service: "xh-202621-backend", status: "ok"}`，没有 `refreshed` 字段，说明 Node 的“通知 Java 重载”是无效调用。

修复要求：

- 在 `App.java` 注册真实 `/api/refresh`，只允许合理的方法，调用 `knowledgeService.refresh()` 并返回明确 JSON。
- Node 必须检查刷新响应状态和 `refreshed === true`；失败时不能继续标记为成功刷新。
- 添加自动化/脚本验证：修改临时数据版本后 refresh 能使后续 evolution 返回新版本。

### P0-3：缓存没有按数据版本工作，且会被本地样例污染

当前实现存在以下事实错误：

1. 注释写“same job_id + datasetVersion upsert”，实际数据库表没有 `dataset_version` 列，唯一索引是 `(job_id, fetched_at)`；时间戳天然不同，不能去重，也不能按版本失效。
2. `saveTrend` 仍是普通 INSERT，不是 upsert。
3. `latestTrend` 只按 `job_id` 查询，缓存键不包含数据版本。
4. 本地样例 `local-sample` 和 stale 结果仍会经过统一的 `saveTrend.run(...)` 写入缓存，Java 恢复后 5 分钟内可能继续返回样例。
5. 缓存命中分支只展开 `{evolution, insight}`，没有恢复顶层 `datasetVersion、generatedAt、dataSource`。运行时已复现缓存命中后这三个字段为空。
6. `executeRequest()` 在命中同步缓存时会先执行 `finally { inflightRequests.delete(...) }`，随后外层才 `inflightRequests.set(...)`，导致一个已完成 Promise 永久残留在 map，后续请求可能一直复用旧结果，TTL 形同虚设。

修复要求：

- 数据库迁移增加 `dataset_version、data_source、is_stale` 等必要字段；唯一键至少为 `(job_id, dataset_version)`，明确是否保留历史快照。
- 先确定当前数据版本再查缓存；版本变化必须失效。
- 只缓存真实 Java 成功响应；local-sample 不写正式缓存，stale 返回不能覆盖最后成功快照。
- 缓存命中与刷新响应必须返回完全相同的元数据结构。
- 重写 in-flight 生命周期，确保任何同步返回、异常、超时后 map 都为空。
- 新增 Node 自动化测试覆盖 TTL、版本变化、并发去重、local-sample、stale、缓存命中元数据一致性。

### P0-4：前端报告与实际实现不一致

1. 两种图表仍各自维护 `data/role/skill/loading/error` 并分别请求接口，没有实现报告所称的共享状态源。
2. `YearComparisonPage.valuesFor()` 对缺失月份仍返回 0；所谓“缺失月份使用 null”只修了时间变化图，年度对比依旧把 missing 当真实 0。
3. 页头四张摘要卡仍固定显示“当前需求、历史峰值、近期变化、数据覆盖”。年份对比模式虽然把 `currentDemand` 填成年 B 全年合计，但文案仍写“最新月度需求量”，报告所称“年度口径文案已改”不成立。
4. 年份对比模式点击“获取最新趋势”仍调用 `refresh=0`，没有强制刷新。
5. 前端只有 AbortController，没有 8—10 秒客户端超时；后端或网络挂起时仍可能无限 loading。
6. 岗位切换时没有清空旧 `data` 或增加明确的 switching 状态；新岗位 select 与旧岗位图表会短暂混显。
7. `buildPolyline()` 只是跳过 null 点后把剩余坐标拼成一条 polyline，它会跨越缺失月份直接连线，不是报告所称“图表断线”。
8. 预测门槛使用 `validValues.length >= 3`，只是三个任意有效点，不是“三个连续真实月”。
9. 预测折线 `buildPolyline([last, ...forecast])` 从 `safeX(0)` 开始，没有加 `rows.length - 1` 的横坐标偏移，会把未来估算线画到图表左侧。
10. 单点绘制使用 `safeX(0)`，若真实点前面有缺失月，圆点位置也会错误。

修复要求：

- 把请求与筛选状态提升到 `TrendInsightsPage` 或独立 `useTrendInsights`，两种视图只做纯展示；切换视图不得重置岗位/技能或重复请求。
- 数据模型明确区分 `missing(null)` 与真实 `0`，时间变化和年度对比统一处理。
- 根据 mode 切换摘要字段和文案：月度模式显示最新月/峰值/连续月变化/真实覆盖；年度模式显示年 A 合计/年 B 合计/有符号同比/双方真实月份覆盖。
- 刷新按钮在任何 mode 下都必须发送 `refresh=1`。
- 客户端增加显式超时，并保证 finally 结束 loading。
- 岗位切换必须进入 switching 状态，旧图表不得冒充新岗位。
- 缺口必须拆成多个 SVG segment，不能跨 null 连线；面积图在有缺口时也不能错误闭合。
- 预测只允许从最后三个或更多连续真实月计算；所有横坐标使用原始月份索引，预测从最后真实点继续。
- 抽出纯函数并增加前端单元测试，至少覆盖 missing、真实 0、单点、缺口、连续点、非连续点、负值/NaN、预测坐标和年度口径。

### P1-1：Java 回退与时间元数据仍不严谨

1. 当 `skillTrends` 为空时，legacy 分支仍执行 `return evolution(jobRows.get(0).get("id"))`，非法/无数据岗位依旧可能回退到第一个岗位。
2. `generatedAt` 使用每次请求的当前时间，不是数据集生成时间；页面会把旧数据误显示为刚生成。
3. Java 可由 `javac -encoding UTF-8` 直接编译，报告中的“缺少 Gradle/Maven 所以无法编译”不成立。

修复要求：

- 所有分支禁止静默换岗位。
- 从 `kg_manifest.json.generated_at` 读取真实数据生成时间，另设 `servedAt` 表示响应时间。
- 提供 Java 编译命令并实际运行；增加最小 Java 测试或独立运行时验收脚本。

### P1-2：趋势技能仍缺少证据门槛

`KnowledgeService` 当前只是按总 demand 取 Top 20，没有最低 evidence、覆盖月份或岗位内支持率门槛。临时 546 条重建结果中：

- 仅 3 个后端岗位仍展示 10 个技能，Top 项是 `Design`，其次有 `Product`；
- AI 岗位仍出现 `Marketing、Unity、iOS` 等低证据技能；
- 小样本岗位会把几乎所有出现一次的技能都塞入下拉框。

修复要求：

- 定义可解释的入选规则，例如岗位内独立 JD evidence、月份覆盖、支持率与核心技能例外；规则必须写入 manifest/API。
- 不能用固定 Top 20 代替相关性判断。
- 前端技能选项显示证据数或提供证据摘要，便于核验。
- 对 Java、后端、AI、产品、运营至少输出一张“岗位数—入选技能—证据数—月份覆盖”验收表。

## 测试与交付门槛

完成前必须全部满足：

1. `python scripts/job_taxonomy.py --test` 通过。
2. pytest 不仅测纯 taxonomy，还要新增：历史污染 `normalized_category`、KG 重建审计、Java invalid/empty/refresh、Node cache/version/local-sample、前端趋势纯函数。
3. `npm.cmd run lint`、`npm.cmd run build` 通过。
4. 使用 JDK 21 编译全部 `backend/src/com/xh202621/*.java`，并实际启动验证 `/api/health`、`/api/refresh`、合法岗位、非法岗位、空岗位和版本变化。
5. 启动 FastAPI、Java、Node 完整链路，以真实登录 token 验证首次请求、缓存命中、refresh、Java 断开后的 stale、无缓存时 local-sample、Java 恢复后的自动切回。
6. 浏览器验证时间变化/年份对比、岗位切换、技能切换、刷新、缺失月、下降、单点、移动端；控制台不得有新增错误。
7. 发布后的真实 `data/kg` 必须通过审计。只在临时目录构建但不发布，不算完成。
8. 完整测试套件当前并非全绿，存在大量鉴权测试 401 和 offline guard 的 pycache 失败。若与本任务无关，可单独列为基线问题，但不得只报 7 个定向测试后写“全部通过”。

## 第二轮最终报告要求

1. 结论只能基于已执行证据：通过 / 不通过。不得把“预期”“建议手动执行”“尚未验证”写在通过报告里。
2. 列出每个上述阻断项的修复位置和对应测试。
3. 提供数据发布前后真实统计，不接受“修复后预期”。
4. 提供 Java `/api/refresh` 的真实响应样例。
5. 提供首次响应与缓存命中响应字段对比，所有元数据必须一致。
6. 提供浏览器或自动化 E2E 结果，不能再以 lint/build 代替页面验收。
7. 保留并说明完整工作树中的用户改动，最终给出相关文件 `git diff --stat`。

