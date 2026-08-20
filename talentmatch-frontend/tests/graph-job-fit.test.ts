import assert from "node:assert/strict";
import test from "node:test";

import {
  RECOMMEND_MIN_SCORE,
  assessmentToJobFit,
  calibrateRelatedScore,
  coverageToJobFit,
  graphGapLabels,
  mergeGraphJobs,
  padGraphJobFits,
  recommendedJobLabels,
  summarizeJobFit,
  withRecommendFlag,
} from "../graph-job-fit.ts";

test("marks a low score as a weaker match without hiding the job", () => {
  const fit = coverageToJobFit({
    jobId: "backend",
    jobTitle: "高级后端工程师",
    score: 32,
    matched: ["Java"],
    gaps: ["Kubernetes", "分布式架构"],
  });
  assert.equal(fit.recommended, false);
  assert.ok(fit.score < RECOMMEND_MIN_SCORE);
  assert.match(fit.summary, /匹配度为 32 分|能力证据仍有缺口/);
});

test("marks high-scoring matches as recommended", () => {
  const fit = coverageToJobFit({
    jobId: "java",
    jobTitle: "Java 开发工程师",
    score: 86,
    matched: ["Java", "Spring Boot"],
    gaps: [],
  });
  assert.equal(fit.recommended, true);
  assert.match(fit.summary, /高度契合/);
});

test("pins the assessed job and still fills remaining recommendation slots", () => {
  const assessed = assessmentToJobFit({
    jobId: "devops",
    jobTitle: "云原生工程师",
    score: 28,
    skillGaps: ["Kubernetes"],
    matching: { matchedSkills: [{ skill: "Go", kind: "required" }] },
  });
  const ranked = [
    coverageToJobFit({ jobId: "java", jobTitle: "Java 开发工程师", score: 81, matched: ["Java"] }),
    coverageToJobFit({ jobId: "backend", jobTitle: "高级后端工程师", score: 40, matched: ["Java"] }),
    coverageToJobFit({ jobId: "tech-manager", jobTitle: "技术架构师", score: 18, matched: [] }),
  ];
  const display = mergeGraphJobs([assessed], ranked);
  assert.equal(display[0].jobId, "devops");
  assert.equal(display[0].recommended, false);
  assert.deepEqual(display.map((item) => item.jobId), ["devops", "java", "backend"]);
  assert.deepEqual(recommendedJobLabels(display).map((item) => item.jobTitle), ["Java 开发工程师", "高级后端工程师", "云原生工程师"]);
});

test("still shows the top jobs when all scores are low, so the graph has recommendations", () => {
  const ranked = [
    coverageToJobFit({ jobId: "frontend", jobTitle: "前端开发工程师", score: 22, matched: ["React"] }),
    coverageToJobFit({ jobId: "product", jobTitle: "产品经理", score: 11, matched: [] }),
    coverageToJobFit({ jobId: "qa", jobTitle: "测试工程师", score: 9, matched: [] }),
  ];
  const display = mergeGraphJobs([], ranked);
  assert.equal(display.length, 3);
  assert.deepEqual(display.map((item) => item.jobId), ["frontend", "product", "qa"]);
  assert.deepEqual(recommendedJobLabels(display).map((item) => item.jobTitle), ["前端开发工程师", "产品经理", "测试工程师"]);
});

test("calibrates related jobs toward a 100-point assessment instead of keeping raw coverage", () => {
  assert.equal(calibrateRelatedScore(100, 28, true), 80);
  assert.equal(calibrateRelatedScore(100, 10, false), 42);
  assert.ok(calibrateRelatedScore(100, 28, true) >= 75);
});

test("pins a 100-point assessed job and keeps sibling backend roles in a high band", () => {
  const assessed = assessmentToJobFit({
    jobId: "java",
    jobTitle: "Java 开发工程师",
    score: 100,
    matching: { matchedSkills: [{ skill: "Java", kind: "required" }, { skill: "Spring Boot", kind: "required" }] },
  });
  const ranked = [
    withRecommendFlag({ ...coverageToJobFit({ jobId: "backend", jobTitle: "高级后端工程师", score: 28, matched: ["Java"] }), score: calibrateRelatedScore(100, 28, true) }),
    withRecommendFlag({ ...coverageToJobFit({ jobId: "golang", jobTitle: "Go 后端工程师", score: 18, matched: [] }), score: calibrateRelatedScore(100, 18, true) }),
    withRecommendFlag({ ...coverageToJobFit({ jobId: "product", jobTitle: "产品经理", score: 9, matched: [] }), score: calibrateRelatedScore(100, 9, false) }),
  ].map((item) => withRecommendFlag({ ...item, summary: summarizeJobFit(item.jobTitle, item.score, item.gaps) }));
  const display = mergeGraphJobs([assessed], ranked);
  assert.equal(display[0].jobId, "java");
  assert.equal(display[0].score, 100);
  assert.deepEqual(display.map((item) => item.jobId), ["java", "backend", "golang"]);
  assert.ok(display[1].score >= 75);
  assert.ok(display[2].score >= 70);
});

test("pads a single 100-point assessment to three graph jobs and still yields a gap label", () => {
  const assessed = assessmentToJobFit({
    jobId: "java",
    jobTitle: "Java 开发工程师",
    score: 100,
    skillGaps: [],
    matching: { matchedSkills: [{ skill: "Java", kind: "required" }] },
  });
  const padded = padGraphJobFits([assessed], { skills: ["Java"] });
  assert.equal(padded.length, 3);
  assert.equal(padded[0].jobId, "java");
  assert.equal(graphGapLabels([], padded).length, 1);
  assert.equal(graphGapLabels([], padded)[0], "分布式架构");
  assert.equal(graphGapLabels([], [])[0], "Kubernetes");
});
