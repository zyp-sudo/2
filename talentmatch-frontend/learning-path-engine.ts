export type LearningGap = {
  skill: string;
  weight: number;
  dimension: string;
  prerequisites: string[];
  learningOrder?: number;
  sourceRequirement?: string;
};

export type LearningTask = {
  id?: string;
  phase: string;
  stageType: "foundation" | "practice" | "validation";
  title: string;
  description: string;
  metric: string;
  owner: string;
  dueDay: number;
  status: "pending" | "in_progress" | "completed";
  completedAt: string | null;
  gapSkill: string;
  dimension: string;
  sourceRequirement?: string;
};

export type LearningOutcomeReview = {
  scoreBefore: number;
  scoreAfter: number;
  scoreDelta: number;
  targetScore: number;
  status: "met_target" | "improved" | "no_change" | "declined";
  evidence: string[];
  assessor: string;
  observedAt: string;
  sourceAssessmentId?: string | null;
};

export type LearningResource = {
  id: string;
  title: string;
  url: string;
  summary: string;
  provider: string;
  type: string;
  durationMinutes?: number;
  updatedAt?: string;
  matchedSkill: string;
};

const DIMENSION_ORDER = ["基础能力", "编程语言", "数据能力", "工程实践", "云原生", "算法能力", "架构能力", "产品能力", "设计能力", "质量安全", "协作管理"];

const CURATED_RESOURCES: Array<Omit<LearningResource, "matchedSkill"> & { keywords: string[] }> = [
  { id: "python-tutorial", title: "Python 官方教程", url: "https://docs.python.org/zh-cn/3/tutorial/", summary: "Python 语法、数据结构、模块与工程基础。", provider: "Python", type: "official_tutorial", keywords: ["Python", "岗位实践", "工程实践"] },
  { id: "java-learn", title: "Java 学习资源", url: "https://dev.java/learn/", summary: "Java 官方入门、语言特性与开发实践。", provider: "Java", type: "official_learning", keywords: ["Java", "JVM", "岗位实践", "工程实践", "开发工程师"] },
  { id: "kubernetes-basics", title: "Kubernetes 基础教程", url: "https://kubernetes.io/zh-cn/docs/tutorials/kubernetes-basics/", summary: "部署、扩缩容、更新与调试容器化应用。", provider: "Kubernetes", type: "official_tutorial", keywords: ["Kubernetes", "K8s", "云原生", "容器编排"] },
  { id: "docker-get-started", title: "Docker Get Started", url: "https://docs.docker.com/get-started/", summary: "容器、镜像、Compose 与应用部署基础。", provider: "Docker", type: "official_tutorial", keywords: ["Docker", "容器化", "岗位实践"] },
  { id: "react-learn", title: "React 官方学习课程", url: "https://react.dev/learn", summary: "组件、状态、事件与应用状态管理。", provider: "React", type: "official_learning", keywords: ["React", "前端"] },
  { id: "typescript-handbook", title: "TypeScript Handbook", url: "https://www.typescriptlang.org/docs/handbook/intro.html", summary: "TypeScript 类型系统及工程使用方法。", provider: "TypeScript", type: "official_handbook", keywords: ["TypeScript", "TS"] },
  { id: "postgresql-tutorial", title: "PostgreSQL Tutorial", url: "https://www.postgresql.org/docs/current/tutorial.html", summary: "关系数据库与 SQL 基础。", provider: "PostgreSQL", type: "official_tutorial", keywords: ["SQL", "PostgreSQL", "数据库"] },
  { id: "pytorch-tutorials", title: "PyTorch Tutorials", url: "https://pytorch.org/tutorials/", summary: "模型训练、数据加载、部署与性能实践。", provider: "PyTorch", type: "official_tutorial", keywords: ["PyTorch", "深度学习", "模型训练"] },
  { id: "git-book", title: "Pro Git", url: "https://git-scm.com/book/zh/v2", summary: "Git 基础、分支、协作与内部原理。", provider: "Git", type: "official_book", keywords: ["Git", "版本控制", "协作与沟通", "协作"] },
  { id: "eng-practices", title: "Google Engineering Practices", url: "https://google.github.io/eng-practices/", summary: "代码评审、设计文档与工程协作规范，覆盖岗位实践与业务理解。", provider: "Google", type: "official_guide", keywords: ["岗位实践", "业务理解", "工程实践", "代码评审"] },
];

function normalize(value: string): string {
  return String(value || "").trim().toLowerCase();
}

export function orderLearningGaps(gaps: LearningGap[]): LearningGap[] {
  const unique = new Map<string, LearningGap>();
  for (const gap of gaps) {
    const skill = String(gap.skill || "").trim();
    if (!skill || unique.has(skill)) continue;
    unique.set(skill, {
      ...gap,
      skill,
      weight: Number.isFinite(Number(gap.weight)) ? Number(gap.weight) : 1,
      dimension: String(gap.dimension || "基础能力"),
      prerequisites: Array.isArray(gap.prerequisites) ? gap.prerequisites.map(String) : [],
    });
  }
  const items = [...unique.values()];
  const depthMemo = new Map<string, number>();
  const depth = (item: LearningGap, visiting = new Set<string>()): number => {
    if (depthMemo.has(item.skill)) return depthMemo.get(item.skill)!;
    if (visiting.has(item.skill)) return 0;
    const next = new Set(visiting).add(item.skill);
    const value = item.prerequisites.length
      ? 1 + Math.max(0, ...item.prerequisites.map((name) => unique.has(name) ? depth(unique.get(name)!, next) : 0))
      : 0;
    depthMemo.set(item.skill, value);
    return value;
  };
  return items.sort((left, right) => {
    const leftBlocks = items.filter((item) => item.prerequisites.includes(left.skill)).length;
    const rightBlocks = items.filter((item) => item.prerequisites.includes(right.skill)).length;
    const leftDimension = DIMENSION_ORDER.indexOf(left.dimension);
    const rightDimension = DIMENSION_ORDER.indexOf(right.dimension);
    return depth(left) - depth(right)
      || rightBlocks - leftBlocks
      || (leftDimension < 0 ? DIMENSION_ORDER.length : leftDimension) - (rightDimension < 0 ? DIMENSION_ORDER.length : rightDimension)
      || right.weight - left.weight
      || left.skill.localeCompare(right.skill, "zh-CN");
  });
}

export function generateLearningTasks(gaps: LearningGap[], targetJob: string, owner: string, durationDays: number): LearningTask[] {
  const ordered = orderLearningGaps(gaps);
  const fallback: LearningGap[] = ordered.length ? ordered : [{ skill: "岗位实践", weight: 1, dimension: "工程实践", prerequisites: [] }];
  const firstDue = Math.min(30, Math.max(10, Math.round(durationDays / 3)));
  const secondDue = Math.min(durationDays - 1, Math.max(firstDue + 1, Math.round(durationDays * 2 / 3)));
  const stages: Array<{ dueDay: number; stageType: LearningTask["stageType"] }> = [
    { dueDay: firstDue, stageType: "foundation" },
    { dueDay: secondDue, stageType: "practice" },
    { dueDay: durationDays, stageType: "validation" },
  ];
  return stages.map((stage, index) => {
    const gap = fallback[Math.min(index, fallback.length - 1)];
    if (stage.stageType === "foundation") {
      return {
        phase: `${stage.dueDay} 天`, stageType: stage.stageType, title: `补足 ${gap.skill} 阻塞性基础`,
        description: `先完成 ${gap.skill} 的概念、工具和前置能力学习，确认达到 ${targetJob} 的基础要求。`,
        metric: `完成基线测验并提交 ${gap.skill} 学习证据`, owner, dueDay: stage.dueDay, status: "pending", completedAt: null,
        gapSkill: gap.skill, dimension: gap.dimension, sourceRequirement: gap.sourceRequirement,
      };
    }
    if (stage.stageType === "practice") {
      return {
        phase: `${stage.dueDay} 天`, stageType: stage.stageType, title: `在工程任务中验证 ${gap.skill}`,
        description: `围绕 ${targetJob} 安排可交付的工程任务，记录实现、测试和复盘证据。`,
        metric: "完成至少 1 项真实或可复现工程任务并通过负责人验收", owner, dueDay: stage.dueDay, status: "pending", completedAt: null,
        gapSkill: gap.skill, dimension: gap.dimension, sourceRequirement: gap.sourceRequirement,
      };
    }
    return {
      phase: `${stage.dueDay} 天`, stageType: stage.stageType, title: `完成 ${targetJob} 综合复评`,
      description: `汇总课程、项目和验收证据，使用同一评分版本重新评估并记录分数变化。`,
      metric: "提交成果证据并完成同版本复评，记录基线分、复评分和差值", owner, dueDay: stage.dueDay, status: "pending", completedAt: null,
      gapSkill: gap.skill, dimension: gap.dimension, sourceRequirement: gap.sourceRequirement,
    };
  });
}

export function evaluateLearningOutcome(input: {
  scoreBefore: number;
  scoreAfter: number;
  targetScore: number;
  evidence: string[];
  assessor: string;
  observedAt?: string;
  sourceAssessmentId?: string | null;
}): LearningOutcomeReview {
  const scoreBefore = Number(input.scoreBefore);
  const scoreAfter = Number(input.scoreAfter);
  const targetScore = Number(input.targetScore);
  if (![scoreBefore, scoreAfter, targetScore].every((value) => Number.isFinite(value) && value >= 0 && value <= 100)) {
    throw new Error("复评分数必须位于 0 到 100 之间");
  }
  const evidence = [...new Set((input.evidence || []).map((item) => String(item).trim()).filter(Boolean))];
  if (!evidence.length) throw new Error("学习成效复评必须提交至少一条可核验证据");
  const scoreDelta = Math.round((scoreAfter - scoreBefore) * 100) / 100;
  const status: LearningOutcomeReview["status"] = scoreAfter >= targetScore
    ? "met_target"
    : scoreDelta > 0
      ? "improved"
      : scoreDelta === 0
        ? "no_change"
        : "declined";
  const observedTime = Date.parse(String(input.observedAt || new Date().toISOString()));
  if (!Number.isFinite(observedTime)) throw new Error("复评时间格式无效");
  return {
    scoreBefore, scoreAfter, scoreDelta, targetScore, status, evidence,
    assessor: String(input.assessor || "HR 负责人").trim() || "HR 负责人",
    observedAt: new Date(observedTime).toISOString(),
    sourceAssessmentId: input.sourceAssessmentId || null,
  };
}

function scoreResource(query: string, item: { title?: string; summary?: string; keywords?: string[] }): number {
  const terms = normalize(query).split(/[\s、，,/]+/).filter(Boolean);
  const haystack = normalize([item.title, item.summary, ...(item.keywords || [])].filter(Boolean).join(" "));
  return terms.reduce((score, term) => score + (haystack.includes(term) ? 1 : 0), 0);
}

export function searchCuratedLearningResources(query: string, limit = 6): LearningResource[] {
  return CURATED_RESOURCES
    .map((item) => ({ item, score: scoreResource(query, item) }))
    .filter((entry) => entry.score > 0)
    .sort((left, right) => right.score - left.score || left.item.title.localeCompare(right.item.title))
    .slice(0, limit)
    .map(({ item }) => {
      const { keywords: _keywords, ...resource } = item;
      return { ...resource, matchedSkill: query };
    });
}

export async function searchMicrosoftLearnResources(options: {
  query: string;
  token?: string;
  endpoint?: string;
  fetchImpl?: typeof fetch;
  limit?: number;
}) {
  const query = String(options.query || "").trim();
  const limit = Math.min(20, Math.max(1, Number(options.limit || 6)));
  const fallback = searchCuratedLearningResources(query, limit);
  if (!options.token) {
    return { mode: "curated_fallback" as const, provider: "curated_official_resources", fetchedAt: new Date().toISOString(), resources: fallback, warnings: ["microsoft_learn_token_not_configured"] };
  }
  const endpoint = options.endpoint || "https://learn.microsoft.com/api/v1/modules";
  const url = new URL(endpoint);
  url.searchParams.set("api-version", "2023-11-01-preview");
  url.searchParams.set("locale", "zh-cn");
  url.searchParams.set("maxpagesize", "100");
  try {
    const response = await (options.fetchImpl || fetch)(url, {
      headers: { Authorization: `Bearer ${options.token}`, Accept: "application/json" },
      signal: AbortSignal.timeout(8000),
    });
    if (!response.ok) throw new Error(`Microsoft Learn HTTP ${response.status}`);
    const payload: any = await response.json();
    const rows = Array.isArray(payload) ? payload : Array.isArray(payload.value) ? payload.value : Array.isArray(payload.items) ? payload.items : [];
    const resources: LearningResource[] = rows
      .map((item: any) => ({ item, score: scoreResource(query, item) }))
      .filter((entry: any) => entry.score > 0 && /^https:\/\//i.test(String(entry.item.url || "")))
      .sort((left: any, right: any) => right.score - left.score || String(left.item.title).localeCompare(String(right.item.title)))
      .slice(0, limit)
      .map(({ item }: any) => ({
        id: String(item.id), title: String(item.title), url: String(item.url), summary: String(item.summary || ""),
        provider: "Microsoft Learn", type: String(item.type || "module"), durationMinutes: Number(item.durationInMinutes || 0) || undefined,
        updatedAt: String(item.updatedAt || "") || undefined, matchedSkill: query,
      }));
    if (!resources.length) {
      return {
        mode: "curated_fallback" as const,
        provider: "microsoft_learn_curated",
        fetchedAt: new Date().toISOString(),
        resources: fallback,
        warnings: ["no_live_match_using_curated_fallback"],
      };
    }

    return {
      mode: "live" as const,
      provider: "microsoft_learn_platform_api",
      fetchedAt: new Date().toISOString(),
      resources,
      warnings: [],
    };
  } catch (error) {
    return { mode: "curated_fallback" as const, provider: "curated_official_resources", fetchedAt: new Date().toISOString(), resources: fallback, warnings: [String(error)] };
  }
}
