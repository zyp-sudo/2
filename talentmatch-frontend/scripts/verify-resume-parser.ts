import fs from "node:fs/promises";
import path from "node:path";

import { parseResumeFile } from "../resume-parser.ts";


type BenchmarkCase = {
  id: string;
  file: string;
  mimetype: string;
  expectedTokens: string[];
  forceOcr?: boolean;
};

type BenchmarkManifest = { cases: BenchmarkCase[] };


function argument(name: string): string | undefined {
  const index = process.argv.indexOf(name);
  return index >= 0 ? process.argv[index + 1] : undefined;
}


async function main() {
  const manifestArg = argument("--manifest");
  const outputArg = argument("--output");
  if (!manifestArg || !outputArg) {
    throw new Error("usage: verify-resume-parser --manifest <manifest.json> --output <report.json>");
  }
  const manifestPath = path.resolve(manifestArg);
  const outputPath = path.resolve(outputArg);
  const manifest = JSON.parse(await fs.readFile(manifestPath, "utf8")) as BenchmarkManifest;
  if (!Array.isArray(manifest.cases) || !manifest.cases.length) throw new Error("benchmark manifest has no cases");

  const results = [];
  for (const item of manifest.cases) {
    const filePath = path.resolve(path.dirname(manifestPath), item.file);
    const parsed = await parseResumeFile({
      originalname: path.basename(filePath),
      mimetype: item.mimetype,
      buffer: await fs.readFile(filePath),
    }, { forceOcr: item.forceOcr });
    const normalized = parsed.text.toLowerCase().replace(/\s+/g, "");
    const tokenResults = item.expectedTokens.map((token) => ({
      token,
      matched: normalized.includes(token.toLowerCase().replace(/\s+/g, "")),
    }));
    const matched = tokenResults.filter((token) => token.matched).length;
    const tokenRecall = tokenResults.length ? matched / tokenResults.length : 1;
    results.push({
      id: item.id,
      file: path.basename(filePath),
      parser: parsed.parser,
      pageCount: parsed.pageCount,
      ocrPages: parsed.ocrPages,
      layout: parsed.layout,
      quality: parsed.quality,
      characters: parsed.text.length,
      tokenRecall: Math.round(tokenRecall * 10000) / 10000,
      expectedTokenCount: tokenResults.length,
      matchedTokenCount: matched,
      missedTokens: tokenResults.filter((token) => !token.matched).map((token) => token.token),
      passed: parsed.quality.status !== "failed" && tokenRecall >= 0.8,
    });
  }

  const meanRecall = results.reduce((total, result) => total + result.tokenRecall, 0) / results.length;
  const report = {
    generatedAt: new Date().toISOString(),
    scope: "resume_parser_regression",
    caseCount: results.length,
    passedCount: results.filter((result) => result.passed).length,
    meanTokenRecall: Math.round(meanRecall * 10000) / 10000,
    allPassed: results.every((result) => result.passed),
    note: "Token recall is a parser regression signal, not a claim of production OCR accuracy.",
    results,
  };
  await fs.mkdir(path.dirname(outputPath), { recursive: true });
  await fs.writeFile(outputPath, JSON.stringify(report, null, 2) + "\n", "utf8");
  process.stdout.write(JSON.stringify(report, null, 2) + "\n");
  if (!report.allPassed) process.exitCode = 1;
}


await main();
