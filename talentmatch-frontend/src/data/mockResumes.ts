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
  java: `沈予安 | 男 | 4年经验 | 本科 · 软件工程 | 杭州
手机 138****2618 | 邮箱 yuan.shen@example.com

【求职意向】Java 开发工程师

【专业技能】
- 精通 Java、Spring Boot、MyBatis；熟悉 MySQL 与 Redis
- 具备接口性能优化、灰度发布与缓存治理经验

【工作经历】
澄湾科技｜Java 开发工程师（2023.03 - 至今）
- 订单履约域下单接口 P99 从 280ms 降至 110ms

【教育背景】杭州电子科技大学 · 软件工程 · 本科`,

  frontend: `顾知衡 | 男 | 3年经验 | 本科 · 数字媒体 | 上海
手机 137****9042 | 邮箱 zhiheng.gu@example.com

【求职意向】前端开发工程师

【专业技能】React、Vue、TypeScript、Vite、CSS；中后台组件化与首屏优化

【工作经历】
拾光互动｜前端开发工程师（2023.08 - 至今）
- 候选人卡片与筛选面板首屏从 2.1s 优化到 0.9s

【教育背景】东华大学 · 数字媒体技术 · 本科`,

  product: `叶晚晴 | 女 | 5年经验 | 本科 · 工商管理 | 北京
手机 136****5510 | 邮箱 wanqing.ye@example.com

【求职意向】高级产品经理 | AI 方向

【专业技能】PRD、Figma/Axure、漏斗分析、AI 问答产品化

【工作经历】
北衡科技｜产品经理（2022.05 - 至今）
- 智能助手对话流程与增长实验，周活 +18%

【教育背景】对外经济贸易大学 · 工商管理 · 本科`,

  data: `韩沐川 | 男 | 6年经验 | 硕士 · 统计学 | 深圳
手机 139****7731 | 邮箱 muchuan.han@example.com

【求职意向】数据工程师

【专业技能】Python、SQL、Spark、Hive、Airflow；数仓建模与数据质量

【工作经历】
南科数智｜数据工程师（2021.09 - 至今）
- 招聘漏斗数仓，出数时间从 3 小时降到 25 分钟

【教育背景】中山大学 · 统计学 · 硕士`,

  golang: `乔予白 | 女 | 2年经验 | 本科 · 计算机 | 成都
手机 135****2286 | 邮箱 yubai.qiao@example.com

【求职意向】Go 后端工程师

【专业技能】Go、gRPC、MySQL、Redis、Kubernetes 基础

【工作经历】
巴蜀云｜Go 开发工程师（2024.07 - 至今）
- 配置下发服务，支持 200+ 租户开关热更新

【教育背景】电子科技大学 · 计算机科学与技术 · 本科`,
};

/** 与 mockResumes 对齐的结构化展示候选人（前端种子 / 文档用） */
export const mockDemoCandidates = [
  {
    key: "java" as const,
    id: "demo-shenyuan",
    name: "沈予安",
    email: "yuan.shen@example.com",
    phone: "138****2618",
    stage: "已评估",
    skills: ["Java", "Spring Boot", "MySQL", "Redis", "微服务"],
    experienceYears: 4,
    education: "本科",
    projectScore: 88,
    collaborationScore: 84,
    jobId: "java",
    jobTitle: "Java 开发工程师",
  },
  {
    key: "frontend" as const,
    id: "demo-guzhiheng",
    name: "顾知衡",
    email: "zhiheng.gu@example.com",
    phone: "137****9042",
    stage: "已评估",
    skills: ["React", "TypeScript", "Vue", "Vite", "CSS"],
    experienceYears: 3,
    education: "本科",
    projectScore: 86,
    collaborationScore: 88,
    jobId: "fe-junior",
    jobTitle: "前端开发工程师",
  },
  {
    key: "product" as const,
    id: "demo-yewanqing",
    name: "叶晚晴",
    email: "wanqing.ye@example.com",
    phone: "136****5510",
    stage: "初筛",
    skills: ["产品规划", "Axure", "Figma", "数据分析", "AI产品"],
    experienceYears: 5,
    education: "本科",
    projectScore: 82,
    collaborationScore: 91,
    jobId: "product",
    jobTitle: "高级产品经理",
  },
  {
    key: "data" as const,
    id: "demo-hanmuchuan",
    name: "韩沐川",
    email: "muchuan.han@example.com",
    phone: "139****7731",
    stage: "待面试",
    skills: ["Python", "SQL", "Spark", "Airflow", "Hive"],
    experienceYears: 6,
    education: "硕士",
    projectScore: 92,
    collaborationScore: 83,
    jobId: "data-engineer",
    jobTitle: "数据工程师",
  },
  {
    key: "golang" as const,
    id: "demo-qiaoyubai",
    name: "乔予白",
    email: "yubai.qiao@example.com",
    phone: "135****2286",
    stage: "待评估",
    skills: ["Go", "gRPC", "MySQL", "Redis", "Kubernetes"],
    experienceYears: 2,
    education: "本科",
    projectScore: 76,
    collaborationScore: 80,
    jobId: "golang",
    jobTitle: "Go 后端工程师",
  },
];
