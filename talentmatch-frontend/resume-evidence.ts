export type ResumeEvidenceField =
  | "name"
  | "skill"
  | "years"
  | "education"
  | "experience"
  | "desiredJobTitle";

export type ResumeFieldEvidence = {
  field: ResumeEvidenceField;
  value: string;
  matchedText: string;
  snippet: string;
  line: number;
  startOffset: number;
  endOffset: number;
  source: "resume_text";
};

export type ResumeExtractedFields = {
  name?: string;
  skills?: string[];
  years?: string | number;
  education?: string;
  experience?: string;
  desiredJobTitle?: string;
};

export type ResumeEvidenceAudit = {
  evidence: ResumeFieldEvidence[];
  coverage: {
    supportedClaims: number;
    totalClaims: number;
    ratio: number;
    unsupportedClaims: string[];
    status: "complete" | "needs_review";
  };
};

const EDUCATION_ALIASES: Record<string, string[]> = {
  博士: ["博士", "Ph.D", "PhD", "Doctorate"],
  硕士: ["硕士", "研究生", "Master", "MBA", "EMBA"],
  本科: ["本科", "学士", "Bachelor", "B.S.", "B.A."],
  专科: ["专科", "大专", "Associate"],
  高中及以下: ["高中", "中专", "职高", "High School"],
};

function escapeRegExp(value: string): string {
  return value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function flexiblePattern(value: string): RegExp {
  const compact = String(value || "").trim();
  const pattern = escapeRegExp(compact).replace(/\s+/g, "\\s+");
  const latin = /^[A-Za-z0-9+#.\s/-]+$/.test(compact);
  return new RegExp(latin ? `(?<![A-Za-z0-9_+#.])${pattern}(?![A-Za-z0-9_+#.])` : pattern, "i");
}

export function locateResumeValueEvidence(
  text: string,
  field: ResumeEvidenceField,
  value: string,
  aliases: string[] = [],
): ResumeFieldEvidence | null {
  const source = String(text || "").replace(/\r\n?/g, "\n");
  const searchValues = field === "years" && /^\d+$/.test(String(value).trim()) && aliases.length
    ? aliases
    : [value, ...aliases];
  const candidates = [...new Set(searchValues.map((item) => String(item || "").trim()).filter(Boolean))]
    .sort((left, right) => right.length - left.length);
  if (!source || !candidates.length) return null;

  const lines = source.split("\n");
  let lineStart = 0;
  for (let lineIndex = 0; lineIndex < lines.length; lineIndex += 1) {
    const line = lines[lineIndex];
    for (const candidate of candidates) {
      const match = flexiblePattern(candidate).exec(line);
      if (!match || match.index === undefined) continue;
      const startOffset = lineStart + match.index;
      const endOffset = startOffset + match[0].length;
      const compactLine = line.trim().replace(/\s+/g, " ");
      return {
        field,
        value,
        matchedText: match[0],
        snippet: compactLine.length > 220 ? `${compactLine.slice(0, 217)}...` : compactLine,
        line: lineIndex + 1,
        startOffset,
        endOffset,
        source: "resume_text",
      };
    }
    lineStart += line.length + 1;
  }
  return null;
}

function experienceAliases(value: string): string[] {
  return String(value || "")
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter((line) => line.length >= 6)
    .slice(0, 3)
    .map((line) => line.slice(0, 80));
}

function yearsAliases(value: string): string[] {
  const normalized = String(value || "").trim();
  if (!normalized || normalized === "0") return [];
  const chinese: Record<string, string> = {
    "1": "一", "2": "二", "3": "三", "4": "四", "5": "五",
    "6": "六", "7": "七", "8": "八", "9": "九", "10": "十",
  };
  return [
    `${normalized}年`,
    `${normalized}+ years`,
    `${normalized} years`,
    ...(chinese[normalized] ? [`${chinese[normalized]}年`] : []),
  ];
}

export function buildResumeFieldEvidence(text: string, fields: ResumeExtractedFields): ResumeEvidenceAudit {
  const claims: Array<{ field: ResumeEvidenceField; value: string; aliases: string[] }> = [];
  if (fields.name) claims.push({ field: "name", value: fields.name, aliases: [] });
  for (const skill of fields.skills || []) {
    if (skill) claims.push({ field: "skill", value: skill, aliases: [] });
  }
  const years = String(fields.years ?? "").trim();
  if (years && years !== "0") claims.push({ field: "years", value: years, aliases: yearsAliases(years) });
  if (fields.education) {
    claims.push({
      field: "education",
      value: fields.education,
      aliases: EDUCATION_ALIASES[fields.education] || [],
    });
  }
  if (fields.experience) {
    claims.push({
      field: "experience",
      value: fields.experience,
      aliases: experienceAliases(fields.experience),
    });
  }
  if (fields.desiredJobTitle) {
    claims.push({ field: "desiredJobTitle", value: fields.desiredJobTitle, aliases: [] });
  }

  const evidence: ResumeFieldEvidence[] = [];
  const unsupportedClaims: string[] = [];
  for (const claim of claims) {
    const located = locateResumeValueEvidence(text, claim.field, claim.value, claim.aliases);
    if (located) evidence.push(located);
    else unsupportedClaims.push(`${claim.field}:${claim.value}`);
  }
  const totalClaims = claims.length;
  const supportedClaims = evidence.length;
  const ratio = totalClaims ? Math.round((supportedClaims / totalClaims) * 10000) / 10000 : 1;
  return {
    evidence,
    coverage: {
      supportedClaims,
      totalClaims,
      ratio,
      unsupportedClaims,
      status: unsupportedClaims.length ? "needs_review" : "complete",
    },
  };
}

export function keepEvidenceBackedValues(text: string, field: ResumeEvidenceField, values: string[]): string[] {
  return values.filter((value) => locateResumeValueEvidence(text, field, value));
}
