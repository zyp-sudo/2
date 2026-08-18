import fs from "node:fs/promises";
import path from "node:path";

import {
  auditRedaction,
  auditReportCompleteness,
  buildAssessmentReport,
  renderReportsToDocx,
  renderReportsToPdf,
} from "../assessment-report.ts";

const outputDirectory = path.resolve(process.cwd(), "..", "outputs", "assessment-reports");
const candidate = {
  id: "candidate-sample-001",
  name: "张三",
  email: "zhangsan@example.com",
  phone: "13800138000",
  profileText: "张三，5 年 Java 开发经验，邮箱 zhangsan@example.com，电话 13800138000。",
};
const assessment = {
  id: "assessment-sample-001",
  createdAt: "2026-08-15T08:00:00.000Z",
  jobId: "backend",
  jobTitle: "高级后端工程师",
  candidateId: candidate.id,
  candidateName: candidate.name,
  score: 82,
  matchLevel: "优秀匹配",
  scoreSource: "required_preferred_weighted_coverage_v2",
  scoreLocked: true,
  evaluationSource: "rules_with_model_dimensions",
  radar: { technical: 86, experience: 80, collaboration: 78, education: 75, softSkills: 83 },
  experienceMatch: { relevance: 84, alignment: 81 },
  recommendation: "先补足 Kubernetes，再完成容器化部署、监控告警与综合复评。",
  resumeParse: {
    parser: "pdf-native",
    pageCount: 2,
    ocrApplied: false,
    qualityStatus: "passed",
    qualityScore: 96,
    warnings: [],
  },
  matching: {
    scoreLocked: true,
    configurationValid: true,
    dimensionCoverage: [
      { dimension: "编程语言", score: 100 },
      { dimension: "工程实践", score: 86 },
      { dimension: "云原生", score: 40 },
      { dimension: "架构能力", score: 78 },
    ],
    matchedSkills: [
      {
        skill: "Java", dimension: "编程语言",
        evidence: { snippet: "张三负责 Java 核心服务，联系 13800138000 / zhangsan@example.com", line: 12 },
        requirementEvidence: { sourceRequirement: "5 年以上 Java/Go 开发经验" },
      },
      {
        skill: "分布式系统", dimension: "架构能力",
        evidence: { snippet: "负责分布式订单系统拆分与限流降级，峰值吞吐提升 35%", line: 28 },
        requirementEvidence: { sourceRequirement: "熟悉分布式系统与云原生技术" },
      },
    ],
    missingSkills: [
      {
        skill: "Kubernetes", dimension: "云原生", weight: 1.4, prerequisites: ["Docker"],
        requirementEvidence: { sourceRequirement: "熟悉分布式系统与云原生技术" },
      },
      {
        skill: "服务网格", dimension: "云原生", weight: 1.1, prerequisites: ["Kubernetes"],
        requirementEvidence: { sourceRequirement: "具备大型系统架构和性能优化经验" },
      },
    ],
  },
};

const report = buildAssessmentReport({ assessment, candidate, privacy: "redacted", generatedAt: "2026-08-15T09:00:00.000Z" });
const fieldAudit = auditReportCompleteness(report);
const privacyAudit = auditRedaction(report, [candidate.name, candidate.email, candidate.phone]);
if (!fieldAudit.complete) throw new Error(`field audit failed: ${fieldAudit.missing.join(", ")}`);
if (!privacyAudit.passed) throw new Error(`privacy audit failed: ${privacyAudit.findings.join(", ")}`);

await fs.mkdir(outputDirectory, { recursive: true });
const [docx, pdf] = await Promise.all([renderReportsToDocx([report]), renderReportsToPdf([report])]);
await Promise.all([
  fs.writeFile(path.join(outputDirectory, "TalentMatch_评估报告_脱敏样例.docx"), docx),
  fs.writeFile(path.join(outputDirectory, "TalentMatch_评估报告_脱敏样例.pdf"), pdf),
  fs.writeFile(path.join(outputDirectory, "TalentMatch_评估报告_脱敏样例.audit.json"), JSON.stringify({ fieldAudit, privacyAudit, report }, null, 2), "utf8"),
]);
console.log(JSON.stringify({ outputDirectory, docxBytes: docx.length, pdfBytes: pdf.length, fieldAudit, privacyAudit }, null, 2));

