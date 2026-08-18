import assert from "node:assert/strict";
import test from "node:test";

import {
  detectTextLayout,
  normalizeResumeText,
  parseResumeFile,
  reconstructSpacedColumns,
  reconstructOcrBlocks,
  scoreTextQuality,
  structuredTextFromDocxHtml,
} from "../resume-parser.ts";


test("normalizes OCR control characters while preserving sections", () => {
  const result = normalizeResumeText("\uFEFF姓名：张三\r\n\u0000技能：Python\n\n\n项目经历：推荐系统");
  assert.equal(result, "姓名：张三\n技能：Python\n\n项目经历：推荐系统");
});


test("quality score separates resume text from OCR noise", () => {
  const resume = "个人简历\n姓名：张三\n教育经历：计算机本科\n工作经历：五年后端开发经验\n技能：Python、SQL、Docker\n项目经历：负责推荐系统与数据平台建设。";
  const noise = "��� □□□ ||| ~~\u0001";
  assert.ok(scoreTextQuality(resume) > 0.65);
  assert.ok(scoreTextQuality(noise) < 0.25);
});


test("detects table and multi-column layout hints", () => {
  assert.equal(detectTextLayout("技能\t熟练度\nPython\t高级\nSQL\t高级"), "table");
  assert.equal(detectTextLayout("教育经历        技能\n某某大学        Python\n计算机专业      SQL"), "multi_column");
  assert.equal(detectTextLayout("教育经历\n某某大学计算机专业\n技能：Python"), "plain");
});


test("reconstructs OCR blocks in column reading order", () => {
  const blocks = [
    { text: "张三", bbox: { x0: 50, y0: 0, x1: 950, y1: 50 } },
    { text: "教育经历", bbox: { x0: 50, y0: 100, x1: 400, y1: 150 } },
    { text: "某某大学", bbox: { x0: 50, y0: 300, x1: 400, y1: 350 } },
    { text: "技能", bbox: { x0: 600, y0: 100, x1: 950, y1: 150 } },
    { text: "Python SQL", bbox: { x0: 600, y0: 300, x1: 950, y1: 350 } },
    { text: "联系方式", bbox: { x0: 50, y0: 500, x1: 950, y1: 550 } },
  ];
  const result = reconstructOcrBlocks(blocks, 1000);
  assert.equal(result.layout, "multi_column");
  assert.deepEqual(result.text.split("\n"), ["张三", "教育经历", "某某大学", "技能", "Python SQL", "联系方式"]);
});

test("reconstructs OCR text separated by preserved column spacing", () => {
  const result = reconstructSpacedColumns([
    "LI MING - RESUME",
    "Education                              Skills",
    "Software Engineering                   Python React",
    "Experience                             Project",
    "Backend services                       Data Platform",
  ].join("\n"));
  assert.equal(result.layout, "multi_column");
  assert.ok(result.text.indexOf("Backend services") < result.text.indexOf("Skills"));
  assert.ok(result.text.indexOf("Python React") < result.text.indexOf("Project"));
});


test("preserves DOCX table rows and cells from Mammoth HTML", () => {
  const result = structuredTextFromDocxHtml("<p>张三</p><table><tr><td>技能</td><td>等级</td></tr><tr><td>Python</td><td>高级</td></tr></table>");
  assert.equal(result.layout, "table");
  assert.match(result.text, /技能\t等级/);
  assert.match(result.text, /Python\t高级/);
});


test("plain text parser returns observable quality metadata", async () => {
  const text = "个人简历\n姓名：张三\n教育经历：计算机本科\n工作经历：五年软件开发\n技能：Python、SQL\n项目经历：负责数据平台开发与交付。";
  const result = await parseResumeFile({
    originalname: "resume.txt",
    mimetype: "text/plain",
    buffer: Buffer.from(text),
  });
  assert.equal(result.parser, "plain_text");
  assert.equal(result.ocrApplied, false);
  assert.equal(result.pages[0].source, "native_text");
  assert.equal(result.quality.status, "ok");
  assert.ok(result.quality.score > 0.6);
});


test("unsupported legacy format is rejected explicitly", async () => {
  await assert.rejects(
    parseResumeFile({ originalname: "resume.doc", mimetype: "application/msword", buffer: Buffer.from("legacy") }),
    /暂不支持该文件格式/,
  );
});
