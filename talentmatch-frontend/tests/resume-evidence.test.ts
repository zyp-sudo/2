import assert from "node:assert/strict";
import test from "node:test";

import {
  buildResumeFieldEvidence,
  keepEvidenceBackedValues,
  locateResumeValueEvidence,
} from "../resume-evidence.ts";


const RESUME = [
  "姓名：张三",
  "目标岗位：高级后端工程师",
  "教育经历：某大学计算机专业，本科",
  "工作经历：5年后端开发经验",
  "核心技能：Python、SQL、Docker",
  "项目经历：使用 Python 与 Docker 建设推荐系统。",
].join("\n");


test("returns locatable line and character offsets for extracted values", () => {
  const evidence = locateResumeValueEvidence(RESUME, "skill", "Docker");
  assert.ok(evidence);
  assert.equal(evidence.line, 5);
  assert.equal(RESUME.slice(evidence.startOffset, evidence.endOffset), evidence.matchedText);
  assert.match(evidence.snippet, /核心技能/);
});


test("builds a complete evidence audit for grounded fields", () => {
  const audit = buildResumeFieldEvidence(RESUME, {
    name: "张三",
    skills: ["Python", "SQL", "Docker"],
    years: "5",
    education: "本科",
    experience: "使用 Python 与 Docker 建设推荐系统。",
    desiredJobTitle: "高级后端工程师",
  });
  assert.equal(audit.coverage.status, "complete");
  assert.equal(audit.coverage.supportedClaims, 8);
  assert.equal(audit.coverage.totalClaims, 8);
  assert.equal(audit.coverage.ratio, 1);
});


test("filters model values that have no source-text evidence", () => {
  assert.deepEqual(
    keepEvidenceBackedValues(RESUME, "skill", ["Python", "Kubernetes", "Docker"]),
    ["Python", "Docker"],
  );
  const audit = buildResumeFieldEvidence(RESUME, { skills: ["Python", "Kubernetes"] });
  assert.equal(audit.coverage.status, "needs_review");
  assert.deepEqual(audit.coverage.unsupportedClaims, ["skill:Kubernetes"]);
});


test("does not treat an unrelated bare number as work-years evidence", () => {
  const evidence = locateResumeValueEvidence("项目规模：5 人\n工作经历：后端开发", "years", "5", ["5年", "5 years"]);
  assert.equal(evidence, null);
});
