import assert from "node:assert/strict";
import test from "node:test";

import {
  evaluateRequiredSkillCoverage,
  lockAssessmentToCoverage,
  roleRequirementsFor,
  type RoleRequirementSet,
} from "../match-engine.ts";


test("computes the rounded weighted required-skill coverage score", () => {
  const profile: RoleRequirementSet = {
    jobId: "test",
    jobTitle: "测试岗位",
    requirements: [
      { skill: "Python", aliases: ["Python"], weight: 2, dimension: "编程语言", prerequisites: [], sourceRequirement: "必须掌握 Python" },
      { skill: "SQL", aliases: ["SQL"], weight: 1, dimension: "数据能力", prerequisites: [], sourceRequirement: "必须掌握 SQL" },
    ],
  };
  const result = evaluateRequiredSkillCoverage(profile, "核心技能：Python\n项目经历：使用 Python 构建服务");
  assert.equal(result.score, 67);
  assert.equal(result.numerator, 2);
  assert.equal(result.denominator, 3);
  assert.deepEqual(result.missingSkills.map((item) => item.skill), ["SQL"]);
});


test("returns zero and a configuration error for an empty required set", () => {
  const result = evaluateRequiredSkillCoverage({ jobId: "custom", jobTitle: "自定义岗位", requirements: [] }, "技能：Python");
  assert.equal(result.score, 0);
  assert.equal(result.configurationValid, false);
  assert.match(result.configurationError || "", /必备技能集合为空/);
});


test("normalizes aliases but does not match Go inside Google", () => {
  const profile = roleRequirementsFor("golang", "Go 后端工程师");
  const falsePositive = evaluateRequiredSkillCoverage(profile, "项目经历：负责 Google Cloud 平台维护");
  assert.ok(falsePositive.missingSkills.some((item) => item.skill === "Go"));
  const aliasMatch = evaluateRequiredSkillCoverage(profile, "核心技能：Golang、gRPC、Redis");
  const go = aliasMatch.matchedSkills.find((item) => item.skill === "Go");
  assert.equal(go?.matchedAlias, "Golang");
  assert.equal(go?.evidence.field, "核心技能");
});


test("attaches resume evidence and source-job evidence to every hit", () => {
  const result = evaluateRequiredSkillCoverage(roleRequirementsFor("frontend", "资深前端工程师"), "核心技能：React、TypeScript\n项目经历：建设 Vite 组件库");
  assert.ok(result.matchedSkills.length >= 3);
  for (const item of result.matchedSkills) {
    assert.ok(item.evidence.snippet);
    assert.ok(item.evidence.line > 0);
    assert.equal(item.requirementEvidence.relation, "REQUIRES_SKILL");
    assert.equal(item.requirementEvidence.relationLabel, "岗位需要技能（REQUIRES_SKILL）");
    assert.equal(item.requirementEvidence.sourceJobId, "frontend");
  }
});


test("orders missing prerequisites before dependent skills", () => {
  const result = evaluateRequiredSkillCoverage(roleRequirementsFor("backend", "高级后端工程师"), "教育经历：计算机本科");
  const order = result.missingSkills.map((item) => item.skill);
  assert.ok(order.indexOf("Java 或 Go") < order.indexOf("分布式系统"));
  assert.ok(order.indexOf("分布式系统") < order.indexOf("系统架构"));
  assert.ok(order.indexOf("系统架构") < order.indexOf("性能优化"));
});


test("locks the deterministic score and gaps against model output", () => {
  const coverage = evaluateRequiredSkillCoverage(roleRequirementsFor("java", "Java 开发工程师"), "核心技能：Java、Spring Boot");
  const locked = lockAssessmentToCoverage({ score: 99, skillGaps: ["模型虚构缺口"], highlights: ["模型虚构经历"] }, coverage);
  assert.equal(locked.score, coverage.score);
  assert.equal(locked.scoreLocked, true);
  assert.deepEqual(locked.skillGaps, coverage.missingSkills.slice(0, 5).map((item) => item.skill));
  assert.ok(!locked.highlights.some((item: string) => item.includes("模型虚构")));
});


test("separates required coverage from a capped preferred-skill bonus", () => {
  const profile: RoleRequirementSet = {
    jobId: "preferred-test",
    jobTitle: "带加分项岗位",
    requirements: [
      { skill: "Python", aliases: ["Python"], weight: 1, dimension: "编程语言", kind: "required", prerequisites: [], sourceRequirement: "必须掌握 Python" },
      { skill: "Docker", aliases: ["Docker"], weight: 1, dimension: "工程实践", kind: "preferred", prerequisites: [], sourceRequirement: "加分项：Docker" },
    ],
  };
  const requiredOnly = evaluateRequiredSkillCoverage(profile, "核心技能：Python");
  const withPreferred = evaluateRequiredSkillCoverage(profile, "核心技能：Python、Docker");
  assert.equal(requiredOnly.requiredScore, 90);
  assert.equal(requiredOnly.preferredBonus, 0);
  assert.equal(requiredOnly.score, 90);
  assert.equal(withPreferred.preferredBonus, 10);
  assert.equal(withPreferred.score, 100);
  assert.deepEqual(requiredOnly.missingSkills, []);
  assert.deepEqual(requiredOnly.missingPreferredSkills.map((item) => item.skill), ["Docker"]);
});


test("rejects negated, planned and target-role mentions as skill evidence", () => {
  const profile: RoleRequirementSet = {
    jobId: "hard-negative",
    jobTitle: "后端工程师",
    requirements: [
      { skill: "Kubernetes", aliases: ["Kubernetes", "K8s"], weight: 1, dimension: "云原生", prerequisites: [], sourceRequirement: "必须掌握 Kubernetes" },
    ],
  };
  for (const text of [
    "工作经历：未使用过 Kubernetes",
    "个人总结：计划学习 Kubernetes",
    "目标岗位：Kubernetes 工程师",
    "Experience: no experience with Kubernetes",
  ]) {
    assert.equal(evaluateRequiredSkillCoverage(profile, text).score, 0, text);
  }
  assert.equal(evaluateRequiredSkillCoverage(profile, "项目经历：使用 Kubernetes 部署生产服务").score, 100);
});
