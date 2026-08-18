import fs from "node:fs/promises";
import path from "node:path";

import { evaluateNaiveKeywordCoverage } from "../keyword-baseline.ts";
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

function checksFor(item: HardCase, result: { score: number; matched: string[]; preferredMatched: string[]; missing: string[] }) {
  const checks = [
    { claim: item.expectedScore === undefined ? "score_not_asserted" : `score=${item.expectedScore}`, passed: item.expectedScore === undefined || result.score === item.expectedScore },
    ...(item.expectedMatched || []).map((skill) => ({ claim: `matched:${skill}`, passed: result.matched.includes(skill) })),
    ...(item.expectedMissing || []).map((skill) => ({ claim: `missing:${skill}`, passed: result.missing.includes(skill) })),
    ...(item.expectedPreferredMatched || []).map((skill) => ({ claim: `preferred:${skill}`, passed: result.preferredMatched.includes(skill) })),
  ].filter((check) => check.claim !== "score_not_asserted");
  return { checks, passed: checks.every((check) => check.passed) };
}

const manifestPath = path.resolve(argument("--manifest", "tests/fixtures/match-engine/hard-cases.json"));
const outputPath = path.resolve(argument("--output", "../outputs/match_keyword_baseline_comparison.json"));
const cases = JSON.parse(await fs.readFile(manifestPath, "utf8")) as HardCase[];

const results = cases.map((item) => {
  const profile = roleRequirementsFor(item.jobId, item.jobId);
  const full = evaluateRequiredSkillCoverage(profile, item.text);
  const fullComparable = {
    score: full.score,
    matched: full.matchedSkills.filter((skill) => skill.kind === "required").map((skill) => skill.skill),
    preferredMatched: full.matchedSkills.filter((skill) => skill.kind === "preferred").map((skill) => skill.skill),
    missing: full.missingSkills.map((skill) => skill.skill),
  };
  const baseline = evaluateNaiveKeywordCoverage(profile, item.text);
  const fullChecks = checksFor(item, fullComparable);
  const baselineChecks = checksFor(item, baseline);
  return {
    id: item.id,
    jobId: item.jobId,
    assertedClaims: fullChecks.checks.map((check) => check.claim),
    talentMatch: { ...fullComparable, passed: fullChecks.passed, failedChecks: fullChecks.checks.filter((check) => !check.passed).map((check) => check.claim) },
    keywordBaseline: { score: baseline.score, matched: baseline.matched, preferredMatched: baseline.preferredMatched, missing: baseline.missing, passed: baselineChecks.passed, failedChecks: baselineChecks.checks.filter((check) => !check.passed).map((check) => check.claim) },
  };
});

const report = {
  generatedAt: new Date().toISOString(),
  protocol: {
    dataset: path.relative(process.cwd(), manifestPath).replaceAll("\\", "/"),
    sameInputs: true,
    sameRoleRequirements: true,
    baseline: "case-insensitive substring overlap over the entire resume",
    evaluation: "Only explicitly asserted expectations in the curated hard-case manifest are scored.",
  },
  caseCount: results.length,
  talentMatchPassed: results.filter((item) => item.talentMatch.passed).length,
  keywordBaselinePassed: results.filter((item) => item.keywordBaseline.passed).length,
  pairedDifference: results.filter((item) => item.talentMatch.passed).length - results.filter((item) => item.keywordBaseline.passed).length,
  boundary: "Curated adversarial diagnostic only. This is not a commercial-platform comparison, an independent accuracy estimate, or a user study.",
  results,
};

await fs.mkdir(path.dirname(outputPath), { recursive: true });
await fs.writeFile(outputPath, `${JSON.stringify(report, null, 2)}\n`, "utf8");
console.log(JSON.stringify(report, null, 2));
if (report.talentMatchPassed !== report.caseCount) process.exitCode = 1;

