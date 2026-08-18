import assert from "node:assert/strict";
import test from "node:test";

import {
  evaluateLearningOutcome,
  generateLearningTasks,
  orderLearningGaps,
  searchCuratedLearningResources,
  searchMicrosoftLearnResources,
} from "../learning-path-engine.ts";


test("orders blocking prerequisites before dependent capabilities", () => {
  const ordered = orderLearningGaps([
    { skill: "性能优化", weight: 1.2, dimension: "工程实践", prerequisites: ["系统架构"] },
    { skill: "系统架构", weight: 1.2, dimension: "架构能力", prerequisites: ["分布式系统"] },
    { skill: "分布式系统", weight: 1.4, dimension: "架构能力", prerequisites: ["Java 或 Go"] },
    { skill: "Java 或 Go", weight: 1.3, dimension: "编程语言", prerequisites: [] },
  ]).map((item) => item.skill);
  assert.ok(ordered.indexOf("Java 或 Go") < ordered.indexOf("分布式系统"));
  assert.ok(ordered.indexOf("分布式系统") < ordered.indexOf("系统架构"));
  assert.ok(ordered.indexOf("系统架构") < ordered.indexOf("性能优化"));
});


test("generates foundation, practice and validation stages with acceptance evidence", () => {
  const tasks = generateLearningTasks([
    { skill: "Kubernetes", weight: 1.4, dimension: "云原生", prerequisites: [] },
    { skill: "监控告警", weight: 1.2, dimension: "工程实践", prerequisites: ["Kubernetes"] },
  ], "DevOps 工程师", "导师", 90);
  assert.deepEqual(tasks.map((task) => task.stageType), ["foundation", "practice", "validation"]);
  assert.deepEqual(tasks.map((task) => task.dueDay), [30, 60, 90]);
  assert.ok(tasks.every((task) => task.metric.length > 8));
  assert.match(tasks[2].metric, /复评/);
});


test("requires evidence and classifies measured score changes", () => {
  assert.throws(() => evaluateLearningOutcome({ scoreBefore: 50, scoreAfter: 65, targetScore: 80, evidence: [], assessor: "HR" }), /证据/);
  const improved = evaluateLearningOutcome({ scoreBefore: 50, scoreAfter: 65, targetScore: 80, evidence: ["项目验收单 #12"], assessor: "HR" });
  assert.equal(improved.status, "improved");
  assert.equal(improved.scoreDelta, 15);
  const met = evaluateLearningOutcome({ scoreBefore: 65, scoreAfter: 82, targetScore: 80, evidence: ["同版本复评 #13"], assessor: "HR" });
  assert.equal(met.status, "met_target");
});


test("returns official curated fallback resources without live credentials", async () => {
  assert.ok(searchCuratedLearningResources("Kubernetes").some((item) => item.provider === "Kubernetes"));
  const result = await searchMicrosoftLearnResources({ query: "Python" });
  assert.equal(result.mode, "curated_fallback");
  assert.ok(result.resources.some((item) => item.provider === "Python"));
});


test("ranks live Microsoft Learn catalog responses when a token is configured", async () => {
  const fetchImpl = async () => new Response(JSON.stringify({ value: [
    { id: "learn.python", title: "Build Python applications", url: "https://learn.microsoft.com/training/modules/python/", summary: "Develop with Python", type: "module", durationInMinutes: 35, updatedAt: "2026-01-01" },
    { id: "learn.excel", title: "Use Excel", url: "https://learn.microsoft.com/training/modules/excel/", summary: "Analyze spreadsheets", type: "module" },
  ] }), { status: 200, headers: { "Content-Type": "application/json" } });
  const result = await searchMicrosoftLearnResources({ query: "Python", token: "test-token", fetchImpl: fetchImpl as typeof fetch });
  assert.equal(result.mode, "live");
  assert.deepEqual(result.resources.map((item) => item.id), ["learn.python"]);
});


test("labels an empty live result as curated fallback", async () => {
  const fetchImpl = async () => new Response(JSON.stringify({ value: [
    { id: "learn.excel", title: "Use Excel", url: "https://learn.microsoft.com/training/modules/excel/", summary: "Analyze spreadsheets", type: "module" },
  ] }), { status: 200, headers: { "Content-Type": "application/json" } });
  const result = await searchMicrosoftLearnResources({ query: "Kubernetes", token: "test-token", fetchImpl: fetchImpl as typeof fetch });
  assert.equal(result.mode, "curated_fallback");
  assert.ok(result.warnings.includes("no_live_match_using_curated_fallback"));
  assert.ok(result.resources.some((item) => item.provider === "Kubernetes"));
});
