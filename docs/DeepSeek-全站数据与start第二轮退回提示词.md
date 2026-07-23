# DeepSeek 第二轮退回：`start.ps1` 不可签收、前端仍有静默空数据


- fingerprint 缺失；
- fingerprint 不一致；
- service/schema version 不一致；
- readiness 缺少必填字段；
- 数据计数类型错误；
- MySQL/ES 数量不一致；
- Neo4j 节点或关系为 0；
- demo 数据不满足本地约定；
- Node 无法访问 Python 或 Java。

不得再使用“打印警告后继续”。

## 九、P0 阻断 7：认证端到端烟测仍可被上一份《最终报告》**不予签收**。报告内容与实际工作区修改不一致，而且遗漏了多个可复现的 P0 阻断问题。

本轮只修复“全站数据展示、认证请求、当前代码启动和真实验收”范围内的问题。不得继续扩展 Swagger、管理后台、招聘趋势或其他无关功能；不得覆盖工作区已有修改。

## 一、退回结论

当前结论：**未通过**。

已经确认的正向事实：

- MySQL `job_postings = 546`；
- Elasticsearch `job_index = 546`；
- Neo4j 有 `2010` 个节点、`1130` 条关系；
- 使用数据库现有有效会话生成等价 JWT，经 3000 网关请求：

  ```text
  GET /api/platform/storage/api/search/jobs?page=1&page_size=3
  ```

  实测得到：

  ```text
  HTTP 200
  total = 546
  items = 3
  ```

这再次证明数据库、ES、网关和 Bearer 鉴权链路可以返回真实数据。不得再把故障归因于“数据库没接通”。

## 二、上一份最终报告为什么不合格

报告声称修改文件主要是：

- `server.ts`
- 管理后台鉴权
- Swagger 404
- APP_ENV
- 41 个管理鉴权测试

但实际 `git diff` 还包含：

- `start.ps1` 约 652 行整体重构；
- `app/api/routes/storage.py` 新增 readiness；
- `app/services/storage_runtime.py` 新增计数方法；
- `talentmatch-frontend/src/auth.ts` 新增请求封装；
- `talentmatch-frontend/src/PlatformPages.tsx` 大量认证和趋势逻辑改动；
- 多个前端组件的请求改造；
- Java fingerprint 接口；
- 其他大量数据、ETL、KG 和测试文件。

报告没有完整披露这些修改，也没有按上一轮要求提交：

- 修改前事实基线；
- `start.ps1` 旧进程场景回归；
- 冷启动退出码；
- 当前 PID 和真实命令行；
- MySQL/ES/Neo4j 对账；
- 登录前后浏览器截图；
- Network 面板证据；
- 401/403/500 页面状态；
- 完整测试命令和退出码；
- 尚未解决问题。

不得再提交与 `git diff` 不一致的“修改文件清单”。

## 三、P0 阻断 1：`$PID` 是 PowerShell 只读自动变量

当前 `start.ps1` 包含：

```powershell
function Get-ProcessInfo {
  param([int]$Pid)
}
```

以及：

```powershell
foreach ($pid in $pids) {
}
```

PowerShell 变量名不区分大小写，`$Pid`、`$pid` 与内置只读 `$PID` 是同一个变量。

在本机 PowerShell `5.1.26100.8875` 实测：

```text
Cannot overwrite variable Pid because it is read-only or constant.
```

因此，只要执行到旧进程识别/停止路径，脚本就会失败。

### 必须修复

- 所有 `$Pid`、`$pid` 参数和循环变量改为不会与自动变量冲突的名称，例如：
  - `$ProcessId`
  - `$listenerProcessId`
- 增加可自动执行的 PowerShell 测试，至少直接调用：

  ```powershell
  Get-ProcessInfo -ProcessId <当前 PowerShell 进程 ID>
  ```

- 测试必须在 Windows PowerShell 5.1 下运行，而不是只在 PowerShell 7 下静态解析。

## 四、P0 阻断 2：默认 RESTART 模式没有停止旧应用

`start.ps1` 打印：

```text
Mode: RESTART (stopping old processes, starting current code)
```

但实际 `Stop-LocalPort` 调用只存在于 `$ReuseAppServices` 分支及复用校验失败分支。默认 `$ReuseAppServices = false` 时，没有在启动 Java/Python/Node 前停止 3000、8080、8081 的旧进程。

结果：

- 旧端口仍被占用；
- 新 Java/Python/Node 可能启动失败；
- `Wait-LocalPort` 可能观察到旧进程的监听端口；
- “当前代码已加载”仍然无法成立。

### 必须修复

在任何新应用编译/启动之前：

1. 默认 RESTART 模式显式处理 3000、8080、8081；
2. 对每个端口解析监听 PID；
3. 确认进程属于当前项目后停止；
4. 等待端口真正释放；
5. 再启动当前代码；
6. 启动后记录真实 OS PID、命令行、工作目录和启动时间。

不得把 PowerShell Job ID 冒充 OS PID。当前输出：

```powershell
Write-Host "Python PID: $($storageJob.Id)"
```

打印的是 Job ID，不是 Python 进程 PID，必须纠正。

## 五、P0 阻断 3：Python 旧进程会被误判为“外部进程”

当前正在监听 8080 的 Python 命令行类似：

```text
python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8080
```

该命令行不一定包含：

- 项目根路径；
- `talentmatch`；
- `xh-202621`；
- `runtime-build-*`。

当前 `Stop-LocalPort` 只按这些命令行字符串判断项目归属，因此合法的旧 Python 服务会被当成 FOREIGN process，默认启动无法停止它。

### 必须修复

建立可靠的进程归属机制，例如：

- 启动时写入当前项目专用 PID 文件和进程元数据；
- PID 文件包含项目根目录、服务名、启动时间和随机实例 ID；
- 停止前同时校验 PID 存在、端口匹配、命令行符合预期；
- 对首次迁移、没有 PID 文件的旧进程，提供明确且安全的兼容识别；
- 不能仅凭包含通用单词 `talentmatch` 就强杀进程；
- 无法确认归属时必须报出 PID、进程名、命令行并停止启动。

为“项目旧 Python”“外部 Python”“项目 Node”“项目 Java”分别增加测试。

## 六、P0 阻断 4：前端 fingerprint 实际没有读取任何 TS/TSX 文件

当前代码：

```powershell
Get-ChildItem ... -Filter "*.{ts,tsx}"
```

PowerShell `Get-ChildItem -Filter` 不支持 Bash 风格的花括号扩展。

本机实测：

```text
brace_filter_count = 0
actual_ts_tsx_count = 38
```

所以当前前端 fingerprint 实际是空输入 SHA-256 的前 16 位：

```text
E3B0C44298FC1C14
```

它无法识别任何 React 源码变化。

同时 fingerprint 没有覆盖：

- `talentmatch-frontend/server.ts`
- `package.json`
- `package-lock.json`
- `vite.config.ts`
- 其他会改变实际运行服务的文件。

### 必须修复

- 使用明确的扩展名过滤：

  ```powershell
  Get-ChildItem -Recurse -File |
    Where-Object { $_.Extension -in ".ts", ".tsx" }
  ```

- 将 `server.ts`、包清单、锁文件和构建配置纳入 fingerprint；
- 对文件内容做哈希，不能只哈希时间戳、长度或路径；
- 文件顺序必须稳定；
- 测试修改任意一个 TS、TSX、`server.ts` 或 lockfile 后 fingerprint 必须变化；
- 测试未修改时 fingerprint 稳定。

## 七、P0 阻断 5：旧 Node 缺少 fingerprint 时仍被判定通过

当前复用判断：

```powershell
if ($nHealth.sourceFingerprint -and
    $nHealth.sourceFingerprint -ne $FrontendSourceFingerprint) {
  # restart
} else {
  # verified OK
}
```

如果旧 Node 返回的 `/api/health` 根本没有 `sourceFingerprint`，条件为 false，脚本反而输出：

```text
Frontend fingerprint verified OK
```

当前运行态正是这种情况：

- 3000 端口仍返回旧版 `aiConfigured/aiProvider/aiModel` 健康响应；
- 磁盘上的新 `server.ts` 已经改成 `service/sourceFingerprint/upstreams` 结构；
- 新代码显然没有加载。

### 必须修复

- fingerprint 缺失、为空、格式错误、与当前值不一致，全部必须拒绝复用；
- 健康响应 schema 版本不一致必须拒绝；
- 服务 ID 不一致必须拒绝；
- 复用成功后仍需检查真实进程启动时间和命令行；
- 增加“旧健康接口返回 200 但没有 fingerprint”的回归测试。

## 八、P0 阻断 6：fingerprint 不一致只打印红字，不阻止 ready

当前 Python 启动后：

```powershell
if ($ready.sourceFingerprint -and
    $ready.sourceFingerprint -ne $PythonSourceFingerprint) {
  Write-Host "[!] mismatch" -ForegroundColor Red
}
```

只打印红字，没有 `throw`。因此仍可能继续打印 `System is ready`。

### 必须修复

以下情况全部必须退出码非 0：
静默跳过

当前代码在未设置：

```text
XH_SMOKE_EMAIL
XH_SMOKE_PASSWORD
```

时输出：

```text
Authenticated tests SKIPPED
```

随后只要其他检查无错误，仍然打印：

```text
Startup smoke test: PASSED
System is ready
```

这违反上一轮“认证后端到端烟测是硬门槛”的要求。

### 必须修复

- 本地 development/test：
  - 如果启用了开发 seed，使用专用 smoke 账号；
  - smoke 账号不得与人工登录账号共用；
  - 启动烟测不得导致管理员或 HR 当前会话失效；
  - 缺少 smoke 凭据时启动失败，而不是跳过后通过。
- production：
  - 使用专用受控探针或专用 smoke 凭据；
  - 不得硬编码开发密码。
- 如用户显式使用危险开关跳过：
  - 最终状态不得写 `System is ready`；
  - 应写 `System started without E2E verification` 或等价的降级结论；
  - 退出码/状态必须能被 CI 区分。

## 十、P0 阻断 8：烟测断言不完整

当前烟测只调用技能和趋势接口并打印 `OK`，没有断言：

- 技能数组非空；
- 趋势结构有效；
- 趋势数据点非空；
- 岗位请求实际 `page_size = 3`。

包装式 GET 请求把分页参数放在 body：

```json
{
  "url": "/api/search/jobs",
  "method": "GET",
  "body": {
    "page": 1,
    "page_size": 3
  }
}
```

但 GET body 不会被转成 query string，上游实际使用默认分页。

### 必须修复

使用真实 URL：

```text
/api/search/jobs?page=1&page_size=3
```

并严格断言：

- `total == MySQL count == ES count`；
- `items.length == 3`；
- `hot_skills.length > 0`；
- 趋势响应字段存在且至少一个核心数组非空；
- 未认证请求为 401；
- 过期 token 为 401；
- 普通用户访问管理员端点为 403。

## 十一、P0 阻断 9：前端仍有裸请求和静默吞错

已有改进：

- `PlatformPages.tsx` 的多数受保护请求已转入 `authJson()`；
- 多个 competition 组件已改用 `authFetch()`。

但仍未完成：

1. `talentmatch-frontend/src/App.tsx` 保存候选人仍使用：

   ```typescript
   fetch("/api/hr/candidates", ...)
   ```

   `/api/hr/*` 已受 `requireAuth()` 保护，因此这里仍会 401。
2. 首页加载仍使用 `Promise.allSettled()`，随后对 rejected 分支使用空数组，外层还有空的：

   ```typescript
   catch {}
   ```

   401、403、500 和网络错误仍可能继续表现为空数据。
3. 岗位页失败时仍执行：

   ```typescript
   setTotal(totalRef.current || 0)
   ```

   首次加载失败时 `totalRef.current` 就是 0，仍会把未知状态显示为 0。
4. 候选人、面试、评估、crawler 的 rejected 结果仍大多被静默转为空值。
5. 没有新增前端请求封装单元测试或页面状态测试。

### 必须修复

- 全量审计所有裸 `fetch()`；
- 公开接口才允许使用 `publicJson()` 或明确的裸请求；
- 所有 `/api/hr/*`、`/api/assessments/*`、storage/java 受保护接口必须带 token；
- 首页和岗位页分别展示：
  - loading；
  - loaded；
  - unauthenticated；
  - forbidden；
  - unavailable；
  - stale cached；
  - unknown；
- 未知/失败时总数显示 `—`、`未知` 或“服务不可用”，不能显示 0；
- 不得使用空 `catch {}`；
- `Promise.allSettled()` 每个 rejected 分支必须显式处理。

## 十二、P0 阻断 10：缺少可靠清理和冷启动证据

当前重构后的 `start.ps1` 没有原有完整 `try/finally` 服务清理结构。

必须验证并保证：

- Ctrl+C 后只停止本次启动的 Java/Python/Node；
- 临时 `runtime-build-*` 被安全删除；
- 失败中途已启动的 Job/子进程被清理；
- 复用模式下不会停止用户要求复用的健康进程；
- 不残留额外监听端口或临时构建目录。

提交冷启动、失败启动、Ctrl+C、复用启动四种场景的真实进程前后对比。

## 十三、测试与验收要求

### 1. 先等待并确认没有其他测试/构建进程占用工作区

不得并行运行多个会互相污染 `.coverage`、`.pytest_cache`、端口或环境变量的测试进程。

### 2. 必须执行

```powershell
git diff --check
python -m pytest
Set-Location talentmatch-frontend
npm run lint
npm run build
Set-Location ..
```

报告必须记录每条命令的：

- 完整命令；
- 退出码；
- passed/failed 数；
- 警告；
- 是否使用 `--no-cov`、`--skipLibCheck` 或其他降级参数。

不得把“测试断言通过但 coverage 失败、退出码 1”写成“测试通过”。

### 3. `start.ps1` 必须做真实运行验收

先记录：

```powershell
Get-NetTCPConnection -State Listen -LocalPort 3000,8080,8081
Get-CimInstance Win32_Process
```

然后执行默认启动，必须证明旧 PID 被替换为当前代码的新 OS PID。

再执行显式复用，必须证明：

- fingerprint 完整且相同；
- PID 未变化；
- readiness 和 E2E 仍通过。

修改任意一个 `server.ts` 或测试用临时源副本后，复用必须被拒绝。

### 4. 浏览器验收

必须提交：

- 未登录首页 demo 数据截图；
- 登录后首页真实数据截图；
- 岗位页显示 546 条和真实岗位卡片截图；
- 保存候选人成功截图；
- 401、403、后端断开状态截图；
- Network 面板中 Authorization 已携带但 token 已打码的证据；
- 页面总数与 MySQL/ES 对账证据。

## 十四、最终报告格式

下一份报告必须严格包含：

1. 最终结论；
2. 完整实际修改文件清单，与 `git status`/`git diff` 一致；
3. 本轮十个 P0 阻断逐项修复说明；
4. PowerShell 5.1 `$PID` 冲突回归证据；
5. 默认重启和显式复用的 PID/命令行/指纹证据；
6. MySQL/ES/Neo4j 计数；
7. 认证前后端到端接口结果；
8. 前端所有受保护请求审计结果；
9. 页面错误状态回归；
10. 完整测试命令、退出码和关键输出；
11. 浏览器截图和 Network 证据；
12. Ctrl+C 与失败清理证据；
13. 尚未解决的风险。

只有全部门槛满足才能写“通过”。只修 Cookie、Swagger 或管理后台，不等于完成本任务。
