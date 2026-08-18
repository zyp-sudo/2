import type { RoleRequirementSet } from "./match-engine.ts";

export type KeywordBaselineResult = {
  score: number;
  requiredScore: number;
  preferredBonus: number;
  matched: string[];
  preferredMatched: string[];
  missing: string[];
  method: "naive_case_insensitive_substring";
  limitations: string[];
};

/**
 * Deliberately simple comparison baseline: lowercase substring overlap over the
 * whole resume. It does not understand evidence fields, word boundaries,
 * negation, learning intent, prerequisites, time or source provenance.
 */
export function evaluateNaiveKeywordCoverage(profile: RoleRequirementSet, resumeText: string): KeywordBaselineResult {
  const text = String(resumeText || "").toLowerCase();
  const required = profile.requirements.filter((item) => item.kind !== "preferred");
  const preferred = profile.requirements.filter((item) => item.kind === "preferred");
  const hit = (aliases: string[]) => aliases.some((alias) => text.includes(String(alias).toLowerCase()));
  const matchedItems = required.filter((item) => hit(item.aliases));
  const preferredItems = preferred.filter((item) => hit(item.aliases));
  const denominator = required.reduce((sum, item) => sum + item.weight, 0);
  const numerator = matchedItems.reduce((sum, item) => sum + item.weight, 0);
  const requiredScore = denominator > 0 ? Math.round((numerator / denominator) * 90) : 0;
  const preferredWeight = preferred.reduce((sum, item) => sum + item.weight, 0);
  const preferredMatchedWeight = preferredItems.reduce((sum, item) => sum + item.weight, 0);
  const preferredBonus = preferredWeight > 0 ? Math.round((preferredMatchedWeight / preferredWeight) * 10) : 0;
  return {
    score: Math.min(100, requiredScore + preferredBonus),
    requiredScore,
    preferredBonus,
    matched: matchedItems.map((item) => item.skill),
    preferredMatched: preferredItems.map((item) => item.skill),
    missing: required.filter((item) => !matchedItems.includes(item)).map((item) => item.skill),
    method: "naive_case_insensitive_substring",
    limitations: ["无词边界", "不识别否定或学习意向", "不区分简历字段", "不保留原文证据位置", "不表达能力维度、依赖、时间或来源"],
  };
}

