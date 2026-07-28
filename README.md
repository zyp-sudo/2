# TalentMatch 人岗匹配智能评估系统

> **架构定位**：TalentMatch 是一个**三层全栈**系统，不是纯前端项目。架构如下：
>
> | 层 | 目录 | 技术栈 | 端口 |
> |---|------|--------|------|
> | Web 前端 + API 网关 | `talentmatch-frontend/` | React 19 + Vite + Express | `3000` |
> | Python API 后端 | `app/` | FastAPI + SQLAlchemy | `8080` |
> | Java 分析引擎 | `backend/` | JDK 21 | `8081` |
> | 数据基础设施 | `docker-compose.yml` | MySQL + Neo4j + ES + Milvus | 见下表 |

完整服务包括：

- TalentMatch Web：React 19、TypeScript、Vite、Express 网关，端口 `3000`
- Python API：FastAPI，端口 `8080`（含 Swagger `/docs` 和管理后台 `/admin`）
- Java 分析服务：JDK 21，端口 `8081`（知识图谱构建、趋势分析）
- MySQL：业务数据（用户、评估记录），宿主机端口 `3307`
- Elasticsearch：搜索与聚合，端口 `9200`
- Neo4j：人才与能力图谱，HTTP `7474`、Bolt `7687`
- Milvus：人才向量库，端口 `19530`、管理端口 `9091`

> **当前开发分支**：`two`（主分支）。`main` 已废弃，所有新代码提交到 `two`。

## 1. 服务地址

| 服务 | 地址 | 说明 |
| --- | --- | --- |
| TalentMatch 前端 | <http://localhost:3000> | 正式 Web 界面 |
| 前端健康检查 | <http://localhost:3000/api/health> | Express 网关状态 |
| Python API | <http://localhost:8080> | API 入口 |
| Swagger | <http://localhost:8080/docs> | Python API 文档 |
| Python 健康检查 | <http://localhost:8080/api/health> | 数据服务状态 |
| Java API | <http://localhost:8081> | 内部分析服务 |
| Neo4j Browser | <http://localhost:7474> | 图数据库管理界面 |
| Elasticsearch | <http://localhost:9200> | 搜索服务 |
| Milvus WebUI | <http://localhost:9091/webui/> | 向量数据库状态 |

## 2. 下载项目

使用 HTTPS：

```bash
git clone https://github.com/zyp-sudo/hr.git
cd hr
```

或使用已配置 GitHub 公钥的 SSH：

```bash
git clone git@github.com:zyp-sudo/hr.git
cd hr
```

后续获取更新：

```bash
git pull --ff-only origin main
```

如果本地已经修改文件，请先提交或使用 `git stash`，不要直接覆盖同伴的工作。

## 3. 环境要求

| 工具 | 推荐版本 | 最低要求 | 本项目测试版本 |
| --- | --- | --- | --- |
| Git | 2.40+ | 2.30+ | 2.49.0 |
| Python | 3.12 | 3.11 | 3.12.10 |
| Node.js | 22 LTS 或 24 | 22.13+ | 24.18.0 |
| npm | 10+ | 10+ | 11.16.0 |
| JDK / javac | 21 LTS | 21 | 21.0.11 |
| Docker Engine | 24+ | 24+ | 29.4.3 |
| Docker Compose | v2+ | v2+ | v5.1.3 |
| PowerShell | 5.1 或 7+ | 5.1 | Windows 自带版本可用 |

建议至少准备 8 GB 内存和 15 GB 可用磁盘；推荐 12–16 GB 内存。

确认工具安装成功：

```powershell
git --version
python --version
node --version
npm.cmd --version
javac -version
docker --version
docker compose version
```

> Windows PowerShell 如果禁止执行 `npm.ps1`，请使用 `npm.cmd`。本文的 Windows 命令已按此方式编写。

## 4. 容器与版本

`docker-compose.yml` 负责数据库和基础设施；前端、Python API、Java API 默认运行在宿主机上。

| Compose 服务 | Docker 镜像 | 宿主机端口 | 默认本地账号 |
| --- | --- | --- | --- |
| `mysql` | `mysql:8.4` | `3307` | `root / password` |
| `neo4j` | `neo4j:5.26-community` | `7474`, `7687` | `neo4j / password123` |
| `elasticsearch` | `elasticsearch:8.13.4` | `9200` | 未启用鉴权 |
| `milvus-etcd` | `quay.io/coreos/etcd:v3.5.18` | 不对外暴露 | 内部服务 |
| `milvus-minio` | `minio/minio:RELEASE.2024-12-18T13-15-44Z` | 不对外暴露 | `minioadmin / minioadmin` |
| `milvus` | `milvusdb/milvus:v2.6.19` | `19530`, `9091` | 未启用鉴权 |

这些账号仅用于本地开发，不要直接用于公网服务器。

常用容器命令：

```bash
docker compose up -d       # 启动全部基础设施
docker compose ps          # 查看状态和健康检查
docker compose logs -f     # 持续查看日志
docker compose down        # 停止容器，保留数据卷
docker compose down -v     # 停止并删除数据卷，会清空本地数据库
```

## 5. 第一次安装依赖

### 5.1 Python

Windows PowerShell：

```powershell
python -m venv .venv
Set-ExecutionPolicy -Scope Process Bypass
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Linux/macOS：

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

需要运行测试时安装开发依赖：

```bash
python -m pip install -r requirements-dev.txt
```

### 5.2 前端

`package-lock.json` 已提交，团队成员应使用 `npm ci` 获得一致版本。

Windows PowerShell：

```powershell
Set-Location talentmatch-frontend
npm.cmd ci
Set-Location ..
```

Linux/macOS：

```bash
cd talentmatch-frontend
npm ci
cd ..
```

## 6. 启动方式 A：使用 `start.ps1`（Windows 推荐）

确保 Docker Desktop 已启动，在项目根目录执行：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\start.ps1
```

脚本会自动：

1. 启动 MySQL、Neo4j、Elasticsearch、Milvus、etcd 和 MinIO。
2. 等待数据库健康检查通过。
3. 将仓库数据增量同步到 MySQL、Neo4j 和 Elasticsearch。
4. 编译并启动 Java 服务 `8081`。
5. 启动 Python API `8080`。
6. 前端依赖不存在时使用 `npm ci` 安装。
7. 启动 TalentMatch 前端 `3000`。

启动成功后打开 <http://localhost:3000>。

按 `Ctrl+C` 会停止脚本管理的前端、Python 和 Java 进程。数据库容器默认继续运行；停止数据库使用：

```powershell
docker compose down
```

数据库已经初始化、只想重启应用层：

```powershell
$env:SKIP_STORAGE_INIT = "true"
powershell -NoProfile -ExecutionPolicy Bypass -File .\start.ps1
```

启动后自动执行接口冒烟检查：

```powershell
$env:XH_STARTUP_SMOKE_TEST = "true"
powershell -NoProfile -ExecutionPolicy Bypass -File .\start.ps1
```

## 7. 启动方式 B：不使用 `start.ps1`

适合分别观察各服务日志，或使用 Linux/macOS。以下命令均从项目根目录开始。

Linux/macOS 如果已经完成第 5 节的依赖安装，也可以直接运行等价的一键脚本：

```bash
bash start.sh
```

需要手动分别启动时，继续执行下面的步骤。

### 7.1 启动基础设施

```bash
docker compose up -d mysql neo4j elasticsearch milvus-etcd milvus-minio milvus
docker compose ps
```

等待 `mysql`、`neo4j`、`elasticsearch`、`milvus` 显示为 `healthy`。

### 7.2 初始化和同步数据

先激活 Python 虚拟环境，再执行：

```bash
python scripts/bootstrap_storage.py --sync
python scripts/sync_mysql_to_es.py --auto
```

### 7.3 启动 Java 分析服务

新开终端。Windows PowerShell：

```powershell
New-Item -ItemType Directory -Force backend\runtime-out | Out-Null
javac -encoding UTF-8 -d backend\runtime-out backend\src\com\xh202621\*.java
$env:BACKEND_PORT = "8081"
java -cp backend\runtime-out com.xh202621.App
```

Linux/macOS：

```bash
mkdir -p backend/runtime-out
javac -encoding UTF-8 -d backend/runtime-out backend/src/com/xh202621/*.java
BACKEND_PORT=8081 java -cp backend/runtime-out com.xh202621.App
```

### 7.4 启动 Python API

再新开终端，激活 `.venv` 后执行：

```bash
python -m uvicorn app.main:app --host 0.0.0.0 --port 8080
```

检查 <http://localhost:8080/api/health>。

### 7.5 启动 TalentMatch 前端

再新开终端。Windows PowerShell：

```powershell
Set-Location talentmatch-frontend
$env:PORT = "3000"
npm.cmd run dev
```

Linux/macOS：

```bash
cd talentmatch-frontend
PORT=3000 npm run dev
```

打开 <http://localhost:3000>。

## 8. 可选环境配置与 AI 服务

没有 AI API Key 也可以运行，系统会使用本地规则完成基础评估。

> **注意**：前端 Express 网关 (`talentmatch-frontend/server.ts`) 在进程中维护了 HR 候选人、面试和评估数据（`data/hr_state.json` + 内存）。重启前端后评估记录会丢失。生产环境建议将评估数据迁移到 FastAPI + MySQL 持久化。

Windows 用户可复制配置模板：

```powershell
Copy-Item scripts\local-env.example.ps1 scripts\local-env.ps1
Copy-Item talentmatch-frontend\.env.example talentmatch-frontend\.env.local
```

只在本地文件中填写自己的密钥。这两个真实配置文件已被 `.gitignore` 排除，禁止提交。

| 变量 | 默认值或用途 |
| --- | --- |
| `MYSQL_URL` | MySQL SQLAlchemy 连接地址 |
| `NEO4J_URI` | `bolt://localhost:7687` |
| `NEO4J_USERNAME` | `neo4j` |
| `NEO4J_PASSWORD` | 本地默认 `password123` |
| `ES_HOST` | `http://localhost:9200` |
| `MILVUS_URI` | `http://localhost:19530` |
| `JAVA_BACKEND_URL` | Python API 访问 Java 服务，默认 `http://localhost:8081` |
| `JAVA_API_URL` | 前端网关访问 Java 服务，默认 `http://127.0.0.1:8081` |
| `STORAGE_API_URL` | 前端网关访问 Python API，默认 `http://127.0.0.1:8080` |
| `GEMINI_API_KEY` | 可选 Gemini 密钥 |
| `AI_PROVIDER` | `google`、`deepseek` 或 `openai` |
| `AI_BASE_URL` | OpenAI 兼容服务地址 |

AI 模型选择通过管理后台的 **AI Hub → 任务配置** 管理（见第 12 节任务类型表）。支持 Google Gemini、OpenAI、DeepSeek、Anthropic Claude 和本地 Ollama。

#### 8.1 本地开发账号

本地开发时，在 `scripts/local-env.ps1` 中设置：

```powershell
$env:APP_ENV = "development"
$env:ENABLE_DEV_SEED = "1"
```

首次启动时系统会自动创建 5 个**仅限本地开发**的测试账号：

| 邮箱 | 密码 | 姓名 | 角色 |
| --- | --- | --- | --- |
| `admin@talentmatch.cn` | `admin123` | 系统管理员 | admin |
| `hr_zhang@talentmatch.cn` | `hr123456` | 张HR | user |
| `hr_li@talentmatch.cn` | `hr123456` | 李HR | user |
| `iv_wang@talentmatch.cn` | `iv123456` | 王面试官 | user |
| `iv_chen@talentmatch.cn` | `iv123456` | 陈面试官 | user |

> ⚠️ **这些账号仅用于本地开发，密码公开可见。绝对不要在生产环境启用 `ENABLE_DEV_SEED`。**

如果未开启 `ENABLE_DEV_SEED=1`，users 表为空时所有登录请求均返回 `401 邮箱或密码错误`。

### 8.2 生产环境首个管理员

生产部署时，通过环境变量创建第一个管理员账号：

```bash
export APP_ENV=production
export ADMIN_EMAIL=admin@your-company.com
export ADMIN_PASSWORD=YourStrongPasswordHere
```

系统仅在 `users` 表完全为空时（首次部署）根据这两个环境变量创建一个 `admin` 角色账号。已有用户时不会重复创建或覆盖。

不要把真实密码、Token、简历或候选人隐私数据提交到 Git。

## 9. 验证安装

```bash
# 后端测试
python -m pytest

# 存储计数验证（服务启动后）
python scripts/verify_storage_counts.py
```

Windows 前端检查：

```powershell
Set-Location talentmatch-frontend
npm.cmd run lint
npm.cmd run build
```

基础服务检查：

```powershell
Invoke-RestMethod http://localhost:8080/api/health
Invoke-RestMethod http://localhost:3000/api/health
docker compose ps
```

## 10. 常见问题

### Docker 服务一直不健康

```bash
docker compose ps
docker compose logs mysql neo4j elasticsearch milvus
```

确认端口 `3307`、`7474`、`7687`、`9200`、`19530`、`9091` 未被占用，并确认 Docker Desktop 有足够内存。

### `npm.ps1` 无法运行

改用 `npm.cmd ci` 和 `npm.cmd run dev`。

### 应用端口被占用

```powershell
powershell -ExecutionPolicy Bypass -File scripts\stop-dev.ps1
```

### Python 无法连接 MySQL

```powershell
docker compose ps
$env:MYSQL_URL
python scripts\bootstrap_storage.py --sync
```

### 首次启动很慢

首次运行需要下载六个容器镜像、安装 npm 依赖并导入数据。后续会复用镜像、依赖和 Docker 数据卷。

## 11. 项目结构

```text
app/                    FastAPI 后端 — API 路由、服务层、数据模型、管理后台
backend/                Java 知识图谱与趋势分析引擎
talentmatch-frontend/   React 19 前端 + Express API 网关（含本地 HR 数据缓存）
scripts/                初始化、同步、采集、ETL、测试和启动脚本（40+）
data/                   示例数据、ETL 结果与数据库导入文件
deploy/                 Docker 生产部署配置（Dockerfile × 3 + compose）
tests/                  Python 自动化测试（pytest）
docs/                   项目文档索引、设计说明、交付验收报告
docker-compose.yml      本地基础设施容器编排（6 个服务）
requirements.txt        Python 运行依赖（FastAPI, SQLAlchemy, Neo4j, Milvus…）
requirements-dev.txt    Python 测试依赖（pytest）
start.ps1 / start.sh    Windows/Linux 一键启动脚本
```

采集、ETL 与知识图谱脚本的详细用法见 [`docs/data-pipeline.md`](docs/data-pipeline.md)。

## 12. 功能模块总览

| 模块 | 功能说明 | 状态 | 入口 / 路径 |
|------|---------|------|------------|
| 岗位管理 | MySQL 实时读取 + ES 全文搜索 + 自定义岗位 | ✅ 完成 | 导航栏 → 岗位管理 |
| 人岗匹配评估 | AI 评分（含本地 fallback）+ 多候选人画布 + 拖拽卡片 | ✅ 完成 | 导航栏 → 人岗匹配 → 匹配结果 |
| 人才能力图谱 | 交互式拖拽知识图谱 + 岗位适配分析 + popover 详情 | ✅ 完成 | 导航栏 → 人岗匹配 → 人才图谱 |
| **候选人横向对比** | **点击两个候选人形成连线 + AI 对比分析（本次新增）** | ✅ 完成 | 导航栏 → 候选人对比 / 图谱页点击 |
| 评估结果 | 评估记录列表 + 详情 + 维度雷达 + 缺口分析 | ✅ 完成 | 导航栏 → 评估结果 |
| 面试管理 | 日历/列表/看板三视图 + 完整 CRUD + 通知 | ✅ 完成 | 导航栏 → 面试管理 |
| 招聘趋势洞察 | 岗位需求时间序列 + 技能热度变化 + 对比模式 | ✅ 完成 | 导航栏 → 招聘趋势 |
| 特别关注 | 候选人收藏夹 + 最新评估追踪 | ✅ 完成 | 导航栏 → 特别关注 |
| AI Hub | 多供应商管理 + 任务模型配置 + Token 用量统计 | ✅ 完成 | 管理后台 → AI Hub |
| 管理后台 | Dashboard + 实时日志(SSE) + ETL 治理 + 数据质量报告 | ✅ 完成 | `/admin` |
| 岗位能力图谱 | Competition 模块 + Neo4j 全景图 + 版本 diff | ✅ 完成 | 导航栏 → 岗位能力图谱 |
| 公司 Agent | 企业定制评分引擎 + 外部 API 适配器 | ✅ 完成 | `/api/company-agent` |
| 向量检索 | Milvus 人才相似搜索 + 混合检索 | ✅ 完成 | `/api/talent-vectors` |
| 邮件认证 | SMTP / Capture 双模式 + 邮箱验证码 + 安全审计 | ✅ 完成 | 登录/注册流程 |

### AI 任务类型

AI Hub 管理后台（`/admin` → AI Hub → 任务配置）支持以下任务类型，可分别指定模型：

| 任务类型 | 用途 | 调用场景 |
|---------|------|---------|
| `resume_extract` | 简历字段提取（姓名、技能、学历等） | 上传简历后自动触发 |
| `resume_evaluate` | 人岗匹配评估（评分、雷达图、缺口） | 点击"开始评估" |
| **`candidate_compare`** | **候选人横向对比分析（本次新增）** | 对比页点击"AI 对比分析" |
| `chat` | 通用 AI 对话 / Company Agent | 增强评分等场景 |
| `job_auto_fill` | 岗位描述和要求自动补全 | 添加新岗位时触发 |

> 没有 AI API Key 也可以使用：系统内置了基于关键词和规则的本地 fallback 逻辑。

## 13. 候选人数据流转

系统内部候选人数据按以下路径流转：

```text
上传简历 / 手动填写
       │
       ▼
   AI 评估 (/api/evaluate)
       │
       ├──→ 评估记录 (history[]) ──→ 评估结果页
       │
       └──→ 候选人档案 (hr_state.json) ──→ "添加已有"下拉
                │
                ├──→ 人才能力图谱 ──→ 岗位适配分析
                │
                └──→ 候选人横向对比 ──→ AI 对比分析
```

### 候选人对比使用流程

1. 进入方式：导航栏 → **候选人对比**，或从人才图谱页点击"候选人对比"按钮
2. 选择两位候选人：通过卡片上的下拉选择器分别挑选候选人 A 和 B
3. 查看对比指标：五维条形图（技能覆盖、相关经验、学历背景、项目经历、协作能力）自动更新
4. 连线效果：两位候选人卡片之间显示 SVG 贝塞尔曲线连接线
5. **AI 对比分析**：点击顶部"AI 对比分析"按钮 → 调用后端 AI 引擎 → 结果面板展开
   - 综合对比结论
   - 录用建议
   - 各维度评分对比
   - 优劣势分析
6. AI 不可用时自动降级为本地规则计算，不影响基本功能

## 14. Git 分支策略

- **主分支**：`two`（当前活跃开发分支）
- `main` 已废弃，不要向 `main` 提交代码

```bash
git switch two
git pull --ff-only origin two
git switch -c feature/your-feature
```

提交前至少执行：

```bash
python -m pytest
cd talentmatch-frontend
npm run lint
npm run build
```

不要提交：

- `.env`、`.env.local`、`scripts/local-env.ps1`
- API Key、数据库生产密码
- `node_modules/`、`.venv/`、`dist/`
- 本地 SQLite 数据库、日志和临时候选人数据
- 新生成的大体积爬虫原始响应

更多设计说明请查看 [`docs/index.md`](docs/index.md)。
