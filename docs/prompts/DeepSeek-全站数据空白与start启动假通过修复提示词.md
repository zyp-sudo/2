# DeepSeek P0 任务：修复全站数据空白与 `start.ps1` 假通过

你现在接手的是一次 **P0 级端到端可用性故障**。当前现象不是“数据库里没有数据”，而是“数据库已连接且有数据，但登录后的前端请求没有携带 JWT，被网关和 FastAPI 返回 401；页面又把失败吞成空数组”。同时，`start.ps1` 会复用旧进程，只验证端口或宽松健康接口，因此旧代码仍在服务时也会宣布启动成功。

不得通过关闭鉴权、把受保护接口加入公共白名单、硬编码假数据、保留旧总数、伪造健康状态或只展示 fallback 数据来掩盖问题。必须修复真实的认证请求链路、进程生命周期和启动验收。

## 一、已核实事实基线

以下事实已于 2026-07-23 在项目根目录 `F:\20260706\talentmatch-two` 直接执行验证。先复核，不得无证据推翻：

### 1. 存储实际已连接且非空

- `GET http://127.0.0.1:8080/api/health` 返回：

  ```json
  {
    "status": "ok",
    "storage": {
      "mysql": "connected",
      "neo4j": "connected",
      "elasticsearch": "connected",
      "milvus": "connected"
    }
  }
  ```

- MySQL `job_kg` 当前计数：

  | 表 | 行数 |
  |---|---:|
  | `job_postings` | 546 |
  | `job_skill_evidence` | 1878 |
  | `kg_nodes` | 334 |
  | `kg_edges` | 1130 |
  | `skill_trends` | 1172 |
  | `users` | 5 |
  | `demo_homepage_jobs` | 10 |

- Elasticsearch 索引是 `job_index`，`docs.count = 546`，不是 `jobs`。
- Neo4j 当前有 `2010` 个节点、`1130` 条关系。
- `GET /api/home/demo-jobs` 返回 200 且有 10 条数据。

结论：不得再把“页面空白”直接描述成“数据库没接通”。当前首要故障在认证请求链路和启动器复用旧进程。

### 2. 真实接口故障是 401

下列请求目前均返回 `401 Unauthorized`：

```text
GET http://127.0.0.1:8080/api/search/jobs?page=1&page_size=3
GET http://127.0.0.1:8080/api/analysis/skills
GET http://127.0.0.1:8080/api/analysis/jobs/trend
GET http://127.0.0.1:3000/api/platform/storage/api/search/jobs?page=1&page_size=3
```

这是因为：

1. `app/api/routes/search.py` 的 `/api/search/jobs` 使用 `Depends(get_current_user)`；
2. `app/api/routes/analysis.py` 的技能与趋势接口也使用 `Depends(get_current_user)`；
3. `talentmatch-frontend/server.ts` 的平台代理要求非公共路径必须带 `Authorization: Bearer ...`；
4. `talentmatch-frontend/src/auth.ts` 已经提供 `authFetch()` 和 `proxyAuthFetch()`；
5. 但是 `talentmatch-frontend/src/PlatformPages.tsx` 的通用 `json()` 仍然调用原生 `fetch()`；
6. 首页、岗位管理页等通过该 `json()` 请求受保护接口，所以登录后 localStorage 虽有 token，请求头仍没有 token；
7. `Promise.allSettled()` 随后把 401 降级成空数组或 0，造成“网站所有数据都没显示”的错觉。

不得用删除 `Depends(get_current_user)` 或扩大 `PUBLIC_PROXY_PATHS` 的方式修复。

### 3. `start.ps1` 正在复用旧代码进程

当前实测：

- 3000 端口 Node 进程启动时间：`2026-07-22 18:40:26`；
- `talentmatch-frontend/server.ts` 修改时间：`2026-07-23 12:37:30`；
- 当前磁盘上的 `server.ts` 已找不到旧版 `/api/health` 实现，但 3000 端口仍返回旧版：

  ```json
  {
    "status": "ok",
    "aiConfigured": false,
    "aiProvider": "google",
    "aiModel": "gemini-2.5-flash"
  }
  ```

这证明当前页面服务是旧进程，不是当前源码。

Java 也存在同类问题：

- 当前 8081 进程命令行为 `java -cp backend/out com.xh202621.App`；
- `start.ps1` 虽然把当前 Java 源码编译到临时 `runtime-build-*`，但只要旧 8081 接口返回 200，就会复用旧 Java 进程；
- 结果是“编译新代码成功”和“实际提供服务的是新代码”没有因果关系。

### 4. `start.ps1` 为什么可以假通过

当前启动脚本的通过条件存在以下缺口：

1. `Test-LocalPort` 只证明端口有人监听；
2. Python `/api/health` 只证明四类存储可以 ping，不证明核心表/索引有业务数据；
3. 前端复用判断调用旧版 `/api/health`，只证明旧 Node 进程还活着，不证明当前源码已加载，也不证明 Python/Java 上游可用；
4. Java 复用判断只请求 `/api/real-jobs?limit=1`，不校验代码版本；
5. `XH_STARTUP_SMOKE_TEST` 默认不启用；
6. 即使手工启用，脚本请求的是受保护接口，却没有先登录并携带 JWT，会得到 401；
7. 烟测只判断 HTTP 200，没有断言 `total > 0`、`items.length > 0`、MySQL/ES 数量一致或页面真实渲染出数据；
8. 因此“容器健康、端口打开、旧服务有响应”就可能输出 `System is ready`。

## 二、修改边界

工作区已有大量未提交修改。必须先执行：

```powershell
git status --short
git diff -- start.ps1 talentmatch-frontend/server.ts talentmatch-frontend/src/PlatformPages.tsx talentmatch-frontend/src/auth.ts
```

要求：

- 不得执行 `git reset --hard`、`git checkout -- .`、`git clean -fd`；
- 不得覆盖、回退或顺手格式化无关文件；
- 只修改本任务必要文件；
- 若目标行已有并行修改，必须在其基础上最小合并；
- 不得删除现有鉴权、安全头过滤、单会话控制和公开预览接口。

## 三、P0-1：统一前端认证请求链路

建立唯一、可测试的请求入口，消除页面里的裸 `fetch()` 误用。

### 必须完成

1. 修改 `talentmatch-frontend/src/PlatformPages.tsx`：
   - 受保护的本地 Express API 使用 `authFetch()`；
   - 受保护的 FastAPI 代理请求使用能够自动注入 token 的统一封装；
   - 可以让现有 `json()` 内部改用 `authFetch()`，但必须兼容 `FormData`、GET、POST、PATCH、DELETE；
   - 不得要求每个调用点手写 Authorization；
   - 公开首页 demo 接口保持无需登录可访问。
2. 全量审计以下目录中的裸 `fetch()`：

   ```text
   talentmatch-frontend/src/PlatformPages.tsx
   talentmatch-frontend/src/components/
   talentmatch-frontend/src/pages/
   talentmatch-frontend/src/utils/
   ```

   对每个请求明确标记为：
   - public；
   - authenticated local API；
   - authenticated storage proxy；
   - authenticated Java proxy。
3. 所有受保护请求必须从 `auth.ts` 的统一实现获取 token。
4. 401 时：
   - 清除失效 token；
   - 更新 React 登录状态；
   - 弹出登录窗口或明确显示“登录已过期”；
   - 不得显示“0 个岗位”“0 个候选人”冒充真实数据。
5. 403、500、网络不可达必须分别显示准确错误状态。
6. `Promise.allSettled()` 可以保留局部容错，但每个 rejected 分支必须被显式处理，不能静默转换成空数据。
7. 首页已登录状态必须使用真实接口；未登录状态可以使用 `/api/home/demo-jobs` 或严格受限的 preview 接口，并明确标注“示例/预览数据”。

### 网关防御性修复

检查 `talentmatch-frontend/server.ts` 的 `proxyPlatform()`：

- 当前 `requireAuth()` 使用 `_extractToken()`，支持 Authorization 或 Cookie；
- 但 `proxyPlatform()` 自己只读取 Authorization header，逻辑不一致；
- 应统一使用 `_extractToken()`；
- 若 token 来源于 Cookie，转发给 FastAPI 时要重建 `Authorization: Bearer <token>`；
- 不得信任客户端自传的 `X-User-*` 或 `X-Authenticated-*`；
- 继续由服务端验证 token 后再注入可信身份头。

Cookie 支持只能作为防御性补充，不能代替修复前端 `authFetch()`，因为当前登录主链路把 token 保存在 localStorage。

## 四、P0-2：修复 `start.ps1` 的旧进程复用

### 默认行为

`start.ps1` 默认必须启动当前工作区代码，不能因为旧服务返回 200 就静默复用。

推荐实现：

1. 默认停止并重启 3000、8080、8081 三个应用进程；
2. 数据库容器可继续复用，只要容器健康且连接配置一致；
3. 只有显式设置例如 `REUSE_RUNNING_APP_SERVICES=true` 时才允许复用应用服务；
4. 复用前必须验证：
   - 进程命令行和工作目录属于当前项目；
   - 服务返回当前代码版本/构建指纹；
   - 前端、Python、Java 的版本指纹与本次源码或构建产物一致；
   - 上游依赖与核心业务数据 readiness 通过。

不得仅根据端口或普通 200 响应复用。

### 进程归属与安全

- 只停止明确监听 3000、8080、8081 且属于本项目的应用进程；
- 若端口被无关进程占用，必须报错并显示 PID、进程名、命令行，不能强杀无关进程；
- 不得停止 MySQL、Neo4j、Elasticsearch、Milvus 数据容器，除非用户显式要求；
- 保留 Ctrl+C 后只清理由本次脚本创建的进程/Job。

### Java 启动一致性

- 若已编译到 `runtime-build-*`，实际启动的 Java 进程必须使用该目录；
- 若选择复用旧 Java，必须证明旧服务的 build fingerprint 与刚编译结果一致；
- 最终报告中记录实际 Java PID 和 classpath，防止“编译新代码、服务旧代码”。

## 五、P0-3：区分 liveness、readiness 和 data readiness

不要再用一个宽松 `/api/health` 同时代表所有状态。

### 最低要求

1. liveness：
   - 只证明当前进程事件循环/HTTP 服务活着；
   - 不可用于宣告整套系统可用。
2. readiness：
   - Python 能连接 MySQL、Neo4j、Elasticsearch、Milvus；
   - Java 可访问并返回有效结构；
   - Node 能访问 Python 和 Java；
   - 返回当前服务 build/source fingerprint。
3. data readiness：
   - MySQL `job_postings > 0`；
   - Elasticsearch `job_index` 文档数 `> 0`；
   - MySQL 岗位数与 ES 文档数一致，当前基线均为 546；
   - Neo4j 节点数和关系数均 `> 0`；
   - `/api/home/demo-jobs` 返回 10 条；
   - 如某个允许为空的业务库（例如人才向量集合尚无候选人）为空，要标记为 `empty`，不能误判整个系统断开。

可以新增 `/api/ready`，也可以扩展管理端 readiness，但不要在公开接口暴露密码、token、完整连接串或敏感主机信息。

## 六、P0-4：把启动烟测改成真实端到端验收

启动完成前必须执行烟测，默认启用；如需跳过，必须使用显式的危险开关并打印醒目警告。

### 启动烟测至少验证

1. 当前源码对应的 Node、Python、Java 进程已启动；
2. Python readiness 为 ready；
3. MySQL、ES、Neo4j 数据非空且关键数量对账；
4. 前端公开首页返回 200；
5. 未登录 demo/preview 接口返回非空数据；
6. 未登录访问受保护接口返回 401，这是安全预期；
7. 使用开发测试账号登录后，从返回值读取 token；
8. 携带 Bearer Token 经 **3000 端口平台代理** 请求：

   ```text
   /api/platform/storage/api/search/jobs?page=1&page_size=3
   /api/platform/storage/api/analysis/skills
   /api/platform/storage/api/analysis/jobs/trend
   ```

9. 断言：
   - HTTP 200；
   - 岗位 `total = 546`（若本轮数据发生合法变化，则等于实时 MySQL/ES 计数）；
   - `items.length > 0`；
   - 技能数组非空；
   - 趋势返回结构有效且不是跨岗位污染；
10. 浏览器端登录后，首页和岗位管理页真实渲染岗位卡片及总数。

开发账号只允许在 `APP_ENV=development|test` 且 `ENABLE_DEV_SEED=1` 时用于烟测。生产环境不得硬编码开发密码；生产烟测应使用专用凭据、内部探针或受控配置。

## 七、P0-5：补齐自动化回归测试

至少新增或更新以下测试：

1. 前端请求封装测试：
   - 有 token 时自动添加 Authorization；
   - 无 token 时不伪造；
   - 401 清 token 并触发 session-expired；
   - JSON、FormData、GET、POST、PATCH、DELETE 正常。
2. 平台代理测试：
   - header token 可用；
   - cookie token 可用并被转成上游 Authorization；
   - 无 token 的受保护路径为 401；
   - public whitelist 仍可访问；
   - 客户端伪造身份头不会被转发。
3. 页面状态测试：
   - 登录成功后首页与岗位页发出的请求带 token；
   - 401 不显示伪造的 0；
   - 403、500、网络断开、恢复连接均有正确状态；
   - demo 与真实数据有明确区分。
4. 启动脚本测试：
   - 旧 Node/Java/Python 进程存在时，默认启动会加载当前代码；
   - 显式复用时版本不一致必须拒绝；
   - 端口被无关进程占用时不得误杀；
   - readiness 数据为空时不得打印 `System is ready`；
   - 认证后端到端烟测失败时脚本退出码非 0。

## 八、必须执行的验收命令

根据实际实现补全命令，但至少执行：

```powershell
git diff --check
python -m pytest
Set-Location talentmatch-frontend
npm run lint
npm run build
Set-Location ..
```

然后在停止旧的 3000/8080/8081 项目进程后，从干净应用进程状态执行：

```powershell
.\start.ps1
```

另开终端记录：

```powershell
docker compose ps
docker ps
Get-NetTCPConnection -State Listen -LocalPort 3000,8080,8081
```

直接执行并保存：

```powershell
docker exec xh-job-mysql mysql -uroot -ppassword -D job_kg -e "SELECT COUNT(*) FROM job_postings;"
Invoke-RestMethod "http://127.0.0.1:9200/job_index/_count"
docker exec xh-job-neo4j cypher-shell -u neo4j -p password123 "MATCH (n) RETURN count(n); MATCH ()-[r]->() RETURN count(r);"
```

必须通过浏览器完成一次真实登录，并提供：

- 登录前 demo 首页截图；
- 登录后真实首页截图；
- 岗位管理页截图；
- Network 面板中岗位请求的 URL、状态码和 Authorization 已存在的证据；
- 页面显示总数与实时 MySQL/ES 计数一致的证据。

截图不得包含完整 JWT、密码或其他密钥；Authorization 值必须打码。

## 九、硬性验收门槛

只有全部满足才允许结论写“通过”：

1. 当前应用进程确实来自当前工作区代码；
2. 不再默认复用旧 Node/Python/Java 应用进程；
3. MySQL、ES、Neo4j 真实连接且非空；
4. 当前 MySQL `job_postings` 与 ES `job_index` 数量一致；
5. 登录后的前端受保护请求全部携带有效 JWT；
6. 通过 3000 网关访问岗位、技能、趋势接口均返回 200 和非空业务数据；
7. 未登录请求仍正确受限，鉴权没有被削弱；
8. 401/403/500 不再被页面伪装成 0 或空数据；
9. 首页、岗位页、趋势页完成浏览器端真实回归；
10. `start.ps1` 只有在 readiness、data readiness 和端到端烟测全部通过后才打印 `System is ready`；
11. 相关 pytest、前端 lint/build、Java 编译、`git diff --check` 全部通过；
12. 未破坏工作区原有未提交修改。

任何一项未满足，最终结论必须写“部分通过”或“未通过”。

## 十、最终报告格式

最终只提交一份事实型报告，结构必须是：

1. 最终结论：通过 / 部分通过 / 未通过；
2. 修改前事实基线；
3. 页面空白根因；
4. `start.ps1` 假通过根因；
5. 修改文件清单及每个文件的作用；
6. 认证请求链路修复说明；
7. 进程生命周期与版本指纹修复说明；
8. liveness/readiness/data readiness 设计；
9. MySQL/ES/Neo4j 实际计数对账；
10. 未登录、有效登录、过期登录、403、500 的页面回归；
11. 启动器冷启动与旧进程场景回归；
12. 完整测试命令、退出码和关键输出；
13. 截图与 Network 证据；
14. 尚未解决的问题和风险。

禁止只提交“接口 200”“端口已监听”“健康检查为 ok”“编译通过”作为完成证据。
