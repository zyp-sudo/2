# 5.1.3 技术选型与国产化适配边界：实现证据

## 已实现技术栈

| 层级 | 当前实现 | 主要职责 | 仓库证据 |
| --- | --- | --- | --- |
| 浏览器端 | React 19、TypeScript、Vite | 页面渲染、交互与生产构建 | `talentmatch-frontend/package.json` |
| Web 网关 | Node.js 22、Express | 静态资源、接口代理、文件上传与简历解析 | `talentmatch-frontend/server.ts`、`deploy/Dockerfile.web` |
| 业务与数据服务 | Python 3.12、FastAPI、SQLAlchemy | 认证、岗位数据、检索、图谱、向量、RAG、AI Hub | `app/`、`requirements.txt`、`deploy/Dockerfile.python` |
| 规则分析服务 | JDK 21 原生 HttpServer | 规则匹配、知识汇总和演化分析 | `backend/src/`、`deploy/Dockerfile.java` |
| 数据层 | MySQL、Elasticsearch、Neo4j、Milvus | 事实数据、全文检索、图关系和向量召回 | `docker-compose.yml`、`deploy/docker-compose.competition.yml` |

这些组件不是同类产品的简单堆叠：MySQL 保存业务事实，Elasticsearch、Neo4j 和 Milvus 分别服务于文本、关系和向量查询，并允许在源数据与版本信息保留的条件下重建派生索引。该职责分离增加了部署和一致性治理成本，但避免由单一存储同时承担事务、全文搜索、图遍历和向量近邻任务。

## 国产模型与兼容接口

AI Hub 将模型提供方、`base_url`、API Key、模型名称和任务配置分离；当前统一聊天代理按 OpenAI 兼容协议发送请求，已包含 DeepSeek 与自定义兼容地址的配置和端点处理。Web 网关另有 Google Gemini 直接调用路径，Java 分析服务也可通过 `MATCH_AI_BASE_URL`、`MATCH_AI_API_URL`、`MATCH_AI_MODEL` 和 `MATCH_AI_PROVIDER` 接入 OpenAI 兼容接口。因而，核心规则评分不依赖大模型，文本增强服务可以替换为符合接口约定的国产云服务或本地兼容服务。AI Hub 数据模型虽然允许登记 Google、Anthropic 和 Ollama 等提供方类型，但原生协议适配不应在未完成对应适配器和联调前写成已验证能力。

## 证据边界

本项目所称“国产化适配”仅表示模型接口、服务地址、密钥配置和容器部署层具备替换能力。React、FastAPI、MySQL、Elasticsearch、Neo4j、Milvus 等基础组件不能据此统一认定为国产软硬件；项目当前也没有完成国产 CPU、操作系统、数据库、中间件及模型服务组合下的兼容性、性能、安全和等保认证。因此，文档不得使用“完全国产化”“全栈自主可控”或“已通过国产化认证”等表述。

## 本次核验

- 使用本机 JDK 21 对 `backend/src/com/xh202621/*.java` 执行 `javac --release 21` 编译，结果通过。
- `deploy/Dockerfile.java` 的构建与运行镜像已统一为 Eclipse Temurin 21。
- `docker compose -f deploy/docker-compose.competition.yml config --quiet` 配置解析通过。
- 仓库包含 `tests/test_ai_hub_provider_compat.py`，覆盖自定义 OpenAI 兼容地址和模型任务配置等行为；本次环境中的旧虚拟环境解释器路径已失效，未将该测试记为本次实测通过。
