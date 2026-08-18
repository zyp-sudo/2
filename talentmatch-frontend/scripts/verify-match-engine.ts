import fs from "node:fs/promises";
import path from "node:path";

import { evaluateRequiredSkillCoverage, roleRequirementsFor } from "../match-engine.ts";

type HardCase = {
  id: string;
  jobId: string;
  text: string;
  expectedScore?: number;
  expectedMatched?: string[];
  expectedMissing?: string[];
  expectedPreferredMatched?: string[];
};

function argument(name: string, fallback: string): string {
  const index = process.argv.indexOf(name);
  return index >= 0 && process.argv[index + 1] ? process.argv[index + 1] : fallback;
}

const manifestPath = path.resolve(argument("--manifest", "tests/fixtures/match-engine/hard-cases.json"));
const outputPath = path.resolve(argument("--output", "../outputs/match_engine_hard_cases.json"));
const cases = JSON.parse(await fs.readFile(manifestPath, "utf8")) as HardCase[];

const results = cases.map((item) => {
  const result = evaluateRequiredSkillCoverage(roleRequirementsFor(item.jobId, item.jobId), item.text);
  const matched = result.matchedSkills.filter((skill) => skill.kind === "required").map((skill) => skill.skill);
  const preferredMatched = result.matchedSkills.filter((skill) => skill.kind === "preferred").map((skill) => skill.skill);
  const missing = result.missingSkills.map((skill) => skill.skill);
  const checks = [
    item.expectedScore === undefined || result.score === item.expectedScore,
    ...(item.expectedMatched || []).map((skill) => matched.includes(skill)),
    ...(item.expectedMissing || []).map((skill) => missing.includes(skill)),
    ...(item.expectedPreferredMatched || []).map((skill) => preferredMatched.includes(skill)),
  ];
  return {
    id: item.id,
    jobId: item.jobId,
    score: result.score,
    requiredScore: result.requiredScore,
    preferredBonus: result.preferredBonus,
    matched,
    preferredMatched,
    missing,
    passed: checks.every(Boolean),
  };
});

const report = {
  generatedAt: new Date().toISOString(),
  scope: "curated_match_engine_hard_case_regression",
  caseCount: results.length,
  passedCount: results.filter((item) => item.passed).length,
  allPassed: results.every((item) => item.passed),
  note: "Curated adversarial regression only; not an independent hiring-outcome accuracy evaluation.",
  results,
};

await fs.mkdir(path.dirname(outputPath), { recursive: true });
await fs.writeFile(outputPath, `${JSON.stringify(report, null, 2)}\n`, "utf8");
console.log(JSON.stringify(report, null, 2));
if (!report.allPassed) process.exitCode = 1;
