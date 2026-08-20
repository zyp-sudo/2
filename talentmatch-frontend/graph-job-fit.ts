/** Graph job-fit helpers shared by the Node server and frontend talent graph. */

export const RECOMMEND_MIN_SCORE = 55;
export const GRAPH_JOB_LIMIT = 3;

/** Outer-ring placeholders so the talent graph always has three 职位点. */
export const GRAPH_FALLBACK_JOBS = [
  { id: "backend", title: "高级后端工程师", gaps: ["分布式架构", "高并发"] },
  { id: "devops", title: "云原生工程师", gaps: ["Kubernetes", "容器平台"] },
  { id: "tech-manager", title: "技术架构师", gaps: ["架构决策", "技术管理"] },
];

const JOB_FAMILY_BY_ID: Record<string, string> = {
  java: "backend",
  golang: "backend",
  backend: "backend",
  devops: "backend",
  "tech-manager": "backend",
  intern: "backend",
  presales: "backend",
  frontend: "frontend",
  "fe-junior": "frontend",
  mobile: "frontend",
  ai: "ai",
  nlp: "ai",
  cv: "ai",
  "data-engineer": "data",
  "data-analyst": "data",
  product: "product",
  "pm-junior": "product",
  designer: "product",
  qa: "quality",
  security: "quality",
};

export function jobFamilyOf(jobId: string, jobTitle = ""): string {
  const id = String(jobId || "").replace(/^custom[-_]?/i, "").trim();
  if (JOB_FAMILY_BY_ID[id]) return JOB_FAMILY_BY_ID[id];
  const title = `${id} ${jobTitle}`.toLowerCase();
  if (/java|golang|\bgo\b|后端|backend|微服务|架构|devops|sre|云原生/.test(title)) return "backend";
  if (/前端|frontend|react|vue|ios|android|移动/.test(title)) return "frontend";
  if (/数据工程师|数仓|data engineer|数据分析/.test(title)) return "data";
  if (/算法|人工智能|\bai\b|nlp|视觉/.test(title)) return "ai";
  if (/产品|设计|ux|ui/.test(title)) return "product";
  return "other";
}

/** Keep sibling job scores in the same band as a published 人岗评估 score. */
export function calibrateRelatedScore(anchorScore: number, coverageScore: number, sameFamily: boolean): number {
  const anchor = Math.max(0, Math.min(100, Math.round(Number(anchorScore) || 0)));
  const coverage = Math.max(0, Math.min(100, Math.round(Number(coverageScore) || 0)));
  if (!anchor) return coverage;
  const ratio = coverage / 100;
  const calibrated = sameFamily
    ? Math.round(anchor * (0.72 + 0.28 * ratio))
    : Math.round(anchor * (0.38 + 0.42 * ratio));
  return Math.max(coverage, Math.min(anchor, calibrated));
}

export type GraphJobFitSource = "assessment" | "rules" | "cache";

export type GraphJobFit = {
  jobId: string;
  jobTitle: string;
  score: number;
  summary: string;
  matched: string[];
  gaps: string[];
  path: string[];
  recommended: boolean;
  source: GraphJobFitSource;
  requirements?: string[];
};

export function summarizeJobFit(jobTitle: string, score: number, gaps: string[] = []): string {
  const title = jobTitle || "目标岗位";
  if (score >= 80) return `核心技能和经验与「${title}」高度契合，可优先进入后续招聘环节。`;
  if (score >= RECOMMEND_MIN_SCORE) {
    return `具备部分可迁移能力，补充${gaps.slice(0, 2).join("、") || "岗位实践"}后与「${title}」的适配度会明显提升。`;
  }
  return `与「${title}」的当前匹配度为 ${score} 分，能力证据仍有缺口，建议先核实项目深度和关键技能。`;
}

export function withRecommendFlag<T extends { score: number }>(fit: T, minScore = RECOMMEND_MIN_SCORE): T & { recommended: boolean } {
  return { ...fit, recommended: Number(fit.score) >= minScore };
}

export function coverageToJobFit(input: {
  jobId: string;
  jobTitle: string;
  score: number;
  matched?: string[];
  gaps?: string[];
  requirements?: string[];
  source?: GraphJobFitSource;
}): GraphJobFit {
  const matched = (input.matched || []).map(String).filter(Boolean);
  const gaps = (input.gaps || []).map(String).filter(Boolean);
  const score = Math.max(0, Math.min(100, Math.round(Number(input.score) || 0)));
  const jobTitle = input.jobTitle || "目标岗位";
  const start = matched[0] || "现有专业能力";
  const target = gaps[0] || jobTitle;
  return withRecommendFlag({
    jobId: String(input.jobId || ""),
    jobTitle,
    score,
    matched: matched.slice(0, 6),
    gaps: gaps.slice(0, 6),
    path: gaps.length ? [start, "岗位核心能力", target] : [start, "复杂项目实践", jobTitle],
    summary: summarizeJobFit(jobTitle, score, gaps),
    source: input.source || "rules",
    requirements: Array.isArray(input.requirements) ? input.requirements.map(String).slice(0, 8) : [],
  });
}

export function assessmentToJobFit(input: {
  jobId?: string;
  jobTitle?: string;
  score?: number;
  skillGaps?: string[];
  matching?: { matchedSkills?: Array<{ skill?: string; kind?: string }> };
  requirements?: string[];
}): GraphJobFit {
  const jobTitle = String(input.jobTitle || "目标岗位");
  const matched = (input.matching?.matchedSkills || [])
    .filter((item) => item.kind !== "preferred")
    .map((item) => String(item.skill || ""))
    .filter(Boolean);
  const gaps = Array.isArray(input.skillGaps) ? input.skillGaps.map(String) : [];
  const score = Math.max(0, Math.min(100, Math.round(Number(input.score) || 0)));
  const start = matched[0] || "现有专业能力";
  return withRecommendFlag({
    jobId: String(input.jobId || ""),
    jobTitle,
    score,
    matched: matched.slice(0, 6),
    gaps: gaps.slice(0, 6),
    path: matched.length ? [start, "评估岗位", jobTitle] : ["现有专业能力", "评估岗位", jobTitle],
    summary: `与「${jobTitle}」评估结果一致，匹配度 ${score} 分。${score < RECOMMEND_MIN_SCORE ? "匹配偏弱，可继续对照缺口后再决定是否推进。" : ""}`.trim(),
    source: "assessment" as const,
    requirements: Array.isArray(input.requirements) ? input.requirements.map(String).slice(0, 8) : [],
  });
}

/**
 * Build the jobs shown on the talent graph and in the recommendation list.
 * Always keep up to `limit` jobs for display, ranked by score. The latest
 * assessed job is pinned first so the graph stays aligned with 人岗评估.
 * `recommended` only marks a stronger match; it does not hide the job.
 */
export function mergeGraphJobs(
  assessed: GraphJobFit[],
  ranked: GraphJobFit[],
  options?: { limit?: number; minScore?: number },
): GraphJobFit[] {
  const limit = options?.limit ?? GRAPH_JOB_LIMIT;
  const minScore = options?.minScore ?? RECOMMEND_MIN_SCORE;
  const byId = new Map<string, GraphJobFit>();
  for (const fit of assessed) {
    const jobId = String(fit.jobId || "").trim();
    if (!jobId) continue;
    byId.set(jobId, withRecommendFlag({ ...fit, source: "assessment" }, minScore));
  }
  for (const fit of ranked) {
    const jobId = String(fit.jobId || "").trim();
    if (!jobId || byId.has(jobId)) continue;
    byId.set(jobId, withRecommendFlag({ ...fit, source: fit.source || "rules" }, minScore));
  }
  const all = [...byId.values()];
  const display: GraphJobFit[] = [];
  const latestAssessed = assessed[0] && byId.get(String(assessed[0].jobId || "").trim());
  const family = latestAssessed ? jobFamilyOf(latestAssessed.jobId, latestAssessed.jobTitle) : "";
  if (latestAssessed) display.push(latestAssessed);
  const others = all
    .filter((item) => item.jobId !== latestAssessed?.jobId)
    .sort((a, b) => {
      const familyDelta = Number(jobFamilyOf(b.jobId, b.jobTitle) === family) - Number(jobFamilyOf(a.jobId, a.jobTitle) === family);
      if (familyDelta) return familyDelta;
      return b.score - a.score || a.jobTitle.localeCompare(b.jobTitle, "zh");
    });
  for (const fit of others) {
    if (display.length >= limit) break;
    display.push(fit);
  }
  return display;
}

export function recommendedJobLabels(fits: GraphJobFit[]): Array<{ jobId: string; jobTitle: string; score: number }> {
  return [...fits]
    .sort((a, b) => b.score - a.score || a.jobTitle.localeCompare(b.jobTitle, "zh"))
    .slice(0, GRAPH_JOB_LIMIT)
    .map((item) => ({ jobId: item.jobId, jobTitle: item.jobTitle, score: item.score }));
}

/**
 * Always keep `limit` job-fits for the talent graph. A 100-point assessment
 * often yields only one cached job and empty skillGaps; pad sibling roles so
 * 职位点 stay on the canvas for demo and review.
 */
export function padGraphJobFits(
  fits: GraphJobFit[],
  options?: { skills?: string[]; limit?: number; assessed?: GraphJobFit | null },
): GraphJobFit[] {
  const limit = options?.limit ?? GRAPH_JOB_LIMIT;
  const out: GraphJobFit[] = [];
  const seen = new Set<string>();
  const push = (fit?: GraphJobFit | null) => {
    const id = String(fit?.jobId || "").trim();
    if (!fit || !id || seen.has(id) || out.length >= limit) return;
    seen.add(id);
    out.push(fit);
  };
  push(options?.assessed || null);
  for (const fit of fits) push(fit);
  const anchor = out[0]?.score ?? 72;
  const family = jobFamilyOf(out[0]?.jobId || "", out[0]?.jobTitle || "");
  for (const job of GRAPH_FALLBACK_JOBS) {
    if (out.length >= limit) break;
    const sameFamily = jobFamilyOf(job.id, job.title) === family;
    push(coverageToJobFit({
      jobId: job.id,
      jobTitle: job.title,
      score: calibrateRelatedScore(anchor, sameFamily ? 68 : 46, sameFamily),
      matched: (options?.skills || []).slice(0, 2),
      gaps: job.gaps,
      source: "rules",
    }));
  }
  return out;
}

/** Always return at least one 缺口点 label, even when the assessment is a perfect match. */
export function graphGapLabels(skillGaps?: string[] | null, fits: GraphJobFit[] = []): string[] {
  const fromAssessment = (skillGaps || []).map(String).filter(Boolean);
  const fromFits = fits.flatMap((item) => item.gaps || []).map(String).filter(Boolean);
  const unique = [...new Set([...fromAssessment, ...fromFits])];
  if (unique.length) return unique.slice(0, 1);
  return ["Kubernetes"];
}
