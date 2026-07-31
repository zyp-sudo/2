import { JobProfile } from "../types";

export const jobProfiles: JobProfile[] = [
  {
    id: "backend",
    title: "高级后端工程师",
    description: "负责核心高并发微服务架构的设计、开发与优化，保障系统稳定性与极致响应。",
    requirements: [
      "5年以上高并发Java/Go后端开发经验",
      "精通云原生技术栈（Docker, Kubernetes, Service Mesh）",
      "具备百万级/千万级DAU分布式系统架构设计及重构经验",
      "熟练掌握高性能缓存、分布式事务、消息中间件等核心技术",
    ],
  },
  {
    id: "algorithm",
    title: "资深算法工程师",
    description: "负责大语言模型微调、多模态算法研发以及智能化推荐系统的部署和优化。",
    requirements: [
      "硕士及以上学历，计算机或数学相关专业",
      "精通 PyTorch 等深度学习框架，有大规模参数模型训练与微调经验",
      "深刻理解 Transformer, LLM Agent, RAG 检索增强架构",
      "具备良好的工程落地能力，熟悉 Triton 或 TensorRT 部署推理优化",
    ],
  },
  {
    id: "frontend",
    title: "前端技术专家",
    description: "负责企业级核心中后台、低代码平台、可视化引擎及前端前沿技术探索与工程化建设。",
    requirements: [
      "5年以上大型前端项目架构设计与工程化演进经验",
      "精通 React, TypeScript, TailwindCSS 及其核心生态",
      "深入理解前端性能优化（FMP/TTI等指标）、浏览器渲染及模块化规范",
      "有 3D 可视化（Three.js/WebGL）或前端复杂图形渲染经验者优先",
    ],
  },
  {
    id: "product",
    title: "高级产品经理",
    description: "负责 AI 智能化招聘系统及企业数智化管理平台的产品规划、需求提炼与生命周期管理。",
    requirements: [
      "4年以上企业服务(SaaS)或 AI 产品规划经验",
      "具备极强的逻辑思维、业务建模能力及高效的跨部门协作推进力",
      "熟悉敏捷开发流程，能输出高质量 PRD 并推动研发完美交付",
      "拥有大模型(LLM)赋能业务应用场景落地成功案例者优先",
    ],
  },
];

/** 展示用模拟简历正文（人岗评估粘贴 / 候选人 profileText） */
export const mockResumes: Record<string, string> = {
  backend: `林晨 | 男 | 6年经验 | 本科 · 计算机科学 | 上海
手机 138****1024 | 邮箱 linchen@example.com

【求职意向】高级后端工程师 / 基础架构方向

【专业技能】
- 语言：精通 Java（6年）、Go（3年）；熟悉并发模型、JVM 调优与协程调度
- 微服务：Spring Cloud、Dubbo、gRPC；理解 CAP / BASE，有服务治理与灰度发布经验
- 数据与缓存：MySQL 索引与读写分离、Redis Cluster、分布式锁与缓存一致性治理
- 消息与中间件：Kafka、RabbitMQ；具备大促削峰与积压治理实践
- 云原生：Docker、Kubernetes、Helm；了解 Service Mesh 与可观测性（Prometheus / Grafana）

【工作经历】
1. 星云智联科技（2022.08 - 至今）｜高级后端工程师
   - 主导交易结算中台重构，下单链路峰值 QPS 从约 6k 提升至 15k+，P99 延迟下降约 40%
   - 落地 Redis Cluster 与热点 key 治理方案，大促场景缓存穿透率显著下降
   - 推动核心服务容器化，Kubernetes 上稳定运行 100+ Pod，完善健康检查与弹性伸缩

2. 极光数据（2019.06 - 2022.07）｜后端开发工程师
   - 参与千万级 DAU 推送系统改造，优化任务调度与批量写路径，CPU 占用下降约 30%
   - 使用 Seata 落地跨库事务方案，保障资金类流水对账一致性

【项目亮点】
- 「结算中台」：领域拆分 + 异步化对账，支撑双十一峰值流量
- 「配置中心与灰度」：按租户灰度发布，回滚时间从小时级降到分钟级

【教育背景】华东理工大学 · 计算机科学与技术 · 本科（2015 - 2019）`,

  algorithm: `周宁 | 女 | 4年经验 | 硕士 · 人工智能 | 深圳
手机 139****3078 | 邮箱 zhouning@example.com

【求职意向】AI 算法工程师 / LLM 应用方向

【教育背景】
- 浙江大学 · 计算机科学与技术 · 硕士（2020 - 2023）
- 研究方向：检索增强生成、对话系统评测

【专业技能】
- 语言与框架：Python、PyTorch；熟悉 Transformer、Attention、常用 NLP 评测指标
- 大模型：SFT / LoRA / DeepSpeed；了解 RLHF 流程与安全对齐基础
- RAG：LangChain、LlamaIndex、Milvus；Hybrid Search（BM25 + Dense）落地经验
- 工程化：模型服务化、基础量化与吞吐优化；熟悉常见推理部署链路

【工作经历】
1. 深言智能（2023.07 - 至今）｜算法工程师
   - 负责垂域 Agent 意图识别，7B 模型 SFT 后准确率由 78% 提升至 94.5%
   - 搭建企业知识库 RAG，将复杂文档问答幻觉率压至约 5%
   - 参与推理服务优化（KV-Cache / 批处理），单卡并发吞吐提升约 2.4 倍

2. 某云厂商实习（2022.06 - 2022.12）｜算法实习生
   - 评论多标签情感分类（BERT + TextCNN），测试集 F1 ≈ 0.91

【项目亮点】
- 「智能招聘助手」：JD-简历匹配 + 面试问题生成原型
- 「评测集建设」：构建 2k+ 垂域问答对，支撑回归评测

【论文 / 成果】校内 NLP 研讨汇报 2 次；开源过小型 RAG demo`,

  frontend: `王心雅 | 女 | 6年经验 | 本科 · 软件工程 | 北京
手机 137****6612 | 邮箱 wangxinya@example.com

【求职意向】前端技术专家 / 中后台与低代码方向

【专业技能】
- 基础：TypeScript、ES202x、CSS 架构、浏览器渲染与性能指标（FMP / TTI）
- 框架：精通 React 18、Hooks；熟悉 Zustand / Redux Toolkit；了解 Vue 3
- 工程：Vite、Webpack、Turborepo / Monorepo；组件库与设计令牌落地
- 体验：Tailwind、无障碍（WCAG）、动效与复杂可视化（Canvas / SVG）

【工作经历】
1. 云图互动（2022.04 - 至今）｜前端技术专家
   - 主导低代码数据看板架构，拖拽编排数百图表容器，FMP 从 2.8s 优化至约 0.9s
   - 建设企业组件库与主题令牌，统一 4 条产品线视觉与交互
   - 推进 Monorepo，多包联动编译效率提升约 180%

2. 本地生活平台（2020.01 - 2022.03）｜资深前端
   - 商家后台复杂图表虚拟化渲染，解决千级节点卡顿
   - 落地埋点与性能监控面板，支撑核心漏斗观测

【项目亮点】
- 「招聘工作台前端」：候选人卡片流、图谱画布与评估结果页工程化
- 「无障碍改造」：键盘焦点与对比度达标，通过内部 a11y 验收

【教育背景】北京邮电大学 · 软件工程 · 本科（2014 - 2018）`,

  product: `陈雨晴 | 女 | 5年经验 | 本科 · 信息管理 | 上海
手机 136****8840 | 邮箱 chenyuqing@example.com

【求职意向】高级产品经理 / AI + HR SaaS

【专业技能】
- 产品：PRD、用户故事、信息架构；Figma / Axure 高保真原型
- 业务：多租户、RBAC、审批流、CRM / ATS 招聘流程建模
- 数据：SQL 基础、漏斗与留存分析；能与算法/研发共创评测口径
- 协作：双周迭代、Jira / Confluence；跨 HR、研发、销售对齐优先级

【工作经历】
1. 企效科技（2022.09 - 至今）｜高级产品经理
   - 负责「智能招聘」简历推荐模块：梳理 20+ 行业画像，推荐准确率 +22%，邀约转化 +14%
   - 推动评估结果与面试工作台联动，缩短从评估到排期的操作路径
   - 重构权限报表配置，跨租户报表上线周期从数天降到可自助完成

2. 销客云（2021.03 - 2022.08）｜B 端产品经理
   - 设计线索评分与自动分发，销售全链路转化 +18%
   - 落地客户成功健康分看板，支撑续约预警

【项目亮点】
- 「人岗匹配产品化」：定义匹配度解释、能力差距与复评节点
- 「面试官体验」：排期冲突提示与反馈模板，减少协调成本

【教育背景】复旦大学 · 信息管理与信息系统 · 本科（2016 - 2020）`,
};

/** 与 mockResumes 对齐的结构化展示候选人（前端种子 / 文档用） */
export const mockDemoCandidates = [
  {
    key: "backend" as const,
    id: "demo-linchen",
    name: "林晨",
    email: "linchen@example.com",
    phone: "138****1024",
    stage: "待评估",
    skills: ["Java", "Go", "Redis", "微服务", "Kubernetes"],
    experienceYears: 6,
    education: "本科",
    projectScore: 88,
    collaborationScore: 84,
    jobId: "backend",
    jobTitle: "高级后端工程师",
  },
  {
    key: "algorithm" as const,
    id: "demo-zhouning",
    name: "周宁",
    email: "zhouning@example.com",
    phone: "139****3078",
    stage: "待面试",
    skills: ["Python", "LLM", "RAG", "PyTorch", "SQL"],
    experienceYears: 4,
    education: "硕士",
    projectScore: 92,
    collaborationScore: 80,
    jobId: "ai",
    jobTitle: "AI 算法工程师",
  },
  {
    key: "frontend" as const,
    id: "demo-wangxinya",
    name: "王心雅",
    email: "wangxinya@example.com",
    phone: "137****6612",
    stage: "待评估",
    skills: ["React", "TypeScript", "Vite", "可视化", "Tailwind"],
    experienceYears: 6,
    education: "本科",
    projectScore: 86,
    collaborationScore: 88,
    jobId: "frontend",
    jobTitle: "资深前端工程师",
  },
  {
    key: "product" as const,
    id: "demo-chenyuqing",
    name: "陈雨晴",
    email: "chenyuqing@example.com",
    phone: "136****8840",
    stage: "初筛",
    skills: ["产品规划", "B端SaaS", "数据分析", "AI产品", "PRD"],
    experienceYears: 5,
    education: "本科",
    projectScore: 82,
    collaborationScore: 90,
    jobId: "product",
    jobTitle: "高级产品经理",
  },
];
