# TalentMatch 登录、注册、邮箱找回与邮件后台——DeepSeek 总控提示词

## 你的身份与工作方式

你是 TalentMatch 项目的认证系统负责人、高级全栈工程师和安全审查人。请直接在项目中调查、修改、测试和交付完整功能，不要只回复建议、伪代码、SQL 草稿或零散代码片段。

唯一工作目录：

```text
F:\20260706\talentmatch-two
```

本次目标是把现有“仅支持邮箱密码登录”的半成品，完善为可实际使用的认证闭环：

1. 登录；
2. 邮箱验证码注册；
3. 忘记密码与邮箱验证码重置密码；
4. SMTP 发件配置、邮箱授权码安全保存、连接测试；
5. 规范的 HTML + 纯文本邮件格式；
6. 管理员后台查询验证码发送记录，并可在受控条件下查看当前有效验证码；
7. 限流、防爆破、防枚举、会话失效、审计与自动化测试。

你必须实际阅读并沿用项目现有架构，不能另起一套孤立的认证服务。

---

## 一、项目现状（已经确认，不要当作猜测）

### 1. 技术栈与调用链

- 正式前端：`talentmatch-frontend/`，React 19 + TypeScript + Vite。
- Web 网关：`talentmatch-frontend/server.ts`，Express，端口 `3000`。
- 认证与数据 API：`app/`，FastAPI + SQLAlchemy + MySQL，端口 `8080`。
- 正式浏览器调用链为：

```text
React
  -> POST /api/platform/storage
  -> Express proxyPlatform()
  -> FastAPI /api/auth/*
  -> MySQL
```

- React 不是直接请求 `http://localhost:8080`；必须继续通过同源 Express 网关。
- FastAPI 管理后台是 Jinja2 页面，入口为 `/admin/*`。

### 2. 当前认证实现

- `app/api/routes/auth.py` 只有：
  - `POST /api/auth/login`
  - `GET /api/auth/me`
  - `POST /api/auth/logout`
- `app/core/security.py` 使用 bcrypt、JWT 和 `session_id`。
- 登录会生成新的 `session_id`，同一账号再次登录会使旧 JWT 失效；这个“单账号互斥登录”语义必须保留。
- 登录成功同时：
  - 在 JSON 中返回 JWT；
  - 设置 `talentmatch_token` HttpOnly Cookie，供 FastAPI 管理后台页面使用。
- `talentmatch-frontend/src/auth.ts` 把 JWT 保存到 `localStorage`，并为业务请求注入 Bearer Token。
- `talentmatch-frontend/src/components/LoginModal.tsx` 目前只有邮箱、密码和开发测试账号。
- `talentmatch-frontend/server.ts` 的 `PUBLIC_PROXY_PATHS` 目前仅把 `/api/auth/login` 作为公开认证接口。新增注册和找回密码接口如果不加入白名单，会在到达 FastAPI 前被 Express 错误拦成 401。

### 3. 当前数据库与迁移

- 用户表由 `app/db/migrations.py::ensure_auth_schema()` 在 FastAPI 启动时幂等创建/补列。
- `users.email` 有唯一约束。
- `users` 已包含 `password_hash`、`is_active`、`role`、`session_id`。
- `app/models/user.py` 是 ORM 映射，但现有认证路由主要使用 SQLAlchemy `text()`。
- 不得引入一个与当前启动迁移无关、部署时不会执行的孤立 SQL 文件。

### 4. 当前管理后台

- `app/api/routes/admin.py`：
  - `/api/admin/*` 统一依赖 `get_current_admin`；
  - `/admin/*` 页面统一依赖 `get_current_admin_cookie`。
- 模板位于 `app/templates/admin/`。
- 静态资源位于 `app/static/admin/`。
- 当前已有“系统设置”页，但没有邮件设置和验证码管理。
- 现有 `app/services/ai_hub.py` 已有 Fernet 加密思路，可以复用加密设计，但不要让邮件模块依赖 AI 业务语义或把 SMTP 授权码存进 AI 表。

### 5. 当前工作树不是干净的

执行前必须先运行：

```powershell
git status --short
```

当前已有用户改动，至少可能涉及：

- `talentmatch-frontend/server.ts`
- `talentmatch-frontend/src/PlatformPages.tsx`
- 后端 Java、ETL、taxonomy 和样式文件

禁止执行：

```text
git reset --hard
git checkout -- <file>
git restore <file>
git clean
```

不得覆盖、回退或格式化无关用户改动。尤其修改 `server.ts` 时，只做认证公开路径和本任务必需的局部修改，并先看现有 diff。

---

## 二、最终产品行为

### 1. 登录

保留当前邮箱 + 密码登录、JWT、HttpOnly Cookie 和单账号互斥会话。

同时修正以下问题：

- 邮箱统一 `strip + lowercase` 后使用；
- 错误密码与不存在邮箱继续返回同一文案，不能枚举账户；
- 新注册用户可以正常登录；
- 密码重置成功后清空该用户 `session_id`，所有旧 JWT 立即失效；
- Cookie 的 `secure` 不能永远硬编码为 `False`：
  - 生产 HTTPS 时为 `True`；
  - 本地 HTTP 开发时允许 `False`；
  - `httponly=True`、`samesite="strict"`、`path="/"` 保留；
- 不要把 JWT、密码、授权码、邮箱验证码写入普通日志。

### 2. 注册

注册流程必须是：

```text
填写姓名、邮箱、密码、确认密码
  -> 请求注册验证码
  -> 邮箱收到 6 位数字验证码
  -> 提交姓名、邮箱、密码、验证码
  -> 后端原子校验并消费验证码
  -> 创建 role=user 的账号
  -> 前端切回登录并预填邮箱
```

要求：

- 角色只能由后端固定为 `user`，忽略并拒绝客户端传入的 `role`、`is_active`、`session_id`。
- 姓名去首尾空格，长度 2—120。
- 邮箱做标准格式和长度校验，最大 254 字符。
- 密码规则由一个后端共享校验函数统一执行，注册和重置密码复用：
  - 至少 8 个字符；
  - 至少包含字母、数字、符号中的两类；
  - 同时校验 UTF-8 字节长度不超过 bcrypt 可安全处理的 72 bytes；
  - 不允许全空白；
  - 前端提示只是体验，后端必须重新验证。
- `confirmPassword` 只在前端使用；后端不信任前端校验。
- 注册验证码校验成功和 `INSERT users` 必须位于同一数据库事务中。
- 并发注册同一邮箱时，数据库唯一约束是最终裁决；冲突转换为清晰的 409，不返回 SQL 异常。
- 新用户写入 `email_verified_at`。
- 现有 seed 用户的 `email_verified_at` 可以为空，不得因此破坏现有测试账号登录。
- 注册成功不直接授予管理员权限。建议不自动登录，返回成功后切回登录页。

### 3. 忘记密码

流程必须是：

```text
输入邮箱
  -> 请求“重置密码”验证码
  -> 无论邮箱是否存在，公开响应文案和状态保持一致
  -> 输入验证码、新密码、确认密码
  -> 后端校验并原子消费验证码
  -> 更新 bcrypt 密码哈希并清空 session_id
  -> 前端提示成功并切回登录
```

安全要求：

- “发送找回验证码”接口不能通过状态码、响应时间、文案或响应字段暴露邮箱是否已注册。
- 不存在邮箱时不实际发送邮件，但要执行足够一致的流程并返回：

```json
{
  "message": "如果该邮箱已注册，验证码邮件将很快送达"
}
```

- 重置提交失败时，统一使用“验证码无效或已过期”等安全文案，不泄露用户存在性。
- 重置成功后：
  - 更新密码哈希；
  - 清空 `session_id`；
  - 消费当前验证码；
  - 将该邮箱同用途的其他未消费验证码标为失效；
  - 上述数据库修改必须在同一事务中。

---

## 三、公开 API 契约

可以为 Pydantic schema 单独建立 `app/schemas/auth.py`。禁止继续给新增接口直接收裸 `dict` 后手工猜字段。

至少实现以下接口；路径和字段不要擅自改名，前后端、测试和文档统一使用。

### 1. 请求注册验证码

```http
POST /api/auth/register/send-code
Content-Type: application/json

{
  "email": "user@example.com"
}
```

成功：

```json
{
  "message": "验证码已发送，请检查邮箱",
  "expires_in": 600,
  "resend_after": 60
}
```

已注册邮箱返回 409：

```json
{
  "detail": "该邮箱已注册，请直接登录"
}
```

注册场景允许提示“邮箱已注册”，因为用户需要知道应转去登录；忘记密码场景则禁止枚举。

### 2. 完成注册

```http
POST /api/auth/register
Content-Type: application/json

{
  "name": "张三",
  "email": "user@example.com",
  "password": "Talent@123",
  "code": "123456"
}
```

成功使用 201：

```json
{
  "message": "注册成功，请登录",
  "user": {
    "id": 123,
    "name": "张三",
    "email": "user@example.com",
    "role": "user"
  }
}
```

### 3. 请求找回密码验证码

```http
POST /api/auth/password/forgot/send-code
Content-Type: application/json

{
  "email": "user@example.com"
}
```

公开响应始终保持通用，不返回 `exists`、`user_id`、`delivery_mode`、验证码或调试字段。

### 4. 重置密码

```http
POST /api/auth/password/reset
Content-Type: application/json

{
  "email": "user@example.com",
  "code": "123456",
  "new_password": "NewTalent@456"
}
```

成功：

```json
{
  "message": "密码已重置，请重新登录"
}
```

### 5. Express 公开路径

把以下四个路径精确加入 `talentmatch-frontend/server.ts::PUBLIC_PROXY_PATHS`：

```text
/api/auth/register/send-code
/api/auth/register
/api/auth/password/forgot/send-code
/api/auth/password/reset
```

不要把整个 `/api/auth/` 前缀设为公开，也不要因此把 `/api/auth/me`、`/api/auth/logout` 或将来的管理接口放开。

---

## 四、验证码数据设计

新增独立表，例如 `auth_email_codes`，通过 `ensure_auth_schema()` 或明确由它调用的幂等迁移创建。至少包含：

```text
id                    BIGINT PK
email                 VARCHAR(255), indexed
purpose               VARCHAR(32)  # register | password_reset
code_hash             VARCHAR(128)
code_ciphertext       TEXT
status                VARCHAR(32)  # pending | sent | consumed | expired | superseded | send_failed
attempt_count         INT
max_attempts          INT
requested_ip_hash     VARCHAR(128), indexed
expires_at            DATETIME, indexed
sent_at               DATETIME NULL
consumed_at           DATETIME NULL
last_attempt_at       DATETIME NULL
created_at            DATETIME
updated_at            DATETIME
```

### 1. 为什么同时保存摘要和密文

- 验证时使用带服务端 secret/pepper 的 HMAC 摘要和常量时间比较，不需要解密验证码。
- 为满足“管理员可在后台查询当前验证码”的明确需求，另存 Fernet 加密密文。
- 禁止把 6 位验证码以明文列保存。
- 禁止只做普通 SHA-256。6 位数字空间太小，数据库泄漏后可被离线穷举；必须使用服务端 HMAC secret/pepper。
- `code_ciphertext` 只允许认证服务解密，并只通过管理员受控接口显示。

### 2. 生命周期

- 验证码为加密安全随机生成的 6 位数字，使用 `secrets`，禁止 `random.randint()`。
- 默认有效期 10 分钟。
- 同一邮箱、同一用途 60 秒内不能重复发送。
- 新验证码发送成功后，同邮箱同用途的旧有效验证码标为 `superseded`。
- 最多允许 5 次校验失败；超过后标为失效。
- 成功后立即标为 `consumed`，不可复用。
- 过期记录在查询/校验时惰性更新为 `expired`。
- 过期或已消费记录的密文最多保留 24 小时，之后清空 `code_ciphertext`；审计元数据可保留 30 天后删除。
- 数据清理可以做成启动时和管理查询时调用的幂等清理函数，不要为本任务引入复杂外部任务队列。

### 3. 并发与事务

- 校验时使用事务和 `SELECT ... FOR UPDATE` 锁定目标记录。
- 失败尝试递增、超限失效、成功消费都要可靠提交。
- 注册或重置密码的业务修改与验证码消费在同一个事务完成。
- 不能先把验证码消费掉，再因用户写入失败导致用户既没注册又无法重试。

---

## 五、限流、防爆破与防滥用

至少实现以下服务端限制，前端倒计时不能代替服务端限流：

- 单邮箱、单用途：60 秒只能请求一次；
- 单邮箱：1 小时最多 5 次；
- 单 IP：1 小时最多 30 次；
- 单验证码：最多 5 次校验；
- 登录失败：至少实现轻量限流，防止同邮箱/IP 高频爆破；不得锁死账号造成恶意拒绝服务；
- 所有限流返回 429，并在适当场景设置 `Retry-After`。

实现要求：

- 不得完全依赖进程内 `dict`，否则服务重启或多进程部署会失效。
- 可以基于 MySQL 验证码/安全事件记录实现当前规模需要的持久限流。
- 客户端 IP 只接受可信反向代理配置下的转发头；默认使用直接连接地址。
- 数据库中保存 IP 的带密钥哈希或脱敏值，管理页面只显示掩码，不公开原始 IP。
- 公开找回密码接口在被枚举的邮箱存在/不存在两种情况下，限流行为和响应结构要尽量一致。

---

## 六、邮件服务与邮箱授权配置

新增独立服务，例如：

```text
app/services/email_service.py
```

不要把 SMTP 发送逻辑塞进路由函数。

### 1. 支持的配置

支持后台配置并支持环境变量作为首次启动/部署兜底：

```text
SMTP_ENABLED
SMTP_HOST
SMTP_PORT
SMTP_SECURITY          # ssl | starttls
SMTP_USERNAME
SMTP_AUTH_SECRET       # 邮箱授权码/应用专用密码，不是普通登录密码
SMTP_FROM_EMAIL
SMTP_FROM_NAME
SMTP_REPLY_TO
SMTP_TIMEOUT_SECONDS
EMAIL_DELIVERY_MODE    # smtp | capture，仅 development/test 允许 capture
AUTH_ENCRYPTION_KEY
EMAIL_CODE_PEPPER
EMAIL_CODE_TTL_SECONDS
EMAIL_CODE_RESEND_SECONDS
EMAIL_CODE_MAX_ATTEMPTS
```

约束：

- 生产环境必须使用稳定、显式配置的 `AUTH_ENCRYPTION_KEY` 和 `EMAIL_CODE_PEPPER`。
- 不得把真实授权码写入仓库、`.env.example`、日志、异常响应或前端 bundle。
- `.env.example` 只放空值与说明。
- `SMTP_AUTH_SECRET`/后台填写的“授权码或应用专用密码”使用 Fernet 加密后存库。
- 管理 API 返回 `auth_secret_configured: true/false` 和脱敏预览，永不返回完整授权码。
- 后台编辑时，授权码留空代表“不变”；单独提供明确的“清除授权码”动作，避免空字符串误删。
- 配置优先级必须写清楚并保持一致。建议：
  1. 数据库中已启用的邮件设置；
  2. 环境变量；
  3. development/test 的 capture 模式；
  4. production 未配置时明确报“邮件服务未配置”，不得假装发送成功。
- 生产环境禁止 `SMTP_SECURITY=none`。

### 2. 数据库邮件设置

建立单例配置表，例如 `email_settings`，至少包含：

```text
id
enabled
smtp_host
smtp_port
smtp_security
smtp_username
smtp_auth_secret_encrypted
from_email
from_name
reply_to
timeout_seconds
created_at
updated_at
updated_by
```

若使用单例记录，必须通过固定主键或唯一约束保证不会出现多个“当前配置”。

### 3. SMTP 发送

- 使用 Python 标准库 `smtplib` + `email.message.EmailMessage` 即可，不要无理由引入大型邮件 SDK。
- SMTP 网络操作设置明确超时，建议 10 秒。
- FastAPI 异步端点不能直接阻塞事件循环；把同步 SMTP 操作放进线程执行，或采用同等可靠方案。
- 正确支持：
  - SMTP over SSL；
  - STARTTLS 后再登录；
  - UTF-8 发件人名和主题；
  - HTML + `text/plain` 双格式；
  - 正确的 `From`、`To`、`Reply-To`、`Date`、`Message-ID`。
- SMTP 错误映射为安全、可读的后端错误；不得把用户名、授权码或完整上游响应回传给普通用户。
- 发送失败时验证码记录标为 `send_failed`，普通用户不得拿到验证码。
- 自动化测试必须使用 fake/mock SMTP，禁止测试套件向真实邮箱发信。

### 4. 本地 capture 模式

为开发和自动化测试提供 `capture` 模式：

- 只允许 `APP_ENV in ("development", "test")`。
- 仍然创建加密的验证码记录，但不连接真实 SMTP。
- 验证码不得通过公开 API 返回，也不得写到普通应用日志。
- 开发人员通过受保护的管理后台查询。
- 如果生产环境配置为 `capture`，启动或发送时必须拒绝，禁止把“未发信”伪装成“已发送”。

---

## 七、邮件内容与格式

邮件必须同时提供纯文本和 HTML。不得依赖外部图片、跟踪像素或远程 CSS。

### 1. 注册验证码邮件

主题：

```text
【TalentMatch】注册验证码：123456
```

正文必须包含：

- TalentMatch 品牌名；
- 明显的 6 位验证码；
- “用于注册 TalentMatch 账号”；
- “10 分钟内有效”；
- “请勿转发或告知他人”；
- “若非本人操作，请忽略本邮件”；
- 发送时间；
- 系统自动邮件提示。

HTML 结构应使用邮件客户端兼容的 table + inline style，验证码在关闭图片时仍清晰可见。移动端宽度自适应，主体最大宽度约 560—600px。

### 2. 重置密码验证码邮件

主题：

```text
【TalentMatch】重置密码验证码：123456
```

正文明确说明：

- 此验证码用于重置密码；
- 有效期；
- 完成重置后其他已登录会话将失效；
- 非本人操作时不要使用验证码，并建议检查账号安全。

### 3. 测试邮件

主题：

```text
【TalentMatch】邮件服务测试成功
```

正文包含 SMTP 主机（可显示）、发送时间和“这是一封管理员触发的测试邮件”，不得包含授权码。

### 4. 模板实现

- 邮件模板放在独立模块或 `app/templates/email/`，不要在路由中拼接大段 HTML。
- 对姓名、邮箱、动态文本做 HTML escaping。
- 不允许管理员在本任务中直接输入任意 HTML 模板并原样发送，避免存储型注入和钓鱼风险。

---

## 八、管理员后台：邮件设置与验证码查询

新增导航项“邮件与验证码”，建议页面：

```text
GET /admin/email
```

该页面必须继续依赖 `get_current_admin_cookie`。

新增管理 API，全部挂在现有 `/api/admin` 路由下并受 `get_current_admin` 保护：

```text
GET  /api/admin/email/settings
PUT  /api/admin/email/settings
POST /api/admin/email/test
GET  /api/admin/email/verification-codes
POST /api/admin/email/verification-codes/{id}/reveal
```

### 1. 邮件设置区

支持：

- 启用/停用；
- SMTP host；
- port；
- SSL / STARTTLS；
- 用户名；
- 邮箱授权码/应用专用密码；
- 发件邮箱；
- 发件人名称；
- Reply-To；
- 超时；
- 保存；
- 发送测试邮件。

要求：

- 授权码输入框默认空，不把旧密文解密回填到浏览器。
- 页面只显示“已配置”和脱敏预览。
- 测试邮件收件地址由管理员明确输入。
- 保存成功后重新读取脱敏配置，不能让原始授权码残留在 DOM、URL 或控制台。
- 更新记录 `updated_by`。
- 每次配置修改和测试发送都写安全审计日志，包含管理员 ID、动作、结果和时间，不包含 secret。

### 2. 验证码记录区

列表至少显示：

- 邮箱（默认部分脱敏，管理员可以看完整目标邮箱，但不要出现在 URL）；
- 用途：注册/重置密码；
- 状态；
- 创建、发送、过期、消费时间；
- 尝试次数/最大次数；
- 请求 IP 掩码；
- 是否仍可查看验证码；
- 分页、用途筛选、状态筛选、邮箱搜索。

### 3. 查看验证码

用户明确要求验证码可以在后台查询，因此实现受控 reveal：

- 列表接口默认不返回验证码和 `code_ciphertext`。
- 管理员主动点击“查看验证码”后调用单条 POST reveal API。
- 只允许查看尚未超过密文保留期且可解密的记录。
- API 返回验证码和剩余有效秒数；页面 30 秒后自动从 DOM 清除并重新变为掩码。
- 每次 reveal 写 `warning` 级安全审计：管理员 ID、验证码记录 ID、用途、目标邮箱掩码、时间；绝不能把验证码本身写入审计日志。
- 响应加：

```http
Cache-Control: no-store
Pragma: no-cache
```

- 不允许普通用户通过任何 `/api/auth/*` 接口查询验证码。
- 不允许按邮箱直接 reveal；必须先查到管理员列表中的服务端记录 ID，再对单条记录操作。
- 管理接口不向 Express 的 `PUBLIC_PROXY_PATHS` 添加任何白名单。

### 4. 管理页面安全

- 使用现有 `Admin.API` 调用方式和样式体系。
- 所有动态内容使用 `textContent` 或现有 `Admin.escapeHtml()`，禁止直接把邮箱、错误消息等插入未转义 `innerHTML`。
- 不在 localStorage/sessionStorage 保存验证码或 SMTP 授权码。
- 离开页面、切换筛选或 30 秒到期时清理已显示验证码。

---

## 九、前端认证体验

把当前 `LoginModal.tsx` 演进为同一个认证弹窗中的三种模式，或者新建语义清晰的组件；不要复制三套互不共享的弹窗状态。

模式：

```text
login
register
forgot-password
```

### 1. 登录模式

- 邮箱；
- 密码；
- 显示/隐藏密码；
- 登录按钮；
- “忘记密码？”；
- “没有账号？立即注册”；
- 开发测试账号只在 `import.meta.env.DEV` 显示，保持当前行为。

### 2. 注册模式

- 姓名；
- 邮箱；
- 邮箱验证码；
- “发送验证码”按钮与 60 秒倒计时；
- 密码；
- 确认密码；
- 密码显示/隐藏；
- 注册按钮；
- “已有账号？返回登录”。

### 3. 找回密码模式

- 邮箱；
- 验证码；
- 发送验证码；
- 新密码；
- 确认新密码；
- 重置按钮；
- 返回登录。

### 4. 交互要求

- API 方法集中放入 `talentmatch-frontend/src/auth.ts`，例如：
  - `sendRegisterCode`
  - `register`
  - `sendPasswordResetCode`
  - `resetPassword`
- 所有公开认证请求继续走 `/api/platform/storage` 包装格式。
- 请求期间禁用对应按钮，防止重复提交。
- 倒计时以服务端 `resend_after` 为准；刷新/切换模式后服务端仍然会限流，前端不能绕过。
- 区分字段错误、限流、邮件服务故障和网络故障，显示可理解的中文文案。
- 找回密码发送成功只显示通用文案。
- 注册成功后切到登录模式并预填邮箱。
- 重置成功后清除本地旧 Token/User（若存在），切到登录模式并预填邮箱。
- 切换模式时清理密码、验证码和错误，不要把敏感字段跨模式保留。
- 弹窗支持：
  - Escape 关闭；
  - 合理的初始焦点；
  - label 与 input 正确关联；
  - 键盘提交；
  - `aria-live` 错误/成功提示；
  - 小屏 390×844 不溢出，内容较长时弹窗内部可滚动；
  - 点击“显示密码”按钮不能触发表单提交。
- 保持当前深色紫色 TalentMatch 视觉风格，只做认证作用域 CSS，不能全局污染其他页面。

---

## 十、建议代码边界

最终文件名可以按现有风格微调，但职责必须清晰。建议：

```text
app/schemas/auth.py
app/services/auth_codes.py
app/services/email_service.py
app/templates/email/verification_code.html
app/templates/email/verification_code.txt
app/templates/admin/email.html
tests/test_auth_registration.py
tests/test_auth_password_reset.py
tests/test_email_service.py
tests/test_admin_email.py
```

需要局部修改：

```text
app/api/routes/auth.py
app/api/routes/admin.py
app/core/config.py
app/core/security.py
app/db/migrations.py
app/models/user.py
app/main.py（仅在确有初始化需要时）
app/templates/admin/base.html 或 admin.py 的 nav_items
app/static/admin/*
talentmatch-frontend/server.ts
talentmatch-frontend/src/auth.ts
talentmatch-frontend/src/components/LoginModal.tsx
talentmatch-frontend/src/index.css
deploy/.env.example
deploy/docker-compose.competition.yml
scripts/local-env.example.ps1
README.md
docs/auth-endpoint-matrix.md
```

不要为了“整洁”重写整个 `auth.py`、`server.ts`、`App.tsx` 或全局 CSS。保留现有接口兼容性和用户改动。

---

## 十一、错误状态和响应要求

统一、可测试地处理：

- 400：业务输入不合法；
- 401：未登录、登录失败或会话失效；
- 403：账号禁用、非管理员访问管理接口；
- 409：注册邮箱已存在；
- 422：Pydantic 字段校验失败；
- 429：验证码/登录请求过于频繁；
- 503：邮件服务未配置或暂时不可用。

注意：

- FastAPI 当前有自定义异常处理器；先读 `app/core/exceptions.py`，确保新增响应不会被意外改形。
- 不把 SQL、堆栈、SMTP secret、JWT、验证码或加密密文放进响应。
- 找回密码发送接口的防枚举规则优先于“详细报错”；即使邮箱不存在也不能返回 404。
- SMTP 全局未配置时可以返回 503；这代表系统级故障，不是邮箱存在性。

---

## 十二、必须新增的自动化测试

不得只测 happy path。测试使用 mock DB/fake SMTP 或项目现有测试习惯，不能访问真实外网。

### 1. 注册

- 合法注册验证码发送；
- 邮箱标准化；
- 已注册邮箱发送注册码返回 409；
- 正确验证码成功注册；
- 错误、过期、已消费、被替代验证码失败；
- 验证码最多尝试次数；
- 同一验证码不可注册两次；
- 并发邮箱唯一冲突转换为 409；
- 客户端传 `role=admin` 不能提权；
- 密码长度、类型、空白和 bcrypt 72-byte 边界；
- 注册成功 password 只以 bcrypt 哈希入库；
- `email_verified_at` 正确；
- 验证码消费与用户创建事务一致。

### 2. 忘记密码

- 存在/不存在邮箱的发送响应状态和结构一致；
- 不存在邮箱不发真实邮件；
- 正确验证码重置密码；
- 错误、过期、消费、用途不匹配验证码失败；
- 注册验证码不能用于重置密码，反之亦然；
- 重置成功清空 `session_id`；
- 旧密码不能登录，新密码可以登录；
- 旧 JWT 立即失效；
- 重置写入与验证码消费事务一致。

### 3. 验证码与限流

- 6 位、包含前导零时仍保留字符串；
- 使用安全随机源；
- 数据库没有验证码明文列；
- HMAC 比较正确；
- 密文可由服务端正确解密；
- 同邮箱 60 秒、每小时次数、IP 次数、最大校验次数；
- 429 和 `Retry-After`；
- 新码使旧码 superseded；
- 过期/消费密文清理；
- 生产环境拒绝 capture。

### 4. 邮件

- SSL 与 STARTTLS 路径；
- STARTTLS 在 login 前执行；
- 超时与认证失败；
- 发送失败写 `send_failed`；
- HTML + text/plain 都存在；
- UTF-8 中文主题正确；
- 注册/重置主题和用途不混淆；
- 动态文本 escaping；
- 测试邮件不包含授权码；
- 日志和响应不泄漏 secret/code；
- 测试过程中没有真实网络发送。

### 5. 管理后台

- 未登录访问管理 API 为 401；
- 普通用户为 403；
- 管理员可读取脱敏邮件设置；
- 获取设置永不返回授权码明文或密文；
- 更新时空授权码保持原值；
- 测试发送需要管理员；
- 验证码列表默认没有 code/ciphertext；
- reveal 需要管理员；
- reveal 有 `Cache-Control: no-store`；
- reveal 记录审计但日志不包含验证码；
- 过期且已清密文的记录不能 reveal。

### 6. Express 与前端

- 四个新增公开路径能通过 Express 到达 FastAPI；
- `/api/auth/me`、`/api/auth/logout` 仍受保护；
- 不允许通配整个 `/api/auth/*`；
- 注册、找回、登录三模式可切换；
- 倒计时和重复点击；
- 密码确认；
- 成功后的模式切换和邮箱预填；
- 390×844 不横向溢出；
- TypeScript、lint、build 无错误。

### 7. 现有回归

现有以下语义必须继续通过：

- 登录成功返回 token/user 并设置 Cookie；
- 登录新会话使旧会话失效；
- logout 清 session 并删除 Cookie；
- `/api/auth/me` 只返回 Token 对应用户；
- admin 路由角色保护；
- 生产 docs/CORS/seed 安全限制。

不得删除、跳过或放宽已有认证测试来制造“通过”。

---

## 十三、实际验收步骤

### 阶段 0：基线

1. 运行 `git status --short` 和 `git diff --` 查看本任务会触及的脏文件。
2. 完整阅读：
   - `app/api/routes/auth.py`
   - `app/core/security.py`
   - `app/core/config.py`
   - `app/core/exceptions.py`
   - `app/db/migrations.py`
   - `app/models/user.py`
   - `app/api/routes/admin.py`
   - `app/templates/admin/base.html`
   - `app/static/admin/app.js`
   - `talentmatch-frontend/server.ts` 的 auth/proxy 部分
   - `talentmatch-frontend/src/auth.ts`
   - `talentmatch-frontend/src/components/LoginModal.tsx`
   - `talentmatch-frontend/src/App.tsx` 的登录状态接线
   - 所有现有 `tests/test_auth*.py`。
3. 记录基线测试真实结果，不能把基线已有失败算成本次成功。

### 阶段 1：数据库、schema 与服务层

1. 先实现幂等迁移和 schema。
2. 实现验证码生成、HMAC、加密、生命周期、限流和事务。
3. 实现邮件配置解析、SMTP 发送、模板和 capture。
4. 为服务层先写单元测试。

### 阶段 2：FastAPI

1. 实现四个公开认证接口。
2. 实现管理员邮件设置、测试发送、验证码列表和 reveal。
3. 加管理页面路由与导航。
4. 检查真实 OpenAPI（development）和错误结构。

### 阶段 3：Express 与 React

1. 精确扩充 `PUBLIC_PROXY_PATHS`。
2. 扩充 `auth.ts`。
3. 完成三模式认证 UI。
4. 保持现有 `onLogin`、用户状态、AuthGuard 和退出逻辑兼容。

### 阶段 4：部署文档

更新：

- `deploy/.env.example`
- `deploy/docker-compose.competition.yml` 中 Python 服务的邮件/加密环境变量透传；
- `scripts/local-env.example.ps1`
- `README.md`：
  - 常见 QQ 邮箱、163 邮箱、企业邮箱/Gmail 等应填写的是 SMTP 授权码或应用专用密码，不是网页登录密码；
  - 如何进入 `/admin/email`；
  - 如何发送测试邮件；
  - 本地 capture 模式；
  - 生产必须配置的密钥；
- `docs/auth-endpoint-matrix.md` 的接口数量、公开/登录/管理员权限矩阵。

示例文件只能写占位符：

```text
SMTP_AUTH_SECRET=
AUTH_ENCRYPTION_KEY=
EMAIL_CODE_PEPPER=
```

禁止填写真实值。

### 阶段 5：真实验证

至少执行并如实记录：

```powershell
python -m pytest
```

如全量测试耗时过长，先运行：

```powershell
python -m pytest tests/test_security.py tests/test_auth_routes.py tests/test_auth_access.py tests/test_auth_final.py tests/test_auth_integration.py
python -m pytest tests/test_auth_registration.py tests/test_auth_password_reset.py tests/test_email_service.py tests/test_admin_email.py
```

前端：

```powershell
Set-Location talentmatch-frontend
npm.cmd run lint
npm.cmd run build
```

然后实际启动服务并验证：

1. capture 模式注册；
2. 管理员后台查询验证码；
3. 完成注册；
4. 新账号登录；
5. 找回密码；
6. 旧会话失效；
7. SMTP 设置保存、脱敏读取；
8. 使用测试邮箱发送一封测试邮件（只有在用户已提供有效 SMTP 配置时；没有配置时不得伪造成功）；
9. 普通用户无法打开管理 API；
10. 桌面与 390×844 移动端认证弹窗。

若没有真实 SMTP 授权码，只能报告“fake SMTP 和 capture 已验证，真实外发未验证”，禁止声称真实邮件已收到。

---

## 十四、强制验收标准

只有同时满足以下条件才可报告完成：

1. 新用户必须通过注册邮箱验证码才能创建。
2. 客户端无法指定管理员角色。
3. 忘记密码不泄露邮箱是否存在。
4. 验证码有有效期、重发冷却、小时限流、最大尝试次数、用途隔离、一次性消费。
5. 验证码不明文落库，普通日志和公开响应无验证码。
6. 管理员后台能查询记录，并通过单条受审计 reveal 查看仍保留密文的验证码。
7. SMTP 授权码加密保存，GET API 和 HTML 永不回显原文。
8. 邮件同时包含 HTML 和纯文本，主题、用途、有效期和安全提醒正确。
9. SMTP SSL、STARTTLS、超时、失败状态和测试邮件可用。
10. 注册和重置密码的关键写入具备事务一致性。
11. 重置密码后旧 session/JWT 失效。
12. Express 仅放行四个新增公开路径，没有放开整个 auth 前缀。
13. 管理 API 仅管理员可访问。
14. 前端三种模式在桌面和移动端可用，无重复提交、无限 loading、敏感字段残留或横向溢出。
15. 现有认证、权限、Cookie、CORS、生产 docs 和 seed 测试不回归。
16. `pytest`、前端 lint、前端 build 的真实结果均在报告中列出。

---

## 十五、禁止事项

1. 禁止公开 API 返回验证码，即使是 development。
2. 禁止把验证码写入普通日志、浏览器控制台、localStorage、URL 或错误堆栈。
3. 禁止明文保存验证码或 SMTP 授权码。
4. 禁止用可枚举响应告诉攻击者某邮箱是否存在于“忘记密码”流程。
5. 禁止仅靠前端倒计时做限流。
6. 禁止使用客户端传入的角色创建用户。
7. 禁止注册/重置过程出现“验证码已消费但业务写入失败”的半事务状态。
8. 禁止在生产使用 capture、关闭 TLS 或默认开发加密密钥。
9. 禁止把整个 `/api/auth/*` 设为公开。
10. 禁止创建第二套不被 `app.main` 启动执行的数据库迁移。
11. 禁止为了通过测试而删除断言、吞异常、硬编码验证码或跳过安全测试。
12. 禁止重写或回退与本任务无关的用户改动。
13. 禁止提交、推送或创建 PR，除非用户另行明确要求。

---

## 十六、最终交付报告格式

最终必须按以下结构报告，不能只说“已完成”：

1. **最终结果**：通过 / 部分通过 / 不通过。
2. **功能清单**：登录、注册、找回密码、邮件设置、后台查询分别说明。
3. **安全设计**：验证码 HMAC + 加密、授权码加密、限流、防枚举、事务、会话失效。
4. **数据库改动**：表、列、索引、迁移幂等性。
5. **API 改动**：每个新接口、访问级别、成功/错误行为。
6. **邮件行为**：SSL/STARTTLS、模板、capture、真实 SMTP 是否实际验证。
7. **后台行为**：设置脱敏、测试邮件、列表、reveal、审计。
8. **前端行为**：三模式、倒计时、成功跳转、错误态、移动端。
9. **改动文件列表**：每个文件的作用。
10. **测试命令与真实输出摘要**：通过数、失败数；未执行项必须注明。
11. **`git diff --stat` 与现场保护**：说明未回退的用户改动。
12. **剩余限制**：没有真实 SMTP 凭据等必须如实说明。

