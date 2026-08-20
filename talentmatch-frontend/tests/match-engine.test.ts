import assert from "node:assert/strict";
import test from "node:test";

import {
  evaluateRequiredSkillCoverage,
  lockAssessmentToCoverage,
  groupedDimensionScore,
  unifiedRadarValues,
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
  assert.equal(result.score, 59);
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


test("maps generic backend titles onto a skill dictionary instead of scoring zero", () => {
  const generic = roleRequirementsFor("custom-后端开发工程师", "后端开发工程师");
  assert.equal(generic.jobId, "backend");
  assert.ok(generic.requirements.length > 0);
  const javaBackend = roleRequirementsFor("custom-Java后端开发工程师", "Java后端开发工程师");
  assert.equal(javaBackend.jobId, "java");
  const unknown = roleRequirementsFor("custom-咖啡师", "咖啡师");
  assert.equal(unknown.requirements.length, 0);
  const javaCoverage = evaluateRequiredSkillCoverage(
    roleRequirementsFor("custom-Java后端开发工程师", "Java后端开发工程师"),
    "核心技能：Java、Spring Boot、MyBatis、MySQL、Redis、RabbitMQ\n项目经历：使用 Spring Boot 开发订单服务",
  );
  assert.equal(javaCoverage.configurationValid, true);
  assert.ok(javaCoverage.score > 0);
  assert.ok(javaCoverage.score <= 88);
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
  assert.equal(locked.radar.technical, groupedDimensionScore(coverage, ["编程语言", "算法能力", "云原生", "架构能力", "数据能力"]));
  assert.equal(locked.radar.experience, groupedDimensionScore(coverage, ["工程实践"]));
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
  assert.equal(requiredOnly.requiredScore, 80);
  assert.equal(requiredOnly.preferredBonus, 0);
  assert.equal(requiredOnly.score, 80);
  assert.equal(withPreferred.preferredBonus, 8);
  assert.equal(withPreferred.score, 88);
  assert.ok(withPreferred.score <= 88);
  assert.deepEqual(requiredOnly.missingSkills, []);
  assert.deepEqual(requiredOnly.missingPreferredSkills.map((item) => item.skill), ["Docker"]);
});


test("never publishes a perfect 100 from keyword coverage", () => {
  const profile: RoleRequirementSet = {
    jobId: "ceiling-test",
    jobTitle: "全覆盖岗位",
    requirements: [
      { skill: "Python", aliases: ["Python"], weight: 1, dimension: "编程语言", kind: "required", prerequisites: [], sourceRequirement: "必须掌握 Python" },
      { skill: "Docker", aliases: ["Docker"], weight: 1, dimension: "工程实践", kind: "preferred", prerequisites: [], sourceRequirement: "加分项：Docker" },
    ],
  };
  const result = evaluateRequiredSkillCoverage(profile, "核心技能：Python、Docker");
  assert.equal(result.score, 88);
  assert.ok(result.score < 100);
  assert.match(result.scoreMeaning, /上限 88/);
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
  assert.equal(evaluateRequiredSkillCoverage(profile, "项目经历：使用 Kubernetes 部署生产服务").score, 88);
});


test("unified radar uses the same 0-100 pentagon for every candidate", () => {
  const chen = unifiedRadarValues({
    configurationValid: true,
    score: 100,
    dimensionCoverage: [
      { dimension: "编程语言", score: 100, matchedWeight: 1, totalWeight: 1 },
      { dimension: "工程实践", score: 100, matchedWeight: 1, totalWeight: 1 },
      { dimension: "数据能力", score: 100, matchedWeight: 1, totalWeight: 1 },
      { dimension: "架构能力", score: 100, matchedWeight: 1, totalWeight: 1 },
    ],
  }, 100);
  const lin = unifiedRadarValues({
    configurationValid: true,
    score: 66,
    dimensionCoverage: [
      { dimension: "编程语言", score: 73, matchedWeight: 3.7, totalWeight: 4.8 },
      { dimension: "质量安全", score: 0, matchedWeight: 0, totalWeight: 1 },
    ],
  }, 66);
  assert.equal(chen.length, 5);
  assert.equal(lin.length, 5);
  assert.deepEqual(chen, [100, 100, 100, 100, 100]);
  assert.ok(lin[0] >= 70 && lin[0] < 85);
  assert.equal(lin[4], 0);
  assert.ok(chen.reduce((sum, item) => sum + item, 0) > lin.reduce((sum, item) => sum + item, 0));
  const leftoverLin = [66, 66, 66, 80, 66];
  const leftoverChen = [43, 41, 50, 50, 50];
  assert.ok(leftoverLin.reduce((sum, item) => sum + item, 0) > leftoverChen.reduce((sum, item) => sum + item, 0));
});
