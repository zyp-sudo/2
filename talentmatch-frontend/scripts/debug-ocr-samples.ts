import { readFile } from "node:fs/promises";
import path from "node:path";
import { parseResumeFile } from "../resume-parser.ts";

const samples = [
  { file: "xu-qingyue.png", expectName: "许清越", expectJob: "全栈" },
  { file: "chen-yinuo.png", expectName: "陈一诺", expectJob: "产品经理" },
  { file: "lin-chen.png", expectName: "林辰", expectJob: "前端" },
];

const dir = path.resolve(process.cwd(), "..", "tmp-resumes");

for (const sample of samples) {
  const filePath = path.join(dir, sample.file);
  const buffer = await readFile(filePath);
  const started = Date.now();
  const parsed = await parseResumeFile({
    originalname: sample.file,
    mimetype: "image/png",
    buffer,
  });
  const text = parsed.text || "";
  console.log(JSON.stringify({
    file: sample.file,
    elapsedMs: Date.now() - started,
    parser: parsed.parser,
    layout: parsed.layout,
    quality: parsed.quality,
    textLen: text.length,
    expectName: sample.expectName,
    hasName: text.includes(sample.expectName),
    expectJob: sample.expectJob,
    hasJob: text.includes(sample.expectJob),
    preview: text.replace(/\s+/g, " ").slice(0, 240),
  }));
}
