import assert from "node:assert/strict";
import test from "node:test";

import mammoth from "mammoth";

import {
  auditRedaction,
  auditReportCompleteness,
  buildAssessmentReport,
  renderReportsToDocx,
  renderReportsToPdf,
} from "../assessment-report.ts";

const assessment = {
  id: "assessment-001",
  createdAt: "2026-08-15T08:00:00.000Z",
  jobId: "backend",
  jobTitle: "高级后端工程师",
  candidateId: "candidate-001",
  candidateName: "张三",
  score: 82,
  matchLevel: "优秀匹配",
  scoreSource: "required_preferred_weighted_coverage_v2",
  scoreLocked: true,
  radar: { technical: 86, experience: 80, collaboration: 78, education: 75, softSkills: 83 },
  experienceMatch: { relevance: 84, alignment: 81 },
  recommendation: "先补足 Kubernetes，再完成服务部署验收。",
  resumeParse: { parser: "pdf-native", pageCount: 2, ocrApplied: false, qualityStatus: "passed", qualityScore: 96, warnings: [] },
  matching: {
    scoreLocked: true,
    configurationValid: true,
    dimensionCoverage: [
      { dimension: "编程语言", score: 100 },
      { dimension: "云原生", score: 40 },
    ],
    matchedSkills: [{
      skill: "Java", dimension: "编程语言",
      evidence: { snippet: "张三负责 Java 服务，联系 13800138000 / zhangsan@example.com", line: 12 },
      requirementEvidence: { sourceRequirement: "5 年以上 Java 开发经验" },
    }],
    missingSkills: [{
      skill: "Kubernetes", dimension: "云原生", weight: 1.4, prerequisites: ["Docker"],
      requirementEvidence: { sourceRequirement: "熟悉 Kubernetes / Docker" },
    }],
  },
};

const candidate = { id: "candidate-001", name: "张三", email: "zhangsan@example.com", phone: "13800138000", profileText: "张三的完整简历" };

test("builds every required report field and keeps the decision disclaimer", () => {
  const report = buildAssessmentReport({ assessment, candidate, privacy: "redacted", generatedAt: "2026-08-15T09:00:00.000Z" });
  const audit = auditReportCompleteness(report);
  assert.equal(audit.complete, true, audit.missing.join(", "));
  assert.equal(report.targetJob.title, "高级后端工程师");
  assert.equal(report.resumeParsing.status, "passed");
  assert.equal(report.summary.totalScore, 82);
  assert.match(report.disclaimer, /不构成录用结论/);
});

test("redacts candidate identifiers and PII from evidence snippets", () => {
  const report = buildAssessmentReport({ assessment, candidate, privacy: "redacted" });
  const audit = auditRedaction(report, [candidate.name, candidate.email, candidate.phone]);
  assert.equal(audit.passed, true, audit.findings.join(", "));
  assert.equal(report.candidate.displayName, "候选人（已脱敏）");
  assert.match(report.matchedEvidence[0].snippet, /已脱敏手机号/);
  assert.match(report.matchedEvidence[0].snippet, /已脱敏邮箱/);
});

test("renders a structurally readable DOCX without leaked PII", async () => {
  const report = buildAssessmentReport({ assessment, candidate, privacy: "redacted" });
  const buffer = await renderReportsToDocx([report]);
  assert.equal(buffer.subarray(0, 2).toString(), "PK");
  const extracted = await mammoth.extractRawText({ buffer });
  assert.match(extracted.value, /人岗匹配评估报告/);
  assert.match(extracted.value, /风险提示/);
  assert.match(extracted.value, /不构成录用结论/);
  assert.doesNotMatch(extracted.value, /zhangsan@example\.com|13800138000|张三/);
});

test("renders a valid PDF with an embedded Chinese font", async () => {
  const report = buildAssessmentReport({ assessment, candidate, privacy: "redacted" });
  const buffer = await renderReportsToPdf([report]);
  assert.equal(buffer.subarray(0, 5).toString(), "%PDF-");
  assert.ok(buffer.length > 10_000);
});

test("generates the maximum 50-report batch within the acceptance budget", async () => {
  const reports = Array.from({ length: 50 }, (_, index) => buildAssessmentReport({
    assessment: { ...assessment, id: `assessment-${index}`, candidateId: `candidate-${index}` },
    candidate,
    privacy: "redacted",
  }));
  const started = performance.now();
  const [docx, pdf] = await Promise.all([renderReportsToDocx(reports), renderReportsToPdf(reports)]);
  const elapsedMs = performance.now() - started;
  assert.ok(docx.length > 20_000);
  assert.ok(pdf.length > 20_000);
  assert.ok(elapsedMs < 10_000, `50-report DOCX+PDF generation took ${elapsedMs.toFixed(2)} ms`);
});

