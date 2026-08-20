export type SkillRequirement = {
  skill: string;
  aliases: string[];
  weight: number;
  dimension: string;
  kind?: "required" | "preferred";
  prerequisites: string[];
  sourceRequirement: string;
};

export type RoleRequirementSet = {
  jobId: string;
  jobTitle: string;
  requirements: SkillRequirement[];
};

export type SkillEvidence = {
  skill: string;
  weight: number;
  dimension: string;
  kind: "required" | "preferred";
  matchedAlias: string;
  indicator: 1;
  evidence: {
    snippet: string;
    line: number;
    field: string;
  };
  requirementEvidence: {
    relation: "REQUIRES_SKILL";
    relationLabel: "岗位需要技能（REQUIRES_SKILL）";
    sourceJobId: string;
    sourceJobTitle: string;
    sourceRequirement: string;
  };
};

export type SkillGap = {
  skill: string;
  weight: number;
  dimension: string;
  kind: "required";
  prerequisites: string[];
  learningOrder: number;
  requirementEvidence: SkillEvidence["requirementEvidence"];
};

export type MatchCoverageResult = {
  score: number;
  scoreSource: "required_preferred_weighted_coverage_v3";
  scoreLocked: true;
  scoreMeaning: string;
  configurationValid: boolean;
  configurationError: string | null;
  numerator: number;
  denominator: number;
  requiredScore: number;
  preferredBonus: number;
  requiredSkillCount: number;
  preferredSkillCount: number;
  matchedSkills: SkillEvidence[];
  missingSkills: SkillGap[];
  missingPreferredSkills: Array<{
    skill: string;
    weight: number;
    dimension: string;
    kind: "preferred";
    requirementEvidence: SkillEvidence["requirementEvidence"];
  }>;
  dimensionCoverage: Array<{
    dimension: string;
    score: number;
    matchedWeight: number;
    totalWeight: number;
  }>;
};

const DIMENSION_ORDER = ["基础能力", "编程语言", "工程实践", "数据能力", "算法能力", "云原生", "架构能力", "产品能力", "设计能力", "质量安全", "协作管理"];

/** Keyword evidence is not a hiring decision; keep headroom below 100. */
export const PUBLISHED_SCORE_CEILING = 88;
const REQUIRED_SCORE_MAX_WITH_PREFERRED = 80;
const REQUIRED_SCORE_MAX_WITHOUT_PREFERRED = PUBLISHED_SCORE_CEILING;
const PREFERRED_BONUS_MAX = 8;
const SCORE_SOURCE = "required_preferred_weighted_coverage_v3" as const;
const SCORE_MEANING = `必备技能覆盖分最高 ${REQUIRED_SCORE_MAX_WITH_PREFERRED} 分（无加分项岗位最高 ${REQUIRED_SCORE_MAX_WITHOUT_PREFERRED} 分），加分技能最高 ${PREFERRED_BONUS_MAX} 分；词表命中不是录用结论，总分上限 ${PUBLISHED_SCORE_CEILING}。`;

function requirement(
  skill: string,
  aliases: string[],
  weight: number,
  dimension: string,
  sourceRequirement: string,
  prerequisites: string[] = [],
  kind: "required" | "preferred" = "required",
): SkillRequirement {
  return { skill, aliases: [...new Set([skill, ...aliases])], weight, dimension, kind, prerequisites, sourceRequirement };
}

function preferredRequirement(
  skill: string,
  aliases: string[],
  weight: number,
  dimension: string,
  sourceRequirement: string,
): SkillRequirement {
  return requirement(skill, aliases, weight, dimension, sourceRequirement, [], "preferred");
}

const ROLE_REQUIREMENTS: Record<string, SkillRequirement[]> = {
  backend: [
    requirement("Java 或 Go", ["Java", "Go", "Golang"], 1.3, "编程语言", "5年以上 Java/Go 开发经验"),
    requirement("分布式系统", ["分布式", "distributed system"], 1.4, "架构能力", "熟悉分布式系统与云原生技术", ["Java 或 Go"]),
    requirement("云原生", ["云原生", "cloud native", "Kubernetes", "K8s"], 1.1, "云原生", "熟悉分布式系统与云原生技术"),
    requirement("系统架构", ["架构设计", "系统设计", "system design"], 1.2, "架构能力", "具备大型系统架构经验", ["分布式系统"]),
    requirement("性能优化", ["性能优化", "高并发", "performance tuning"], 1.2, "工程实践", "具备性能优化经验", ["系统架构"]),
    preferredRequirement("可观测性", ["Prometheus", "Grafana", "OpenTelemetry", "链路追踪"], 1.0, "工程实践", "加分项：具备可观测性平台建设经验"),
  ],
  java: [
    requirement("Java", [], 1.4, "编程语言", "3年以上 Java 开发经验"),
    requirement("Spring Boot", ["SpringBoot", "Spring"], 1.3, "工程实践", "熟悉 Spring Boot / MyBatis", ["Java"]),
    requirement("MyBatis", [], 1.0, "工程实践", "熟悉 Spring Boot / MyBatis", ["Java"]),
    requirement("MySQL", ["SQL"], 1.1, "数据能力", "掌握 MySQL / Redis 性能调优"),
    requirement("Redis", [], 1.1, "数据能力", "掌握 MySQL / Redis 性能调优"),
    preferredRequirement("消息队列", ["Kafka", "RocketMQ", "RabbitMQ"], 1.0, "架构能力", "加分项：具备消息队列工程经验"),
  ],
  golang: [
    requirement("Go", ["Golang"], 1.4, "编程语言", "2年以上 Go 开发经验"),
    requirement("微服务", ["microservice", "microservices"], 1.2, "架构能力", "熟悉微服务架构与 gRPC", ["Go"]),
    requirement("gRPC", [], 1.1, "工程实践", "熟悉微服务架构与 gRPC", ["Go"]),
    requirement("数据库与缓存优化", ["数据库优化", "缓存优化", "Redis", "MySQL"], 1.1, "数据能力", "具备数据库与缓存优化经验"),
    preferredRequirement("Kubernetes", ["K8s", "云原生"], 1.0, "云原生", "加分项：具备 Kubernetes 生产实践"),
  ],
  devops: [
    requirement("容器编排", ["Kubernetes", "K8s", "Docker", "容器化"], 1.4, "云原生", "熟悉 Kubernetes / Docker"),
    requirement("CI/CD", ["CICD", "持续集成", "持续交付"], 1.3, "工程实践", "掌握 CI/CD 流水线搭建", ["容器编排"]),
    requirement("监控告警", ["监控", "告警", "Prometheus", "Grafana", "observability"], 1.2, "工程实践", "具有监控告警与 on-call 经验"),
    requirement("On-call", ["on call", "值班", "故障响应"], 0.9, "工程实践", "具有监控告警与 on-call 经验", ["监控告警"]),
    preferredRequirement("基础设施即代码", ["Terraform", "Ansible", "IaC"], 1.0, "云原生", "加分项：具备基础设施即代码经验"),
  ],
  ai: [
    requirement("Python", [], 1.3, "编程语言", "熟悉 Python 与 PyTorch"),
    requirement("PyTorch", [], 1.3, "算法能力", "熟悉 Python 与 PyTorch", ["Python"]),
    requirement("大模型微调或部署", ["模型微调", "大模型微调", "LLM 微调", "模型部署", "推理部署"], 1.3, "算法能力", "具有大模型微调或部署经验", ["PyTorch"]),
    requirement("RAG", ["检索增强生成"], 1.2, "算法能力", "理解 RAG、Agent 与向量检索"),
    requirement("Agent", ["智能体"], 1.0, "算法能力", "理解 RAG、Agent 与向量检索"),
    requirement("向量检索", ["vector search", "Milvus", "Faiss", "向量数据库"], 1.0, "数据能力", "理解 RAG、Agent 与向量检索", ["RAG"]),
    preferredRequirement("模型评测", ["模型评测", "LLM 评测", "RAGAS", "评测集"], 1.0, "算法能力", "加分项：具备模型或 RAG 评测经验"),
  ],
  "data-engineer": [
    requirement("Python 或 SQL", ["Python", "SQL"], 1.3, "数据能力", "熟悉 Python / SQL"),
    requirement("大数据处理", ["Spark", "Flink", "Airflow"], 1.3, "数据能力", "掌握 Spark / Flink / Airflow", ["Python 或 SQL"]),
    requirement("数据仓库", ["数仓", "数据仓库", "data warehouse", "ETL"], 1.2, "数据能力", "具备数仓建模经验", ["大数据处理"]),
    requirement("数据治理", ["数据治理", "data governance"], 1.1, "数据能力", "具备数据治理经验", ["数据仓库"]),
    preferredRequirement("数据建模工具", ["dbt", "Dataform"], 1.0, "数据能力", "加分项：熟悉现代数据建模工具"),
  ],
  "data-analyst": [
    requirement("SQL", [], 1.4, "数据能力", "精通 SQL"),
    requirement("分析工具", ["Python", "Excel", "Tableau", "Power BI"], 1.2, "数据能力", "熟练使用 Python/Excel/Tableau", ["SQL"]),
    requirement("业务分析", ["业务分析", "数据分析", "商业分析", "business analysis"], 1.3, "产品能力", "具备业务分析经验", ["SQL"]),
    preferredRequirement("数据可视化", ["Tableau", "Power BI", "可视化看板"], 1.0, "数据能力", "加分项：具备数据可视化交付经验"),
  ],
  nlp: [
    requirement("NLP 或 LLM", ["NLP", "自然语言处理", "LLM", "大语言模型"], 1.4, "算法能力", "熟悉 NLP / LLM"),
    requirement("PyTorch 或 Transformers", ["PyTorch", "Transformers", "Hugging Face"], 1.3, "算法能力", "掌握 PyTorch / Transformers", ["NLP 或 LLM"]),
    requirement("对话或知识图谱", ["对话系统", "智能对话", "知识图谱", "Neo4j"], 1.1, "算法能力", "具有对话系统或知识图谱经验", ["NLP 或 LLM"]),
    preferredRequirement("NLP 评测", ["NLP 评测", "模型评测", "误差分析"], 1.0, "算法能力", "加分项：具备 NLP 评测与误差分析经验"),
  ],
  cv: [
    requirement("OpenCV 或 PyTorch", ["OpenCV", "PyTorch"], 1.3, "算法能力", "熟悉 OpenCV / PyTorch"),
    requirement("目标检测或分割", ["目标检测", "图像分割", "object detection", "segmentation"], 1.4, "算法能力", "掌握目标检测 / 分割算法", ["OpenCV 或 PyTorch"]),
    requirement("模型部署与加速", ["模型部署", "推理加速", "TensorRT", "ONNX"], 1.2, "工程实践", "具有模型部署与加速经验", ["目标检测或分割"]),
    preferredRequirement("多模态", ["多模态", "视觉语言模型", "VLM"], 1.0, "算法能力", "加分项：具备多模态模型经验"),
  ],
  frontend: [
    requirement("React", [], 1.4, "编程语言", "精通 React 与 TypeScript"),
    requirement("TypeScript", ["TS"], 1.3, "编程语言", "精通 React 与 TypeScript"),
    requirement("前端工程化", ["工程化", "Webpack", "Vite", "组件库"], 1.2, "工程实践", "掌握前端工程化", ["React", "TypeScript"]),
    requirement("前端性能优化", ["性能优化", "Web 性能", "首屏优化"], 1.1, "工程实践", "掌握前端性能优化", ["前端工程化"]),
    requirement("复杂中后台", ["中后台", "管理后台", "数据可视化", "dashboard"], 1.0, "工程实践", "具有复杂中后台项目经验", ["React"]),
    preferredRequirement("无障碍", ["无障碍", "可访问性", "accessibility", "a11y"], 1.0, "质量安全", "加分项：具备 Web 无障碍实践"),
  ],
  "fe-junior": [
    requirement("React 或 Vue", ["React", "Vue", "Vue.js"], 1.3, "编程语言", "熟悉 React / Vue"),
    requirement("HTML", ["HTML5"], 1.1, "编程语言", "掌握 HTML5 / CSS3 / JavaScript"),
    requirement("CSS", ["CSS3"], 1.1, "编程语言", "掌握 HTML5 / CSS3 / JavaScript"),
    requirement("JavaScript", ["JS"], 1.3, "编程语言", "掌握 HTML5 / CSS3 / JavaScript"),
    preferredRequirement("前端测试", ["Jest", "Vitest", "Cypress", "前端测试"], 1.0, "质量安全", "加分项：具备前端测试经验"),
  ],
  mobile: [
    requirement("Swift 或 Kotlin", ["Swift", "Kotlin"], 1.3, "编程语言", "熟悉 Swift / Kotlin"),
    requirement("跨端框架", ["Flutter", "React Native", "RN"], 1.2, "工程实践", "掌握 Flutter 或 React Native"),
    requirement("移动端开发", ["iOS", "Android", "移动端", "客户端开发"], 1.3, "工程实践", "具有移动端开发经验", ["Swift 或 Kotlin"]),
    preferredRequirement("移动端性能", ["启动优化", "卡顿优化", "移动端性能"], 1.0, "工程实践", "加分项：具备移动端性能优化经验"),
  ],
  product: [
    requirement("B 端产品", ["B端", "B 端", "企业级产品", "SaaS"], 1.3, "产品能力", "具备 B 端产品经验"),
    requirement("业务建模", ["业务建模", "领域建模", "需求分析"], 1.2, "产品能力", "具备业务建模能力"),
    requirement("数据分析", ["数据分析", "SQL", "指标体系"], 1.1, "数据能力", "具备数据分析能力"),
    requirement("AI 产品落地", ["AI 产品", "人工智能产品", "大模型产品", "智能产品"], 1.3, "产品能力", "熟悉 AI 产品落地流程", ["业务建模"]),
    preferredRequirement("实验设计", ["A/B 测试", "AB测试", "实验设计", "灰度实验"], 1.0, "数据能力", "加分项：具备产品实验设计经验"),
  ],
  "pm-junior": [
    requirement("原型设计", ["Axure", "Figma", "原型设计"], 1.3, "产品能力", "熟练 Axure/Figma 原型设计"),
    requirement("用户调研", ["用户调研", "用户访谈", "问卷"], 1.2, "产品能力", "具备用户调研能力"),
    requirement("数据分析", ["数据分析", "SQL", "Excel"], 1.1, "数据能力", "具备数据分析能力"),
    preferredRequirement("PRD", ["PRD", "需求文档"], 1.0, "产品能力", "加分项：具备完整需求文档经验"),
  ],
  designer: [
    requirement("Figma 或 Sketch", ["Figma", "Sketch"], 1.4, "设计能力", "精通 Figma/Sketch"),
    requirement("B 端或数据产品设计", ["B端设计", "B 端设计", "数据产品设计", "后台设计"], 1.2, "设计能力", "具有 B 端或数据类产品设计经验", ["Figma 或 Sketch"]),
    requirement("设计系统", ["设计系统", "Design System", "组件规范"], 1.3, "设计能力", "熟悉设计系统搭建与交付", ["Figma 或 Sketch"]),
    preferredRequirement("无障碍设计", ["无障碍设计", "可访问性设计", "WCAG"], 1.0, "设计能力", "加分项：具备无障碍设计经验"),
  ],
  qa: [
    requirement("测试方法", ["软件测试", "功能测试", "测试用例", "测试方法"], 1.3, "质量安全", "熟悉测试方法论"),
    requirement("自动化测试", ["Selenium", "Pytest", "自动化测试"], 1.3, "质量安全", "掌握 Selenium / Pytest 等自动化框架", ["测试方法"]),
    requirement("CI/CD 集成测试", ["集成测试", "CI/CD", "CICD"], 1.1, "工程实践", "具备 CI/CD 集成测试经验", ["自动化测试"]),
    preferredRequirement("性能测试", ["性能测试", "JMeter", "压测"], 1.0, "质量安全", "加分项：具备性能测试经验"),
  ],
  security: [
    requirement("Web 安全或渗透测试", ["Web 安全", "渗透测试", "penetration testing", "漏洞挖掘"], 1.4, "质量安全", "熟悉 Web 安全 / 渗透测试"),
    requirement("安全编码", ["安全编码", "代码审计", "SAST"], 1.2, "质量安全", "掌握安全编码规范", ["Web 安全或渗透测试"]),
    requirement("漏洞响应与合规", ["漏洞响应", "应急响应", "安全合规", "等保"], 1.2, "质量安全", "具备漏洞响应与合规经验", ["Web 安全或渗透测试"]),
    preferredRequirement("云安全", ["云安全", "容器安全", "Kubernetes 安全"], 1.0, "云原生", "加分项：具备云原生安全经验"),
  ],
  "tech-manager": [
    requirement("架构设计", ["系统架构", "架构设计", "系统设计"], 1.4, "架构能力", "具备架构设计能力"),
    requirement("技术选型", ["技术选型", "架构决策"], 1.2, "架构能力", "具备技术选型能力", ["架构设计"]),
    requirement("团队建设", ["团队建设", "团队管理", "人员管理"], 1.3, "协作管理", "擅长团队建设"),
    requirement("跨部门协作", ["跨部门", "跨团队", "协作推动"], 1.1, "协作管理", "擅长跨部门协作", ["团队建设"]),
    preferredRequirement("交付治理", ["项目治理", "交付治理", "研发效能"], 1.0, "协作管理", "加分项：具备研发交付治理经验"),
  ],
  presales: [
    requirement("云计算、大数据或 AI", ["云计算", "大数据", "AI", "人工智能"], 1.2, "基础能力", "熟悉云计算 / 大数据 / AI 方案"),
    requirement("解决方案设计", ["解决方案", "方案设计", "solution"], 1.4, "产品能力", "具备解决方案设计能力"),
    requirement("技术 POC", ["POC", "概念验证", "技术验证"], 1.1, "工程实践", "具备技术 POC 经验", ["解决方案设计"]),
    requirement("行业方案交付", ["方案交付", "项目交付", "客户交付"], 1.3, "协作管理", "具有行业解决方案交付经验", ["解决方案设计"]),
    preferredRequirement("标书与招投标", ["招投标", "标书", "RFP"], 1.0, "产品能力", "加分项：具备招投标或 RFP 经验"),
  ],
  intern: [
    requirement("编程语言", ["Python", "Java", "Go", "JavaScript", "C++", "编程"], 1.4, "编程语言", "掌握至少一门编程语言"),
    requirement("计算机基础", ["计算机专业", "计算机科学", "数据结构", "算法", "操作系统", "计算机网络"], 1.2, "基础能力", "计算机相关专业在读"),
    requirement("学习能力", ["学习能力", "快速学习", "自学"], 0.8, "协作管理", "具有良好的学习能力"),
    preferredRequirement("版本控制", ["Git", "GitHub", "GitLab"], 1.0, "工程实践", "加分项：具备版本控制与协作经验"),
  ],
};

function escapeRegExp(value: string): string {
  return value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function aliasPattern(alias: string): RegExp {
  const escaped = escapeRegExp(alias.trim()).replace(/\\\s+/g, "\\s+");
  const latin = /^[A-Za-z0-9+#.\s/-]+$/.test(alias);
  return new RegExp(latin ? `(?<![A-Za-z0-9_+#.])${escaped}(?![A-Za-z0-9_+#.])` : escaped, "i");
}

function sectionLabel(line: string): string | null {
  const match = line.trim().match(/^(核心技能|专业技能|技能|项目经历|项目经验|项目|工作经历|工作经验|经历|教育经历|教育背景|教育|证书|个人总结|求职意向|目标岗位|期望职位)\s*[：:]/);
  return match?.[1] || null;
}

function isNonEvidenceMention(line: string, start: number, end: number, section: string): boolean {
  if (["求职意向", "目标岗位", "期望职位"].includes(section)) return true;
  const before = line.slice(Math.max(0, start - 24), start).toLowerCase();
  const after = line.slice(end, Math.min(line.length, end + 18)).toLowerCase();
  const negationBefore = /(?:不熟悉|不了解|不掌握|不会|未使用过|未接触|没有|缺乏|尚未|无|not\s+(?:familiar|proficient|experienced)(?:\s+with)?|no\s+(?:experience|knowledge)(?:\s+with)?|without\s+(?:experience|knowledge)(?:\s+of|\s+with)?)\s*(?:任何|相关|实际|生产)?\s*$/i;
  const intentionBefore = /(?:计划学习|准备学习|希望学习|正在学习|有意学习|希望转向|目标是|would like to learn|plan(?:ning)? to learn|want to learn)\s*$/i;
  const negationAfter = /^\s*(?:经验不足|经验有限|仅了解概念|not\s+(?:used|mastered)|experience\s*:\s*none)/i;
  return negationBefore.test(before) || intentionBefore.test(before) || negationAfter.test(after);
}

function locateEvidence(text: string, aliases: string[]) {
  const lines = String(text || "").replace(/\r\n?/g, "\n").split("\n");
  let section = "简历正文";
  for (let lineIndex = 0; lineIndex < lines.length; lineIndex += 1) {
    const line = lines[lineIndex];
    section = sectionLabel(line) || section;
    for (const alias of [...aliases].sort((a, b) => b.length - a.length)) {
      if (!alias.trim()) continue;
      const match = aliasPattern(alias).exec(line);
      if (!match) continue;
      if (isNonEvidenceMention(line, match.index, match.index + match[0].length, section)) continue;
      const compact = line.trim().replace(/\s+/g, " ");
      return {
        matchedAlias: match[0],
        snippet: compact.length > 180 ? `${compact.slice(0, 177)}...` : compact,
        line: lineIndex + 1,
        field: section,
      };
    }
  }
  return null;
}

function requirementSource(profile: RoleRequirementSet, item: SkillRequirement): SkillEvidence["requirementEvidence"] {
  return {
    relation: "REQUIRES_SKILL",
    relationLabel: "岗位需要技能（REQUIRES_SKILL）",
    sourceJobId: profile.jobId,
    sourceJobTitle: profile.jobTitle,
    sourceRequirement: item.sourceRequirement,
  };
}

function dependencyDepth(item: SkillRequirement, index: Map<string, SkillRequirement>, visiting = new Set<string>()): number {
  if (!item.prerequisites.length || visiting.has(item.skill)) return 0;
  const next = new Set(visiting).add(item.skill);
  return 1 + Math.max(0, ...item.prerequisites.map((name) => {
    const prerequisite = index.get(name);
    return prerequisite ? dependencyDepth(prerequisite, index, next) : 0;
  }));
}

function transitivelyDependsOn(item: SkillRequirement, target: string, index: Map<string, SkillRequirement>, visiting = new Set<string>()): boolean {
  if (item.prerequisites.includes(target)) return true;
  if (visiting.has(item.skill)) return false;
  const next = new Set(visiting).add(item.skill);
  return item.prerequisites.some((name) => {
    const prerequisite = index.get(name);
    return prerequisite ? transitivelyDependsOn(prerequisite, target, index, next) : false;
  });
}

function compactJobKey(value: string): string {
  return String(value || "")
    .toLowerCase()
    .replace(/javascript/g, "js")
    .replace(/^custom[-_]?/i, "")
    .replace(/[\/·｜|_-]+/g, "")
    .replace(/\s+/g, "");
}

const ROLE_TITLE_HINTS: Array<{ id: string; test: (title: string) => boolean }> = [
  { id: "java", test: (title) => /java/.test(title) && /(后端|开发|工程)/.test(title) },
  { id: "golang", test: (title) => /golang/.test(title) || /go后端/.test(title) || /go开发/.test(title) },
  { id: "fe-junior", test: (title) => /前端开发工程师/.test(title) || (/前端/.test(title) && /(初级|junior)/.test(title)) },
  { id: "frontend", test: (title) => /前端/.test(title) },
  { id: "mobile", test: (title) => /移动端|ios|android|flutter/.test(title) },
  { id: "data-engineer", test: (title) => /数据工程|数仓|etl/.test(title) },
  { id: "data-analyst", test: (title) => /数据分析/.test(title) },
  { id: "nlp", test: (title) => /nlp|自然语言/.test(title) },
  { id: "cv", test: (title) => /计算机视觉|opencv|(?:^|[^a-z])cv工程师/.test(title) },
  { id: "ai", test: (title) => /ai算法|算法工程师|机器学习|大模型/.test(title) },
  { id: "devops", test: (title) => /devops|sre|运维/.test(title) },
  { id: "qa", test: (title) => /测试工程师|质量保障|(?:^|[^a-z])qa(?:工程师)?$/.test(title) },
  { id: "security", test: (title) => /安全工程师|信息安全|渗透/.test(title) },
  { id: "pm-junior", test: (title) => /初级产品/.test(title) },
  { id: "product", test: (title) => /产品经理|产品总监/.test(title) },
  { id: "designer", test: (title) => /设计师|ui\/ux|ux设计/.test(title) },
  { id: "tech-manager", test: (title) => /技术经理|技术总监|研发经理/.test(title) },
  { id: "presales", test: (title) => /售前|解决方案架构/.test(title) },
  { id: "intern", test: (title) => /实习/.test(title) },
  { id: "backend", test: (title) => /后端|服务端/.test(title) },
];

export const JOB_INTENT_LABEL_PATTERN = /(?:求职意向|目标岗位|应聘岗位|期望职位|期望岗位|目标职位)/i;
export const JOB_TITLE_CAPTURE_PATTERN = /((?:资深|高级|中级|初级)?(?:Java\s*后端|Go(?:lang)?\s*后端|Java\s*开发|前端|后端|全栈|Java|Go|Golang|Python|移动端|算法|数据|测试|运维|DevOps|产品|UI\/UX|设计|安全)(?:开发)?(?:工程师|经理|设计师|分析师|科学家|架构师))/i;

export function resolveRoleTemplateId(jobId: string, jobTitle = ""): string | null {
  if (ROLE_REQUIREMENTS[jobId]) return jobId;
  const title = compactJobKey(`${String(jobId || "").replace(/^custom[-_]?/i, " ")} ${jobTitle}`);
  if (!title) return null;
  const hit = ROLE_TITLE_HINTS.find((item) => item.test(title));
  return hit && ROLE_REQUIREMENTS[hit.id] ? hit.id : null;
}

export function roleRequirementsFor(jobId: string, jobTitle: string): RoleRequirementSet {
  const resolved = resolveRoleTemplateId(jobId, jobTitle) || jobId;
  return {
    jobId: resolved,
    jobTitle,
    requirements: (ROLE_REQUIREMENTS[resolved] || []).map((item) => ({
      ...item,
      aliases: [...item.aliases],
      prerequisites: [...item.prerequisites],
    })),
  };
}

export function evaluateRequiredSkillCoverage(profile: RoleRequirementSet, resumeText: string): MatchCoverageResult {
  const validRequirements = profile.requirements
    .filter((item) => Number.isFinite(item.weight) && item.weight > 0)
    .map((item) => ({ ...item, kind: item.kind === "preferred" ? "preferred" as const : "required" as const }));
  const requiredRequirements = validRequirements.filter((item) => item.kind === "required");
  const preferredRequirements = validRequirements.filter((item) => item.kind === "preferred");
  const denominator = requiredRequirements.reduce((total, item) => total + item.weight, 0);
  const preferredDenominator = preferredRequirements.reduce((total, item) => total + item.weight, 0);
  if (!requiredRequirements.length || denominator <= 0) {
    return {
      score: 0,
      scoreSource: SCORE_SOURCE,
      scoreLocked: true,
      scoreMeaning: SCORE_MEANING,
      configurationValid: false,
      configurationError: "岗位必备技能集合为空或权重无效",
      numerator: 0,
      denominator: 0,
      requiredScore: 0,
      preferredBonus: 0,
      requiredSkillCount: 0,
      preferredSkillCount: preferredRequirements.length,
      matchedSkills: [],
      missingSkills: [],
      missingPreferredSkills: preferredRequirements.map((item) => ({
        skill: item.skill,
        weight: item.weight,
        dimension: item.dimension,
        kind: "preferred",
        requirementEvidence: requirementSource(profile, item),
      })),
      dimensionCoverage: [],
    };
  }

  const matchedSkills: SkillEvidence[] = [];
  const missingRequirements: SkillRequirement[] = [];
  for (const item of validRequirements) {
    const located = locateEvidence(resumeText, item.aliases);
    if (located) {
      matchedSkills.push({
        skill: item.skill,
        weight: item.weight,
        dimension: item.dimension,
        kind: item.kind,
        matchedAlias: located.matchedAlias,
        indicator: 1,
        evidence: { snippet: located.snippet, line: located.line, field: located.field },
        requirementEvidence: requirementSource(profile, item),
      });
    } else {
      missingRequirements.push(item);
    }
  }

  const missingRequiredRequirements = missingRequirements.filter((item) => item.kind === "required");
  const missingPreferredRequirements = missingRequirements.filter((item) => item.kind === "preferred");
  const requirementIndex = new Map(requiredRequirements.map((item) => [item.skill, item]));
  missingRequiredRequirements.sort((a, b) => {
    if (transitivelyDependsOn(a, b.skill, requirementIndex)) return 1;
    if (transitivelyDependsOn(b, a.skill, requirementIndex)) return -1;
    const dimensionA = DIMENSION_ORDER.indexOf(a.dimension);
    const dimensionB = DIMENSION_ORDER.indexOf(b.dimension);
    const normalizedA = dimensionA < 0 ? DIMENSION_ORDER.length : dimensionA;
    const normalizedB = dimensionB < 0 ? DIMENSION_ORDER.length : dimensionB;
    return normalizedA - normalizedB
      || dependencyDepth(a, requirementIndex) - dependencyDepth(b, requirementIndex)
      || b.weight - a.weight
      || a.skill.localeCompare(b.skill, "zh-CN");
  });

  const missingSkills: SkillGap[] = missingRequiredRequirements.map((item, index) => ({
    skill: item.skill,
    weight: item.weight,
    dimension: item.dimension,
    kind: "required",
    prerequisites: [...item.prerequisites],
    learningOrder: index + 1,
    requirementEvidence: requirementSource(profile, item),
  }));
  const missingPreferredSkills = missingPreferredRequirements.map((item) => ({
    skill: item.skill,
    weight: item.weight,
    dimension: item.dimension,
    kind: "preferred" as const,
    requirementEvidence: requirementSource(profile, item),
  }));
  const numerator = matchedSkills
    .filter((item) => item.kind === "required")
    .reduce((total, item) => total + item.weight, 0);
  const preferredNumerator = matchedSkills
    .filter((item) => item.kind === "preferred")
    .reduce((total, item) => total + item.weight, 0);
  const dimensions = [...new Set(validRequirements.map((item) => item.dimension))];
  const dimensionCoverage = dimensions.map((dimension) => {
    const totalWeight = validRequirements.filter((item) => item.dimension === dimension).reduce((total, item) => total + item.weight, 0);
    const matchedWeight = matchedSkills.filter((item) => item.dimension === dimension).reduce((total, item) => total + item.weight, 0);
    return { dimension, score: Math.round(100 * matchedWeight / totalWeight), matchedWeight, totalWeight };
  });
  const requiredMaximum = preferredDenominator > 0 ? REQUIRED_SCORE_MAX_WITH_PREFERRED : REQUIRED_SCORE_MAX_WITHOUT_PREFERRED;
  const requiredScore = Math.round(requiredMaximum * numerator / denominator);
  const preferredBonus = preferredDenominator > 0 ? Math.round(PREFERRED_BONUS_MAX * preferredNumerator / preferredDenominator) : 0;
  return {
    score: Math.min(PUBLISHED_SCORE_CEILING, requiredScore + preferredBonus),
    scoreSource: SCORE_SOURCE,
    scoreLocked: true,
    scoreMeaning: SCORE_MEANING,
    configurationValid: true,
    configurationError: null,
    numerator,
    denominator,
    requiredScore,
    preferredBonus,
    requiredSkillCount: requiredRequirements.length,
    preferredSkillCount: preferredRequirements.length,
    matchedSkills,
    missingSkills,
    missingPreferredSkills,
    dimensionCoverage,
  };
}

export function matchLevelForScore(score: number, configurationValid = true): string {
  if (!configurationValid) return "配置异常";
  if (score >= 90) return "卓越匹配";
  if (score >= 75) return "优秀匹配";
  if (score >= 60) return "良好匹配";
  if (score >= 40) return "待观察";
  return "差距较大";
}

const RADAR_FIELD_DIMENSIONS = {
  technical: ["编程语言", "算法能力", "云原生", "架构能力", "数据能力"],
  experience: ["工程实践"],
  collaboration: ["协作管理"],
  education: ["基础能力"],
  softSkills: ["产品能力", "设计能力", "质量安全"],
} as const;

export type RadarAxis = { label: string; score: number };

type CoverageRadarInput = {
  configurationValid?: boolean;
  score?: number;
  dimensionCoverage?: Array<{ dimension: string; score: number; matchedWeight?: number; totalWeight?: number }>;
  matchedSkills?: Array<{ skill: string; kind?: string }>;
  missingSkills?: Array<{ skill: string }>;
  missingPreferredSkills?: Array<{ skill: string }>;
};

function clampRadarScore(value: number): number {
  return Math.max(0, Math.min(100, Math.round(Number(value) || 0)));
}

export function groupedDimensionScore(coverage: CoverageRadarInput | null | undefined, dimensionNames: string[]): number | null {
  const hits = (coverage?.dimensionCoverage || []).filter((item) => dimensionNames.includes(item.dimension) && (item.totalWeight ?? 1) > 0);
  if (!hits.length) return null;
  const totalWeight = hits.reduce((sum, item) => sum + (item.totalWeight ?? 1), 0);
  const matchedWeight = hits.reduce((sum, item) => sum + (item.matchedWeight ?? (item.score / 100) * (item.totalWeight ?? 1)), 0);
  return totalWeight ? clampRadarScore(100 * matchedWeight / totalWeight) : null;
}

export function radarFieldsFromCoverage(
  coverage: CoverageRadarInput,
  lockedScore: number,
) {
  const pick = (key: keyof typeof RADAR_FIELD_DIMENSIONS) => groupedDimensionScore(coverage, [...RADAR_FIELD_DIMENSIONS[key]]);
  const fallback = clampRadarScore(lockedScore);
  return {
    technical: pick("technical") ?? fallback,
    experience: pick("experience") ?? fallback,
    collaboration: pick("collaboration") ?? fallback,
    education: pick("education") ?? fallback,
    softSkills: pick("softSkills") ?? fallback,
  };
}

export const UNIFIED_RADAR_LABELS = ["技术能力", "项目经验", "团队协作", "教育背景", "软技能"] as const;

/** Same 0–100 pentagon for every candidate: job coverage mapped onto five fixed axes. */
export function unifiedRadarValues(
  coverage: CoverageRadarInput | null | undefined,
  score: number,
): number[] {
  const fallback = clampRadarScore(score);
  if (!coverage || coverage.configurationValid === false) {
    return [fallback, fallback, fallback, fallback, fallback];
  }
  const fields = radarFieldsFromCoverage(coverage, fallback);
  return [fields.technical, fields.experience, fields.collaboration, fields.education, fields.softSkills];
}

/** Plot job capability coverage. Binary skill 100/0 inflates a mid score into a full pentagon. */
export function radarAxesFromCoverage(
  coverage: CoverageRadarInput | null | undefined,
  fallback: RadarAxis[] = [],
): RadarAxis[] {
  if (!coverage || coverage.configurationValid === false) return fallback;
  const dims = (coverage.dimensionCoverage || []).filter((item) => (item.totalWeight ?? 1) > 0);
  if (dims.length) {
    return dims.map((item) => ({ label: item.dimension, score: clampRadarScore(item.score) }));
  }
  return fallback;
}

export function lockAssessmentToCoverage(modelValue: Record<string, any> | null | undefined, coverage: MatchCoverageResult) {
  const matchedNames = coverage.matchedSkills.filter((item) => item.kind === "required").map((item) => item.skill);
  const preferredNames = coverage.matchedSkills.filter((item) => item.kind === "preferred").map((item) => item.skill);
  const missingNames = coverage.missingSkills.map((item) => item.skill);
  const highlights = coverage.matchedSkills.slice(0, 5).map((item) => `${item.kind === "preferred" ? "加分项" : "必备项"} ${item.skill}：${item.evidence.snippet}`);
  const recommendation = !coverage.configurationValid
    ? `目标岗位配置异常：${coverage.configurationError}，需先补充必备技能和权重后再评估。`
    : missingNames.length
      ? `当前命中 ${matchedNames.length}/${coverage.requiredSkillCount} 项必备技能；建议优先补充 ${missingNames.slice(0, 3).join("、")} 的可定位经历证据。${preferredNames.length ? ` 已命中加分项：${preferredNames.join("、")}。` : ""}`
      : `当前必备技能均存在可定位简历证据${preferredNames.length ? `，并命中加分项：${preferredNames.join("、")}` : ""}；词表覆盖上限 ${PUBLISHED_SCORE_CEILING} 分，仍需结合项目深度和面试复核，不能视为录用结论。`;
  const lockedScore = coverage.score;
  return {
    ...(modelValue || {}),
    score: lockedScore,
    matchLevel: matchLevelForScore(lockedScore, coverage.configurationValid),
    skillGaps: missingNames.slice(0, 5),
    highlights: highlights.length ? highlights : [coverage.configurationError || "未定位到必备技能证据"],
    recommendation,
    matching: coverage,
    scoreSource: coverage.scoreSource,
    scoreLocked: true,
    radar: radarFieldsFromCoverage(coverage, lockedScore),
    experienceMatch: {
      relevance: lockedScore,
      alignment: lockedScore,
    },
  };
}
