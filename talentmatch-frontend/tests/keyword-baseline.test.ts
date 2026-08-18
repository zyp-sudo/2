import assert from "node:assert/strict";
import test from "node:test";

import { evaluateNaiveKeywordCoverage } from "../keyword-baseline.ts";
import { evaluateRequiredSkillCoverage, roleRequirementsFor } from "../match-engine.ts";

test("documents substring false positives that the evidence-aware matcher rejects", () => {
  const profile = roleRequirementsFor("golang", "Go 后端工程师");
  const text = "项目经历：负责 Google Cloud 平台维护";
  assert.ok(evaluateNaiveKeywordCoverage(profile, text).matched.includes("Go"));
  assert.ok(evaluateRequiredSkillCoverage(profile, text).missingSkills.some((item) => item.skill === "Go"));
});

test("documents negation and learning-intent false positives", () => {
  const backend = roleRequirementsFor("backend", "高级后端工程师");
  const frontend = roleRequirementsFor("frontend", "资深前端工程师");
  assert.ok(evaluateNaiveKeywordCoverage(backend, "未使用过 Kubernetes").matched.includes("云原生"));
  assert.ok(evaluateRequiredSkillCoverage(backend, "未使用过 Kubernetes").missingSkills.some((item) => item.skill === "云原生"));
  assert.ok(evaluateNaiveKeywordCoverage(frontend, "计划学习 React，目前负责行政工作").matched.includes("React"));
  assert.ok(evaluateRequiredSkillCoverage(frontend, "计划学习 React，目前负责行政工作").missingSkills.some((item) => item.skill === "React"));
});

test("keeps the baseline protocol transparent and intentionally limited", () => {
  const result = evaluateNaiveKeywordCoverage(roleRequirementsFor("java", "Java 开发工程师"), "Springfield 客户资料");
  assert.equal(result.method, "naive_case_insensitive_substring");
  assert.ok(result.limitations.includes("无词边界"));
  assert.ok(result.limitations.includes("不保留原文证据位置"));
});

