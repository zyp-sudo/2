import { createHash } from "node:crypto";
import fs from "node:fs";
import path from "node:path";

import {
  AlignmentType,
  BorderStyle,
  Document,
  Footer,
  HeadingLevel,
  Packer,
  PageBreak,
  PageNumber,
  Paragraph,
  ShadingType,
  Table,
  TableCell,
  TableLayoutType,
  TableRow,
  TextRun,
  WidthType,
} from "docx";
import PDFDocument from "pdfkit";

export type ReportPrivacyMode = "redacted" | "internal";
export type ReportFormat = "pdf" | "docx";

export type AssessmentReportInput = {
  assessment: Record<string, any>;
  candidate?: Record<string, any> | null;
  privacy?: ReportPrivacyMode;
  generatedAt?: string;
};

export type AssessmentReport = {
  schemaVersion: "assessment_report_v1";
  reportId: string;
  privacyMode: ReportPrivacyMode;
  generatedAt: string;
  dataTimestamp: string;
  targetJob: { id: string; title: string };
  candidate: {
    reference: string;
    displayName: string;
    email: string;
    phone: string;
  };
  resumeParsing: {
    status: string;
    parser: string;
    pageCount: number | null;
    ocrApplied: boolean | null;
    qualityScore: number | null;
    warnings: string[];
  };
  summary: {
    totalScore: number;
    matchLevel: string;
    scoreSource: string;
    scoreLocked: boolean;
  };
  dimensions: Array<{ name: string; score: number }>;
  matchedEvidence: Array<{
    skill: string;
    dimension: string;
    sourceRequirement: string;
    snippet: string;
    line: number | null;
  }>;
  keyGaps: Array<{
    skill: string;
    dimension: string;
    weight: number | null;
    prerequisites: string[];
    sourceRequirement: string;
  }>;
  riskWarnings: string[];
  learningSuggestions: string[];
  disclaimer: string;
};

export const ASSESSMENT_REPORT_REQUIRED_FIELDS = [
  "schemaVersion",
  "reportId",
  "privacyMode",
  "generatedAt",
  "dataTimestamp",
  "targetJob.id",
  "targetJob.title",
  "candidate.reference",
  "candidate.displayName",
  "resumeParsing.status",
  "summary.totalScore",
  "summary.matchLevel",
  "summary.scoreSource",
  "summary.scoreLocked",
  "dimensions",
  "matchedEvidence",
  "keyGaps",
  "riskWarnings",
  "learningSuggestions",
  "disclaimer",
] as const;

const DISCLAIMER = "本报告仅作为招聘与人才发展过程中的辅助评估材料，不构成录用结论、职业资格证明或对候选人能力的最终认定。所有关键决定均须由有权限的人员结合面试、背景核验及业务实际复核。";
const DIMENSION_LABELS: Record<string, string> = {
  technical: "技术能力",
  experience: "项目经验",
  collaboration: "沟通协作",
  education: "教育背景",
  softSkills: "学习与软技能",
  relevance: "经历相关性",
  alignment: "岗位对齐度",
};

function safeScore(value: unknown): number {
  const number = Number(value);
  return Number.isFinite(number) ? Math.max(0, Math.min(100, Math.round(number * 100) / 100)) : 0;
}

function safeIso(value: unknown, fallback: string): string {
  const date = new Date(String(value || ""));
  return Number.isNaN(date.getTime()) ? fallback : date.toISOString();
}

function stableReference(value: unknown): string {
  return `TM-${createHash("sha256").update(String(value || "unknown")).digest("hex").slice(0, 12).toUpperCase()}`;
}

function redactText(value: unknown, candidateName = ""): string {
  let text = String(value || "");
  if (candidateName && candidateName !== "匿名候选人") text = text.split(candidateName).join("候选人");
  return text
    .replace(/[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}/gi, "[已脱敏邮箱]")
    .replace(/(?<!\d)(?:\+?86[- ]?)?1[3-9]\d{9}(?!\d)/g, "[已脱敏手机号]")
    .replace(/(?<!\d)\d{3,4}[- ]?\d{7,8}(?!\d)/g, "[已脱敏电话]")
    .replace(/(?<![0-9A-Z])\d{17}[0-9X](?![0-9A-Z])/gi, "[已脱敏证件号]");
}

function resumeParsingState(assessment: Record<string, any>, candidate?: Record<string, any> | null) {
  const audit = assessment.resumeParse && typeof assessment.resumeParse === "object" ? assessment.resumeParse : null;
  if (audit) {
    return {
      status: String(audit.qualityStatus || audit.status || "needs_review"),
      parser: String(audit.parser || "unknown"),
      pageCount: Number.isFinite(Number(audit.pageCount)) ? Number(audit.pageCount) : null,
      ocrApplied: typeof audit.ocrApplied === "boolean" ? audit.ocrApplied : null,
      qualityScore: Number.isFinite(Number(audit.qualityScore)) ? Number(audit.qualityScore) : null,
      warnings: Array.isArray(audit.warnings) ? audit.warnings.map(String).slice(0, 10) : [],
    };
  }
  if (String(candidate?.profileText || "").trim()) {
    return {
      status: "text_saved_without_parse_audit",
      parser: "unknown",
      pageCount: null,
      ocrApplied: null,
      qualityScore: null,
      warnings: ["评估记录包含简历文本，但未保存原始文件解析审计元数据。"],
    };
  }
  return {
    status: "not_available",
    parser: "unknown",
    pageCount: null,
    ocrApplied: null,
    qualityScore: null,
    warnings: ["未关联可核验的简历解析记录。"],
  };
}

export function buildAssessmentReport(input: AssessmentReportInput): AssessmentReport {
  const assessment = input.assessment || {};
  const candidate = input.candidate || null;
  const privacy = input.privacy === "internal" ? "internal" : "redacted";
  const generatedAt = safeIso(input.generatedAt, new Date().toISOString());
  const originalName = String(assessment.candidateName || candidate?.name || "匿名候选人").trim() || "匿名候选人";
  const matching = assessment.matching && typeof assessment.matching === "object" ? assessment.matching : {};
  const scrub = (value: unknown) => privacy === "redacted" ? redactText(value, originalName) : String(value || "");
  const radar = assessment.radar && typeof assessment.radar === "object" ? assessment.radar : {};
  const experienceMatch = assessment.experienceMatch && typeof assessment.experienceMatch === "object" ? assessment.experienceMatch : {};

  const dimensions = Array.isArray(matching.dimensionCoverage) && matching.dimensionCoverage.length
    ? matching.dimensionCoverage.map((item: any) => ({ name: String(item.dimension || "其他维度"), score: safeScore(item.score) }))
    : [
        ...Object.entries(radar).map(([name, score]) => ({ name: DIMENSION_LABELS[name] || name, score: safeScore(score) })),
        ...Object.entries(experienceMatch).map(([name, score]) => ({ name: DIMENSION_LABELS[name] || name, score: safeScore(score) })),
      ];

  const ruleEvidence = Array.isArray(matching.matchedSkills) ? matching.matchedSkills : [];
  const matchedEvidence = ruleEvidence.length
    ? ruleEvidence.slice(0, 20).map((item: any) => ({
        skill: String(item.skill || "未命名能力"),
        dimension: String(item.dimension || "其他维度"),
        sourceRequirement: scrub(item.requirementEvidence?.sourceRequirement || "岗位规则要求"),
        snippet: scrub(item.evidence?.snippet || ""),
        line: Number.isFinite(Number(item.evidence?.line)) ? Number(item.evidence.line) : null,
      }))
    : (Array.isArray(assessment.highlights) ? assessment.highlights : []).slice(0, 10).map((item: any) => ({
        skill: "综合匹配亮点",
        dimension: "综合评估",
        sourceRequirement: "评估结果摘要",
        snippet: scrub(item),
        line: null,
      }));

  const ruleGaps = Array.isArray(matching.missingSkills) ? matching.missingSkills : [];
  const keyGaps = ruleGaps.length
    ? ruleGaps.slice(0, 20).map((item: any) => ({
        skill: String(item.skill || "未命名能力"),
        dimension: String(item.dimension || "其他维度"),
        weight: Number.isFinite(Number(item.weight)) ? Number(item.weight) : null,
        prerequisites: Array.isArray(item.prerequisites) ? item.prerequisites.map(String) : [],
        sourceRequirement: scrub(item.requirementEvidence?.sourceRequirement || "岗位规则要求"),
      }))
    : (Array.isArray(assessment.skillGaps) ? assessment.skillGaps : []).slice(0, 10).map((skill: any) => ({
        skill: String(skill), dimension: "待复核", weight: null, prerequisites: [], sourceRequirement: "评估结果摘要",
      }));

  const parsing = resumeParsingState(assessment, candidate);
  const risks: string[] = [];
  if (matching.configurationValid === false) risks.push(`岗位规则配置异常：${scrub(matching.configurationError || "请人工复核岗位要求")}`);
  if (assessment.scoreLocked !== true) risks.push("总分未标记为规则锁定结果，需复核评分来源。");
  if (keyGaps.length) risks.push(`存在 ${keyGaps.length} 项关键能力缺口，需在面试或实践任务中核验。`);
  if (safeScore(assessment.score) < 75) risks.push("当前匹配分低于建议推进阈值，不能仅凭本报告推进录用。");
  if (parsing.status !== "passed" && parsing.status !== "ok") risks.push(...parsing.warnings);
  if (!risks.length) risks.push("未发现规则级高风险项；仍需结合面试、背景核验和岗位实际进行人工复核。");

  const learningSuggestions = keyGaps.slice(0, 6).map((gap, index) => {
    const prerequisite = gap.prerequisites.length ? `，先补足前置能力：${gap.prerequisites.join("、")}` : "";
    return `阶段 ${index + 1}：围绕“${gap.skill}”完成学习与工程实践${prerequisite}，并提交可复核成果证据。`;
  });
  if (assessment.recommendation) learningSuggestions.push(scrub(assessment.recommendation));
  if (!learningSuggestions.length) learningSuggestions.push("保持现有能力，通过岗位情境任务和结构化面试完成综合验证。");

  return {
    schemaVersion: "assessment_report_v1",
    reportId: stableReference(assessment.id),
    privacyMode: privacy,
    generatedAt,
    dataTimestamp: safeIso(assessment.createdAt, generatedAt),
    targetJob: { id: String(assessment.jobId || "unknown"), title: String(assessment.jobTitle || "未指定岗位") },
    candidate: {
      reference: stableReference(assessment.candidateId || assessment.id),
      displayName: privacy === "redacted" ? "候选人（已脱敏）" : originalName,
      email: privacy === "redacted" ? (candidate?.email ? "[已脱敏邮箱]" : "未提供") : String(candidate?.email || "未提供"),
      phone: privacy === "redacted" ? (candidate?.phone ? "[已脱敏电话]" : "未提供") : String(candidate?.phone || "未提供"),
    },
    resumeParsing: parsing,
    summary: {
      totalScore: safeScore(assessment.score),
      matchLevel: scrub(assessment.matchLevel || "待复核"),
      scoreSource: String(assessment.scoreSource || matching.scoreSource || "unknown"),
      scoreLocked: assessment.scoreLocked === true || matching.scoreLocked === true,
    },
    dimensions,
    matchedEvidence,
    keyGaps,
    riskWarnings: risks.map(scrub),
    learningSuggestions,
    disclaimer: DISCLAIMER,
  };
}

function readPath(value: any, dottedPath: string): unknown {
  return dottedPath.split(".").reduce((current, key) => current?.[key], value);
}

export function auditReportCompleteness(report: AssessmentReport): { complete: boolean; missing: string[] } {
  const missing = ASSESSMENT_REPORT_REQUIRED_FIELDS.filter((field) => {
    const value = readPath(report, field);
    return value === undefined || value === null || value === "";
  });
  return { complete: missing.length === 0, missing: [...missing] };
}

export function auditRedaction(report: AssessmentReport, forbiddenValues: string[] = []): { passed: boolean; findings: string[] } {
  const serialized = JSON.stringify(report);
  const findings: string[] = [];
  const patterns = [
    { label: "email", regex: /[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}/i },
    { label: "mobile", regex: /(?:\+?86[- ]?)?1[3-9]\d{9}/ },
    { label: "id_number", regex: /\d{17}[0-9X]/i },
  ];
  for (const item of patterns) if (item.regex.test(serialized)) findings.push(item.label);
  for (const value of forbiddenValues.map(String).filter((item) => item && item !== "匿名候选人")) {
    if (serialized.includes(value)) findings.push(`forbidden:${value}`);
  }
  return { passed: findings.length === 0, findings };
}

function docxText(text: string, options: { bold?: boolean; color?: string; size?: number } = {}) {
  return new TextRun({ text, bold: options.bold, color: options.color, size: options.size, font: "Microsoft YaHei" });
}

function docxHeading(text: string) {
  return new Paragraph({ heading: HeadingLevel.HEADING_1, spacing: { before: 240, after: 120 }, children: [docxText(text, { bold: true, color: "176B87", size: 28 })] });
}

function docxKeyValue(label: string, value: string) {
  return new Paragraph({ spacing: { after: 80 }, children: [docxText(`${label}：`, { bold: true }), docxText(value)] });
}

function reportTable(rows: Array<[string, string]>) {
  const borders = { style: BorderStyle.SINGLE, size: 1, color: "D8E1E8" };
  return new Table({
    width: { size: 9360, type: WidthType.DXA },
    layout: TableLayoutType.FIXED,
    columnWidths: [2800, 6560],
    rows: rows.map(([label, value]) => new TableRow({ children: [
      new TableCell({ width: { size: 2800, type: WidthType.DXA }, shading: { type: ShadingType.CLEAR, fill: "EAF4F7" }, borders: { top: borders, bottom: borders, left: borders, right: borders }, margins: { top: 100, bottom: 100, left: 120, right: 120 }, children: [new Paragraph({ children: [docxText(label, { bold: true })] })] }),
      new TableCell({ width: { size: 6560, type: WidthType.DXA }, borders: { top: borders, bottom: borders, left: borders, right: borders }, margins: { top: 100, bottom: 100, left: 120, right: 120 }, children: [new Paragraph({ children: [docxText(value)] })] }),
    ] })),
  });
}

function reportDocxChildren(report: AssessmentReport, addPageBreak: boolean) {
  const children: Array<Paragraph | Table> = [];
  if (addPageBreak) children.push(new Paragraph({ children: [new PageBreak()] }));
  children.push(
    new Paragraph({ spacing: { after: 80 }, children: [docxText("TALENTMATCH · ASSESSMENT REPORT", { bold: true, color: "178C8C", size: 18 })] }),
    new Paragraph({ spacing: { after: 160 }, children: [docxText("人岗匹配评估报告", { bold: true, color: "123A4A", size: 38 })] }),
    reportTable([
      ["报告编号", report.reportId],
      ["候选人", `${report.candidate.displayName}（${report.candidate.reference}）`],
      ["目标岗位", report.targetJob.title],
      ["数据时间", report.dataTimestamp],
      ["生成时间", report.generatedAt],
      ["隐私模式", report.privacyMode === "redacted" ? "脱敏导出" : "内部明文"],
    ]),
    docxHeading("一、评估摘要"),
    reportTable([
      ["匹配总分", `${report.summary.totalScore} / 100`],
      ["匹配等级", report.summary.matchLevel],
      ["评分来源", report.summary.scoreSource],
      ["规则锁定", report.summary.scoreLocked ? "是" : "否，需人工复核"],
      ["简历解析状态", `${report.resumeParsing.status} · ${report.resumeParsing.parser}`],
    ]),
    docxHeading("二、维度评分"),
    reportTable(report.dimensions.length ? report.dimensions.map((item) => [item.name, `${item.score} / 100`]) : [["维度数据", "暂无"]]),
    docxHeading("三、命中证据"),
    ...((report.matchedEvidence.length ? report.matchedEvidence : [{ skill: "暂无", dimension: "", sourceRequirement: "", snippet: "暂无可定位证据", line: null }]).map((item, index) =>
      docxKeyValue(`${index + 1}. ${item.skill}`, `${item.snippet || "暂无片段"}${item.line ? `（原文第 ${item.line} 行）` : ""}；岗位依据：${item.sourceRequirement}`))),
    docxHeading("四、关键缺口"),
    ...((report.keyGaps.length ? report.keyGaps : [{ skill: "未发现规则级关键缺口", dimension: "", weight: null, prerequisites: [], sourceRequirement: "" }]).map((item, index) =>
      docxKeyValue(`${index + 1}. ${item.skill}`, `${item.dimension || "综合维度"}${item.prerequisites.length ? `；前置能力：${item.prerequisites.join("、")}` : ""}${item.sourceRequirement ? `；岗位依据：${item.sourceRequirement}` : ""}`))),
    docxHeading("五、风险提示"),
    ...report.riskWarnings.map((item, index) => docxKeyValue(`风险 ${index + 1}`, item)),
    docxHeading("六、学习建议"),
    ...report.learningSuggestions.map((item, index) => docxKeyValue(`建议 ${index + 1}`, item)),
    new Paragraph({ spacing: { before: 240, after: 80 }, shading: { type: ShadingType.CLEAR, fill: "FFF4D6" }, children: [docxText("使用声明：", { bold: true, color: "7A5A00" }), docxText(report.disclaimer, { color: "7A5A00" })] }),
  );
  return children;
}

export async function renderReportsToDocx(reports: AssessmentReport[]): Promise<Buffer> {
  if (!reports.length) throw new Error("至少需要一条评估报告");
  for (const report of reports) {
    const audit = auditReportCompleteness(report);
    if (!audit.complete) throw new Error(`报告字段不完整：${audit.missing.join(", ")}`);
  }
  const document = new Document({
    creator: "TalentMatch",
    lastModifiedBy: "TalentMatch",
    title: reports.length === 1 ? "人岗匹配评估报告" : `人岗匹配评估报告（${reports.length} 份）`,
    description: DISCLAIMER,
    styles: {
      default: { document: { run: { font: "Microsoft YaHei", size: 22, color: "263238" }, paragraph: { spacing: { line: 276, after: 100 } } } },
    },
    sections: [{
      properties: { page: { size: { width: 12240, height: 15840 }, margin: { top: 1080, right: 1440, bottom: 1080, left: 1440, header: 708, footer: 708 } } },
      footers: { default: new Footer({ children: [new Paragraph({ alignment: AlignmentType.RIGHT, children: [docxText("TalentMatch · 仅供辅助评估 · ", { color: "607D86", size: 18 }), new TextRun({ children: [PageNumber.CURRENT], color: "607D86", size: 18 })] })] }) },
      children: reports.flatMap((report, index) => reportDocxChildren(report, index > 0)),
    }],
  });
  return Packer.toBuffer(document);
}

export function resolvePdfFont(explicitPath = process.env.REPORT_FONT_PATH || ""): string {
  const candidates = [
    explicitPath,
    "C:\\Windows\\Fonts\\NotoSansSC-VF.ttf",
    "C:\\Windows\\Fonts\\msyh.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansSC-Regular.otf",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
  ].filter(Boolean);
  const found = candidates.find((candidate) => fs.existsSync(candidate));
  if (!found) throw new Error("未找到支持中文的 PDF 字体，请配置 REPORT_FONT_PATH");
  return path.resolve(found);
}

function pdfSection(doc: PDFKit.PDFDocument, title: string) {
  if (doc.y > 700) doc.addPage();
  doc.moveDown(0.8).fontSize(14).fillColor("#176B87").text(title).moveDown(0.25);
}

function pdfLine(doc: PDFKit.PDFDocument, label: string, value: string) {
  if (doc.y > 730) doc.addPage();
  doc.fontSize(9.5).fillColor("#455A64").text(`${label}：`, { continued: true }).fillColor("#18272E").text(value || "暂无").moveDown(0.25);
}

function writePdfReport(doc: PDFKit.PDFDocument, report: AssessmentReport, index: number) {
  if (index > 0) doc.addPage();
  doc.fontSize(9).fillColor("#178C8C").text("TALENTMATCH · ASSESSMENT REPORT");
  doc.moveDown(0.35).fontSize(23).fillColor("#123A4A").text("人岗匹配评估报告");
  doc.moveDown(0.5);
  pdfLine(doc, "报告编号", report.reportId);
  pdfLine(doc, "候选人", `${report.candidate.displayName}（${report.candidate.reference}）`);
  pdfLine(doc, "目标岗位", report.targetJob.title);
  pdfLine(doc, "数据时间", report.dataTimestamp);
  pdfLine(doc, "隐私模式", report.privacyMode === "redacted" ? "脱敏导出" : "内部明文");

  pdfSection(doc, "一、评估摘要");
  pdfLine(doc, "匹配总分", `${report.summary.totalScore} / 100`);
  pdfLine(doc, "匹配等级", report.summary.matchLevel);
  pdfLine(doc, "评分来源", report.summary.scoreSource);
  pdfLine(doc, "规则锁定", report.summary.scoreLocked ? "是" : "否，需人工复核");
  pdfLine(doc, "简历解析状态", `${report.resumeParsing.status} · ${report.resumeParsing.parser}`);

  pdfSection(doc, "二、维度评分");
  (report.dimensions.length ? report.dimensions : [{ name: "维度数据", score: 0 }]).forEach((item) => pdfLine(doc, item.name, `${item.score} / 100`));

  pdfSection(doc, "三、命中证据");
  (report.matchedEvidence.length ? report.matchedEvidence : [{ skill: "暂无", snippet: "暂无可定位证据", sourceRequirement: "", line: null }]).forEach((item: any, itemIndex) => {
    pdfLine(doc, `${itemIndex + 1}. ${item.skill}`, `${item.snippet || "暂无片段"}${item.line ? `（原文第 ${item.line} 行）` : ""}；岗位依据：${item.sourceRequirement || "暂无"}`);
  });

  pdfSection(doc, "四、关键缺口");
  (report.keyGaps.length ? report.keyGaps : [{ skill: "未发现规则级关键缺口", dimension: "综合维度", prerequisites: [], sourceRequirement: "" }]).forEach((item: any, itemIndex) => {
    pdfLine(doc, `${itemIndex + 1}. ${item.skill}`, `${item.dimension}${item.prerequisites?.length ? `；前置能力：${item.prerequisites.join("、")}` : ""}${item.sourceRequirement ? `；岗位依据：${item.sourceRequirement}` : ""}`);
  });

  pdfSection(doc, "五、风险提示");
  report.riskWarnings.forEach((item, itemIndex) => pdfLine(doc, `风险 ${itemIndex + 1}`, item));
  pdfSection(doc, "六、学习建议");
  report.learningSuggestions.forEach((item, itemIndex) => pdfLine(doc, `建议 ${itemIndex + 1}`, item));

  if (doc.y > 680) doc.addPage();
  doc.moveDown(0.8).fontSize(9).fillColor("#7A5A00").text(`使用声明：${report.disclaimer}`, { lineGap: 2 });
}

export async function renderReportsToPdf(reports: AssessmentReport[], options: { fontPath?: string } = {}): Promise<Buffer> {
  if (!reports.length) throw new Error("至少需要一条评估报告");
  for (const report of reports) {
    const audit = auditReportCompleteness(report);
    if (!audit.complete) throw new Error(`报告字段不完整：${audit.missing.join(", ")}`);
  }
  const fontPath = resolvePdfFont(options.fontPath);
  return new Promise<Buffer>((resolve, reject) => {
    const chunks: Buffer[] = [];
    const doc = new PDFDocument({ size: "LETTER", margins: { top: 54, right: 58, bottom: 54, left: 58 }, info: { Title: "人岗匹配评估报告", Author: "TalentMatch", Subject: DISCLAIMER } });
    doc.on("data", (chunk) => chunks.push(Buffer.from(chunk)));
    doc.on("end", () => resolve(Buffer.concat(chunks)));
    doc.on("error", reject);
    try {
      doc.registerFont("TalentMatchCJK", fontPath);
      doc.font("TalentMatchCJK");
      reports.forEach((report, index) => writePdfReport(doc, report, index));
      doc.end();
    } catch (error) {
      reject(error);
    }
  });
}

export async function renderAssessmentReports(reports: AssessmentReport[], format: ReportFormat): Promise<Buffer> {
  return format === "pdf" ? renderReportsToPdf(reports) : renderReportsToDocx(reports);
}

