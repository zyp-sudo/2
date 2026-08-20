import express from "express";
import path from "path";
import { createServer as createViteServer } from "vite";
import { GoogleGenAI, Type } from "@google/genai";
import dotenv from "dotenv";
import multer from "multer";
import { spawn } from "node:child_process";
import fs from "node:fs/promises";
import { mkdirSync, statSync } from "node:fs";
import { createHash } from "node:crypto";
import { DatabaseSync } from "node:sqlite";
import { parseResumeFile, pickResumeHeaderName } from "./resume-parser";
import {
  GRAPH_JOB_LIMIT,
  RECOMMEND_MIN_SCORE,
  assessmentToJobFit,
  calibrateRelatedScore,
  coverageToJobFit,
  jobFamilyOf,
  mergeGraphJobs,
  padGraphJobFits,
  recommendedJobLabels,
  summarizeJobFit,
  withRecommendFlag,
  type GraphJobFit,
} from "./graph-job-fit";
import {
  buildResumeFieldEvidence,
  keepEvidenceBackedValues,
} from "./resume-evidence";
import {
  evaluateRequiredSkillCoverage,
  JOB_INTENT_LABEL_PATTERN,
  JOB_TITLE_CAPTURE_PATTERN,
  lockAssessmentToCoverage,
  radarFieldsFromCoverage,
  resolveRoleTemplateId,
  roleRequirementsFor,
  type MatchCoverageResult,
} from "./match-engine";
import {
  evaluateLearningOutcome,
  generateLearningTasks,
  searchMicrosoftLearnResources,
  type LearningGap,
} from "./learning-path-engine";
import {
  auditRedaction,
  auditReportCompleteness,
  buildAssessmentReport,
  renderAssessmentReports,
  type ReportFormat,
  type ReportPrivacyMode,
} from "./assessment-report";

dotenv.config({ path: ".env.local" });
dotenv.config();

const jobs = [
  // 后端 / 基础架构
  { id: "backend", title: "高级后端工程师", description: "负责核心高并发服务架构设计与稳定性建设。", requirements: ["5年以上 Java/Go 开发经验", "熟悉分布式系统与云原生技术", "具备大型系统架构和性能优化经验"] },
  { id: "java", title: "Java 开发工程师", description: "负责企业级 Java 后端系统开发与维护。", requirements: ["3年以上 Java 开发经验", "熟悉 Spring Boot / MyBatis", "掌握 MySQL / Redis 性能调优"] },
  { id: "golang", title: "Go 后端工程师", description: "负责高并发服务端开发，构建 API 与中间件。", requirements: ["2年以上 Go 开发经验", "熟悉微服务架构与 gRPC", "具备数据库与缓存优化经验"] },
  { id: "devops", title: "DevOps / SRE 工程师", description: "负责 CI/CD、容器化部署与线上稳定性治理。", requirements: ["熟悉 Kubernetes / Docker", "掌握 CI/CD 流水线搭建", "具有监控告警与 on-call 经验"] },
  // 数据 / AI / 算法
  { id: "ai", title: "AI 算法工程师", description: "负责大语言模型、RAG 与智能应用研发。", requirements: ["熟悉 Python 与 PyTorch", "具有大模型微调或部署经验", "理解 RAG、Agent 与向量检索"] },
  { id: "data-engineer", title: "数据工程师", description: "负责数据管道、ETL、数据仓库建设与治理。", requirements: ["熟悉 Python / SQL", "掌握 Spark / Flink / Airflow", "具备数仓建模与数据治理经验"] },
  { id: "data-analyst", title: "数据分析师", description: "负责业务数据分析、报表与洞察驱动决策。", requirements: ["精通 SQL", "熟练使用 Python/Excel/Tableau", "2年以上业务分析经验"] },
  { id: "nlp", title: "NLP 算法工程师", description: "负责自然语言处理、文本挖掘与智能对话系统。", requirements: ["熟悉 NLP / LLM", "掌握 PyTorch / Transformers", "有对话系统或知识图谱经验"] },
  { id: "cv", title: "计算机视觉工程师", description: "负责图像识别、目标检测与视频分析。", requirements: ["熟悉 OpenCV / PyTorch", "掌握目标检测 / 分割算法", "有模型部署与加速经验"] },
  // 前端 / 客户端
  { id: "frontend", title: "资深前端工程师", description: "负责企业级前端架构与数据可视化体验。", requirements: ["精通 React 与 TypeScript", "掌握前端工程化与性能优化", "具有复杂中后台项目经验"] },
  { id: "fe-junior", title: "前端开发工程师", description: "负责产品页面开发、组件库维护与交互实现。", requirements: ["熟悉 React / Vue", "掌握 HTML5 / CSS3 / JavaScript", "1年以上前端开发经验"] },
  { id: "mobile", title: "移动端开发工程师", description: "负责 iOS/Android 客户端应用开发与维护。", requirements: ["熟悉 Swift / Kotlin", "掌握 Flutter 或 React Native", "2年以上移动端开发经验"] },
  // 产品 / 设计 / 运营
  { id: "product", title: "高级产品经理", description: "负责 AI 招聘产品规划、需求分析与交付。", requirements: ["4年以上 B 端产品经验", "具备业务建模与数据分析能力", "熟悉 AI 产品落地流程"] },
  { id: "pm-junior", title: "初级产品经理", description: "负责需求文档撰写、竞品分析与迭代跟进。", requirements: ["1年以上产品经验", "熟练 Axure/Figma 原型设计", "具备用户调研与数据分析能力"] },
  { id: "designer", title: "UI/UX 设计师", description: "负责产品界面设计、交互设计与设计系统建设。", requirements: ["精通 Figma/Sketch", "有 B 端或数据类产品设计经验", "熟悉设计系统搭建与交付"] },
  // 测试 / QA / 安全
  { id: "qa", title: "测试工程师", description: "负责功能测试、自动化测试与质量保障体系建设。", requirements: ["熟悉测试方法论", "掌握 Selenium / Pytest 等自动化框架", "具备 CI/CD 集成测试经验"] },
  { id: "security", title: "信息安全工程师", description: "负责安全评估、漏洞挖掘与安全体系搭建。", requirements: ["熟悉 Web 安全 / 渗透测试", "掌握安全编码规范", "具备漏洞响应与合规经验"] },
  // 管理 / 售前
  { id: "tech-manager", title: "技术经理 / 技术总监", description: "负责技术团队管理与技术战略规划。", requirements: ["8年以上开发经验，3年以上管理经验", "具备架构设计与技术选型能力", "擅长团队建设与跨部门协作"] },
  { id: "presales", title: "售前解决方案架构师", description: "负责客户需求沟通、方案设计与技术 POC。", requirements: ["5年以上技术背景", "熟悉云计算 / 大数据 / AI 方案", "具有行业解决方案交付经验"] },
  // 通用
  { id: "intern", title: "技术实习生", description: "参与产品迭代、编码与文档编写。", requirements: ["计算机相关专业在读", "掌握至少一门编程语言", "具有良好的学习能力"] },
];

// ── Scoring calibration ──────────────────────────────────────────────────
const _SCORING_SYSTEM_PROMPT = `你是资深招聘评估专家。请根据目标岗位要求和候选人简历，进行客观量化的人岗匹配评估。

## 评分规则（0-100）
- 90-100: 卓越匹配 — 技能、经验、学历几乎全覆盖岗位要求，可直接发 offer
- 75-89: 优秀匹配 — 核心技能高度吻合，少量次要要求未覆盖
- 60-74: 良好匹配 — 基础能力匹配，1-2 项关键技能需补强
- 40-59: 待观察 — 部分相关经验但不直接对口，需要进一步考察
- 20-39: 差距较大 — 技能关联度低，需较长时间培养
- 0-19: 严重不匹配 — 与岗位要求几乎无关

## 各维度评分指南
- technical: 技术栈是否对口的程度 (0-100)
- experience: 项目经验和年资是否满足要求 (0-100)
- collaboration: 团队协作、沟通、项目管理能力 (0-100)
- education: 学历与专业匹配度 (0-100)
- softSkills: 学习能力、解决问题、领导力等软技能 (0-100)
- experienceMatch.relevance: 过往行业/业务的相关性 (0-100)
- experienceMatch.alignment: 职级/角色的对标程度 (0-100)

## 关键原则
1. 必须基于简历事实，不要编造信息
2. 无对应证据的维度必须标记证据不足，不得默认给中等分
3. 最终 score、技能命中和缺口由确定性规则结果锁定；模型只生成自然语言解释和辅助维度分析
4. skillGaps 列出简历中确实缺少的关键技能，不要写简历中已有的
5. highlights 总结2-3条核心匹配点

所有文本必须使用简体中文。只返回 JSON，不要输出其他内容。`;

function _scoringUserPrompt(job: typeof jobs[number], resumeText: string) {
  return `岗位名称：${job.title}
岗位描述：${job.description}
岗位要求：${job.requirements.join("；")}

候选人简历：
${resumeText}

请按照评分规则进行客观评估，返回完整的 JSON。`;
}

// ── Auto job matching from parsed resume fields ─────────────────────────
function matchResumeToJobs(skills: string[], experience: string): { jobId: string; jobTitle: string; score: number }[] {
  const evidence = [`核心技能：${skills.join("、")}`, experience].filter(Boolean).join("\n");
  return jobs
    .map((job) => ({
      jobId: job.id,
      jobTitle: job.title,
      score: evaluateRequiredSkillCoverage(roleRequirementsFor(job.id, job.title), evidence).score,
    }))
    .sort((a, b) => b.score - a.score || a.jobId.localeCompare(b.jobId));
}

const upload = multer({
  storage: multer.memoryStorage(),
  limits: { fileSize: 10 * 1024 * 1024 },
  fileFilter: (_req, file, cb) => {
    const allowed = [
      "application/pdf",
      "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
      "application/msword",
      "text/plain",
      "text/markdown",
      "image/png",
      "image/jpeg",
      "image/webp",
      "image/bmp",
      "image/tiff",
    ];
    cb(null, allowed.includes(file.mimetype) || /\.(pdf|docx?|txt|md|png|jpe?g|webp|bmp|tiff?)$/i.test(file.originalname));
  },
});

type AssessmentOutcome = {
  decision: "hired" | "offered" | "rejected" | "withdrawn" | "pending";
  binaryOutcome: 0 | 1 | null;
  observedAt: string;
  source: "ats_import" | "hr_manual" | "api_sync";
  recordedAt: string;
};

type Assessment = {
  id: string; createdAt: string; jobId: string; jobTitle: string; candidateName?: string;
  candidateId?: string;
  ownerUserId?: number | null;
  score: number; matchLevel: string; radar: Record<string, number>;
  experienceMatch: { relevance: number; alignment: number }; skillGaps: string[]; highlights: string[];
  recommendation?: string;
  matching?: MatchCoverageResult;
  scoreSource?: string;
  scoreLocked?: boolean;
  evaluationSource?: string;
  resumeParse?: {
    parser?: string;
    pageCount?: number;
    ocrApplied?: boolean;
    ocrPages?: number[];
    layout?: string;
    qualityStatus?: string;
    qualityScore?: number;
    warnings?: string[];
  };
  outcome?: AssessmentOutcome;
};
const assessmentSamples=():Assessment[]=>[
  {id:"sample-shenyuan",createdAt:new Date(Date.now()-35*60000).toISOString(),jobId:"java",jobTitle:"Java 开发工程师",candidateName:"沈予安",ownerUserId:null,score:88,matchLevel:"样本 · 优秀匹配",radar:{technical:90,experience:86,collaboration:84,education:80,softSkills:85},experienceMatch:{relevance:90,alignment:86},skillGaps:["分布式事务","可观测性"],highlights:["Spring Boot / MySQL / Redis 覆盖 Java 岗核心栈","有履约域性能优化与灰度发布证据"]},
  {id:"sample-hanmuchuan",createdAt:new Date(Date.now()-75*60000).toISOString(),jobId:"data-engineer",jobTitle:"数据工程师",candidateName:"韩沐川",ownerUserId:null,score:91,matchLevel:"样本 · 卓越匹配",radar:{technical:93,experience:90,collaboration:83,education:90,softSkills:84},experienceMatch:{relevance:94,alignment:90},skillGaps:["实时数仓","Flink 生产实践"],highlights:["Spark / Hive / Airflow 覆盖数仓主链路","有质量规则与口径治理的落地证据"]},
  {id:"sample-guzhiheng",createdAt:new Date(Date.now()-130*60000).toISOString(),jobId:"fe-junior",jobTitle:"前端开发工程师",candidateName:"顾知衡",ownerUserId:null,score:86,matchLevel:"样本 · 优秀匹配",radar:{technical:88,experience:82,collaboration:88,education:78,softSkills:86},experienceMatch:{relevance:87,alignment:84},skillGaps:["E2E 测试","微前端"],highlights:["React / Vue / TypeScript 均有交付证据","具备中后台组件化与首屏优化经历"]},
];
const history: Assessment[] = [];
// Local development reads ../data. Containers can point this at a read-only
// reference-data mount and keep mutable state in a separate persistent volume.
const projectRoot = process.env.TALENTMATCH_PROJECT_ROOT || path.resolve(process.cwd(), "..");
const runtimeDataDir = process.env.TALENTMATCH_RUNTIME_DIR || path.join(process.cwd(), "data");
const hrStatePath = path.join(runtimeDataDir, "hr_state.json");
const databasePath = path.join(runtimeDataDir, "talentmatch.sqlite");
mkdirSync(path.dirname(databasePath),{recursive:true});
const database=new DatabaseSync(databasePath);

function authUserId(req: express.Request | { authUser?: Record<string, unknown> } | null | undefined): number | null {
  const raw = (req as any)?.authUser || {};
  const id = Number(raw.id ?? raw.user_id);
  // Reject null/undefined/0 — Number(null)===0 would otherwise look "valid".
  return Number.isFinite(id) && id > 0 ? id : null;
}

function hrStateFileFor(userId: number | null | undefined): string {
  const id = Number(userId);
  // Never fall back to the legacy shared hr_state.json (seeded demo pool).
  // Invalid ids land in an isolated empty bucket instead of leaking global data.
  if (!Number.isFinite(id) || id <= 0) {
    return path.join(runtimeDataDir, "hr_state_u0.json");
  }
  return path.join(runtimeDataDir, `hr_state_u${id}.json`);
}

/** Shared talent-library candidates and assessments (all logged-in users). */
const sharedCandidatesPath = path.join(runtimeDataDir, "hr_candidates_shared.json");
let sharedCandidatesReady: Promise<void> | null = null;

async function ensureSharedCandidatesMigrated() {
  if (sharedCandidatesReady) return sharedCandidatesReady;
  sharedCandidatesReady = (async () => {
    try {
      await fs.access(sharedCandidatesPath);
      return;
    } catch {}
    const byId = new Map<string, Record<string, any>>();
    const mergeList = (list: unknown) => {
      if (!Array.isArray(list)) return;
      for (const item of list) {
        if (!item || typeof item !== "object") continue;
        const id = String((item as any).id || "").trim();
        if (!id) continue;
        const prev = byId.get(id) || {};
        byId.set(id, { ...prev, ...(item as Record<string, any>) });
      }
    };
    try {
      const files = await fs.readdir(runtimeDataDir);
      for (const file of files) {
        if (!/^hr_state(_u\d+)?\.json$/.test(file)) continue;
        try {
          const raw = JSON.parse(await fs.readFile(path.join(runtimeDataDir, file), "utf8"));
          mergeList(raw?.candidates);
        } catch {}
      }
    } catch {}
    await fs.mkdir(path.dirname(sharedCandidatesPath), { recursive: true });
    await fs.writeFile(
      sharedCandidatesPath,
      JSON.stringify({ candidates: [...byId.values()], updatedAt: new Date().toISOString() }, null, 2),
      "utf8",
    );
  })();
  return sharedCandidatesReady;
}

async function readSharedCandidates(): Promise<Array<Record<string, any>>> {
  await ensureSharedCandidatesMigrated();
  try {
    const raw = JSON.parse(await fs.readFile(sharedCandidatesPath, "utf8"));
    const list = Array.isArray(raw?.candidates) ? raw.candidates : Array.isArray(raw) ? raw : [];
    return list.filter((item: any) => item && typeof item === "object" && item.id);
  } catch {
    return [];
  }
}

async function readDeletedCandidateIds(): Promise<string[]> {
  await ensureSharedCandidatesMigrated();
  try {
    const raw = JSON.parse(await fs.readFile(sharedCandidatesPath, "utf8"));
    return Array.isArray(raw?.deletedCandidateIds) ? raw.deletedCandidateIds.map(String).filter(Boolean) : [];
  } catch {
    return [];
  }
}

async function writeSharedCandidates(candidates: Array<Record<string, any>>, extra?: { deletedCandidateIds?: string[] }) {
  await fs.mkdir(path.dirname(sharedCandidatesPath), { recursive: true });
  const liveIds = new Set((candidates || []).map((item) => String(item?.id || "").trim()).filter(Boolean));
  const deletedCandidateIds = Array.from(new Set([
    ...(extra?.deletedCandidateIds ?? await readDeletedCandidateIds()),
  ])).filter((id) => id && !liveIds.has(id));
  await fs.writeFile(
    sharedCandidatesPath,
    JSON.stringify({ candidates: candidates || [], deletedCandidateIds, updatedAt: new Date().toISOString() }, null, 2),
    "utf8",
  );
}

function debugHrLog(message: string, data: Record<string, unknown>) {
  // #region agent log
  try {
    const line = JSON.stringify({
      sessionId: "acfb03",
      runId: "hr-scope",
      hypothesisId: "C4",
      location: "server.ts:hrState",
      message,
      data,
      timestamp: Date.now(),
    }) + "\n";
    fs.appendFile(path.resolve(process.cwd(), "..", "debug-acfb03.log"), line).catch(() => {});
  } catch {}
  // #endregion
}

function debugUnifyLog(hypothesisId: string, location: string, message: string, data: Record<string, unknown>) {
  // #region agent log
  try {
    const runId = typeof data.runId === "string" ? String(data.runId) : "unify-db";
    const line = JSON.stringify({
      sessionId: "ac4de3",
      runId,
      hypothesisId,
      location,
      message,
      data,
      timestamp: Date.now(),
    }) + "\n";
    const targets = [
      path.join(projectRoot, "debug-ac4de3.log"),
      path.join(projectRoot, ".cursor", "debug-ac4de3.log"),
      path.join(projectRoot, "debug-21fbcb.log"),
    ];
    for (const target of targets) fs.appendFile(target, line).catch(() => {});
  } catch {}
  // #endregion
}

function debugSessionLog(hypothesisId: string, location: string, message: string, data: Record<string, unknown>) {
  // #region agent log
  try {
    const line = JSON.stringify({
      sessionId: "21fbcb",
      runId: typeof data.runId === "string" ? String(data.runId) : "post-fix",
      hypothesisId,
      location,
      message,
      data,
      timestamp: Date.now(),
    }) + "\n";
    const targets = [
      path.join(projectRoot, "debug-21fbcb.log"),
      path.join(projectRoot, ".cursor", "debug-21fbcb.log"),
    ];
    for (const target of targets) fs.appendFile(target, line).catch(() => {});
  } catch {}
  // #endregion
}

// ── Schema: version-aware caching ───────────────────────────────────────────
// Drop+recreate to add dataset_version column (no existing data to preserve)
database.exec("DROP TABLE IF EXISTS trend_snapshots");
database.exec(`CREATE TABLE trend_snapshots (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  job_id TEXT NOT NULL,
  dataset_version TEXT NOT NULL DEFAULT '',
  data_source TEXT NOT NULL DEFAULT 'java-service',
  fetched_at TEXT NOT NULL,
  payload_json TEXT NOT NULL
)`);
database.exec("CREATE UNIQUE INDEX IF NOT EXISTS idx_trend_version ON trend_snapshots (job_id, dataset_version)");
database.exec(`CREATE TABLE IF NOT EXISTS job_fit_cache (
  candidate_id TEXT NOT NULL,
  job_id TEXT NOT NULL,
  job_title TEXT NOT NULL,
  score INTEGER NOT NULL,
  recommended INTEGER NOT NULL DEFAULT 0,
  resume_fingerprint TEXT NOT NULL DEFAULT '',
  source TEXT NOT NULL DEFAULT 'rules',
  payload_json TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  PRIMARY KEY (candidate_id, job_id)
)`);
const loadJobFitCache = database.prepare(
  "SELECT payload_json, resume_fingerprint, updated_at FROM job_fit_cache WHERE candidate_id = ? ORDER BY recommended DESC, score DESC, job_title ASC"
);
const replaceJobFitCache = database.prepare(
  "INSERT OR REPLACE INTO job_fit_cache (candidate_id, job_id, job_title, score, recommended, resume_fingerprint, source, payload_json, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)"
);
const clearJobFitCache = database.prepare("DELETE FROM job_fit_cache WHERE candidate_id = ?");

const CACHE_TTL_MS = 5 * 60 * 1000; // 5-minute cache TTL
const TREND_TIMEOUT_MS = 20000;     // Java trend fetch timeout
const INSIGHT_TIMEOUT_MS = 3000;    // AI insight timeout (non-critical)

// ── In-flight request dedup map ──
const inflightRequests = new Map<string, Promise<any>>();

const latestTrend = database.prepare(
  "SELECT payload_json, fetched_at, dataset_version, data_source FROM trend_snapshots WHERE job_id = ? ORDER BY id DESC LIMIT 1"
);
const saveTrend = database.prepare(
  "INSERT OR REPLACE INTO trend_snapshots (job_id, dataset_version, data_source, fetched_at, payload_json) VALUES (?, ?, ?, ?, ?)"
);
const deleteTrendCache = database.prepare("DELETE FROM trend_snapshots WHERE job_id = ?");

function skillTrendsMtimeMs() {
  try {
    return statSync(path.join(projectRoot, "data", "kg", "skill_trends.csv")).mtimeMs;
  } catch {
    return 0;
  }
}
type HrState = {
  candidates:Array<Record<string,any>>;
  interviews:Array<Record<string,any>>;
  jobs:Array<Record<string,any>>;
  favorites:string[];
  interviewTags?:Array<Record<string,any>>;
  notifications?:Array<Record<string,any>>;
  developmentPlans?:Array<Record<string,any>>;
};
// ── Write lock to prevent concurrent hr_state.json writes ──
let writeLock = Promise.resolve();
function lockedWrite(fn:()=>Promise<void>){writeLock=writeLock.then(fn,fn);return writeLock}
const initialHrState:HrState = {
  candidates:[
    {id:"demo-shenyuan",name:"沈予安",email:"yuan.shen@example.com",phone:"138****2618",stage:"已评估",skills:["Java","Spring Boot","MySQL","Redis","微服务"],experienceYears:4,education:"本科",projectScore:88,collaborationScore:84,createdAt:new Date().toISOString()},
    {id:"demo-hanmuchuan",name:"韩沐川",email:"muchuan.han@example.com",phone:"139****7731",stage:"待面试",skills:["Python","SQL","Spark","Airflow","Hive"],experienceYears:6,education:"硕士",projectScore:92,collaborationScore:83,createdAt:new Date().toISOString()},
    {id:"demo-guzhiheng",name:"顾知衡",email:"zhiheng.gu@example.com",phone:"137****9042",stage:"已评估",skills:["React","TypeScript","Vue","Vite","CSS"],experienceYears:3,education:"本科",projectScore:86,collaborationScore:88,createdAt:new Date().toISOString()},
  ],
  interviews:[{id:"interview-1",candidateId:"demo-hanmuchuan",candidateName:"韩沐川",jobId:"data-engineer",jobTitle:"数据工程师",title:"韩沐川 · 技术一面",startsAt:new Date(Date.now()+86400000).toISOString(),endsAt:new Date(Date.now()+86400000+3600000).toISOString(),timezone:"Asia/Shanghai",format:"视频",customFormat:"",location:"",meetingUrl:"",recruiterOwner:"王悦",coordinator:"李欣",interviewers:["数据面试官"],round:"技术一面",customRound:"",status:"scheduled",priority:"重要",customPriority:"",tagIds:[],focusAreas:["数仓建模","数据质量"],questions:[],internalNotes:"",candidateNotes:"",contactStatus:"not_contacted",reminderMinutes:30,isPinned:false,createdAt:new Date(Date.now()-86400000).toISOString(),updatedAt:new Date().toISOString()}],
  jobs:[],
  favorites:[],
  interviewTags:[
    {id:"tag-priority",name:"重点",color:"#f59e0b",createdAt:new Date().toISOString()},
    {id:"tag-tech",name:"技术面",color:"#3b82f6",createdAt:new Date().toISOString()},
    {id:"tag-hr",name:"HR面",color:"#10b981",createdAt:new Date().toISOString()},
    {id:"tag-review",name:"需复核",color:"#ef4444",createdAt:new Date().toISOString()},
    {id:"tag-urgent",name:"紧急",color:"#dc2626",createdAt:new Date().toISOString()},
  ],
  notifications:[],
  developmentPlans:[],
};
const emptyHrState=():HrState=>({
  candidates:[],
  interviews:[],
  jobs:[],
  favorites:[],
  interviewTags:(initialHrState.interviewTags||[]).map(tag=>({...tag})),
  notifications:[],
  developmentPlans:[],
});
async function readHrState(userId?: number | null):Promise<HrState>{
  const filePath=hrStateFileFor(userId);
  const scoped=Number.isFinite(Number(userId)) && Number(userId) > 0;
  const sharedCandidates=await readSharedCandidates();
  try{
    const raw=JSON.parse(await fs.readFile(filePath,"utf8"));
    const base=emptyHrState();
    // Candidates are always shared; per-user files keep favorites/interviews/jobs/plans only.
    const saved={...base,...raw,favorites:Array.isArray(raw.favorites)?raw.favorites:[],candidates:sharedCandidates.map((c:any)=>({...c})),interviewTags:raw.interviewTags||base.interviewTags||[],notifications:raw.notifications||base.notifications||[],developmentPlans:Array.isArray(raw.developmentPlans)?raw.developmentPlans:[]};
    saved.interviews=(saved.interviews||[]).map((iv:any)=>normalizeInterview(iv,saved.candidates));
    saved.notifications=buildNotifications(saved.interviews,saved.candidates,saved.notifications);
    debugHrLog("readHrState ok",{userId:userId??null,file:path.basename(filePath),candidateCount:(saved.candidates||[]).length,scoped,shared:true});
    return saved;
  }catch{
    const saved=emptyHrState();
    saved.candidates=sharedCandidates.map((c:any)=>({...c}));
    saved.interviews=(saved.interviews||[]).map((iv:any)=>normalizeInterview(iv,saved.candidates));
    debugHrLog("readHrState miss/empty",{userId:userId??null,file:path.basename(filePath),scoped,sharedCandidateCount:sharedCandidates.length});
    return saved;
  }
}
async function writeHrState(state:HrState,userId?: number | null, options?: { persistCandidates?: boolean }){
  const filePath=hrStateFileFor(userId);
  await fs.mkdir(path.dirname(filePath),{recursive:true});
  if(options?.persistCandidates){
    await writeSharedCandidates(state.candidates||[]);
  }
  // Never re-isolate candidates into per-user files.
  const perUser={...state,candidates:[]};
  await fs.writeFile(filePath,JSON.stringify(perUser,null,2),"utf8");
  debugHrLog("writeHrState",{userId:userId??null,file:path.basename(filePath),candidateCount:(state.candidates||[]).length,persistCandidates:!!options?.persistCandidates});
}

// ── Interview normalizer: convert legacy fields to new structure ────────────
const STATUS_MAP:Record<string,string>={"待进行":"scheduled","待安排":"pending","已安排":"scheduled","进行中":"in_progress","已完成":"completed","已取消":"cancelled"};
function normalizeInterview(raw:Record<string,any>,candidates:Array<Record<string,any>>):Record<string,any>{
  const candidate=candidates.find(c=>c.id===raw.candidateId)||{name:raw.candidateName||"匿名候选人"};
  const now=new Date().toISOString();
  // merge legacy scheduledAt / single interviewer / tags / notes
  const startsAt=raw.startsAt||raw.scheduledAt||now;
  const endsAt=raw.endsAt||(raw.startsAt?new Date(new Date(raw.startsAt).getTime()+3600000).toISOString():new Date(Date.now()+3600000).toISOString());
  const interviewers=Array.isArray(raw.interviewers)&&raw.interviewers.length?raw.interviewers:(raw.interviewer?[raw.interviewer]:["待分配"]);
  const tagIds=Array.isArray(raw.tagIds)?raw.tagIds:Array.isArray(raw.tags)?[]:[];
  return {
    id:raw.id||crypto.randomUUID(),
    candidateId:raw.candidateId||"",
    candidateName:candidate.name||raw.candidateName||"匿名候选人",
    jobId:raw.jobId||"",
    jobTitle:raw.jobTitle||"待定岗位",
    title:raw.title||`${candidate.name||raw.candidateName||"候选人"} · ${raw.round||raw.jobTitle||"面试"}`,
    startsAt, endsAt,
    timezone:raw.timezone||"Asia/Shanghai",
    format:raw.format||"视频",
    customFormat:raw.customFormat||"",
    location:raw.location||"",
    meetingUrl:raw.meetingUrl||"",
    recruiterOwnerId:raw.recruiterOwnerId??null,
    recruiterOwner:raw.recruiterOwner||raw.owner||"待分配",
    coordinatorId:raw.coordinatorId??null,
    coordinator:raw.coordinator||"",
    interviewerIds:Array.isArray(raw.interviewerIds)?raw.interviewerIds.map(Number).filter(Number.isFinite):[],
    interviewers,
    round:raw.round||"初试",
    customRound:raw.customRound||"",
    status:STATUS_MAP[raw.status]||raw.status||"scheduled",
    priority:raw.priority||"普通",
    customPriority:raw.customPriority||"",
    tagIds,
    focusAreas:Array.isArray(raw.focusAreas)?raw.focusAreas:[],
    questions:Array.isArray(raw.questions)?raw.questions:[],
    internalNotes:raw.internalNotes||raw.notes||"",
    candidateNotes:raw.candidateNotes||"",
    contactStatus:raw.contactStatus||"not_contacted",
    reminderMinutes:typeof raw.reminderMinutes==="number"?raw.reminderMinutes:30,
    isPinned:Boolean(raw.isPinned),
    createdAt:raw.createdAt||now,
    updatedAt:raw.updatedAt||now,
  };
}

// ── Generate notifications from interviews ──────────────────────────────────
function buildNotifications(interviews:Array<Record<string,any>>,candidates:Array<Record<string,any>>,existing:Array<Record<string,any>>):Array<Record<string,any>>{
  const now=Date.now();
  const upcoming=interviews.filter(iv=>{
    const s=STATUS_MAP[iv.status]||iv.status;
    return s==="scheduled"||s==="in_progress";
  });
  return upcoming.map(iv=>{
    const startsAt=new Date(iv.startsAt||iv.scheduledAt||0).getTime();
    const diff=startsAt-now;
    const isSoon=diff>0&&diff<3600000; // within 1 hour
    const existingNote=existing.find(n=>n.target?.interviewId===iv.id);
    return {
      id:existingNote?.id||`notif-${iv.id}`,
      type:"interview" as const,
      title:isSoon?`即将开始：${iv.candidateName} ${iv.round||""}`.trim():`面试安排：${iv.candidateName}`,
      detail:`${iv.jobTitle||""} · ${new Date(iv.startsAt||iv.scheduledAt).toLocaleString("zh-CN",{month:"2-digit",day:"2-digit",hour:"2-digit",minute:"2-digit",hour12:false})}`,
      time:iv.updatedAt||iv.createdAt||new Date().toISOString(),
      readAt:existingNote?.readAt||null,
      target:{page:"interviews",interviewId:iv.id,candidateId:iv.candidateId},
    };
  });
}

function parseCsvLine(line: string): string[] {
  const result: string[] = [];
  let current = "";
  let inQuotes = false;
  for (let i = 0; i < line.length; i++) {
    const ch = line[i];
    if (ch === "\"") {
      if (inQuotes && line[i + 1] === "\"") { current += "\""; i++; }
      else inQuotes = !inQuotes;
    } else if (ch === "," && !inQuotes) {
      result.push(current.trim()); current = "";
    } else {
      current += ch;
    }
  }
  result.push(current.trim());
  return result;
}

async function localEvolution(jobId: string) {
  const [trendText, jobText] = await Promise.all([
    fs.readFile(path.join(projectRoot, "data", "evolution.csv"), "utf8"),
    fs.readFile(path.join(projectRoot, "data", "jobs.csv"), "utf8"),
  ]);
  const trendLines = trendText.trim().split(/\r?\n/).slice(1);
  const trendRows = trendLines.map(line => {
    const fields = parseCsvLine(line);
    return { jobId: fields[0] || "", period: fields[1] || "", skill: fields[2] || "", demand: Number(fields[3]) || 0, sourceCount: 1 };
  });
  const jobLines = jobText.trim().split(/\r?\n/).slice(1);
  const jobRows = jobLines.map(line => {
    const fields = parseCsvLine(line);
    return { roleId: fields[0] || "", role: fields[1] || "", recordCount: trendRows.filter(row => row.jobId === fields[0]).length };
  });
  const selected = trendRows.filter(row => row.jobId === jobId);
  const selectedRole = jobRows.find(row => row.roleId === jobId);
  return {
    title: selectedRole?.role || "所选岗位",
    jobId,
    roleOptions: jobRows,
    series: selected,
    seriesCount: selected.length,
    source: "data/evolution.csv",
    isEmpty: selected.length === 0,
    emptyReason: selected.length === 0 ? `“${selectedRole?.role || jobId}”暂无本地趋势数据，请刷新数据源或选择其他岗位。` : undefined,
  };
}
async function captureTalentVector(candidate:Record<string,any>,token?:string|null){
  try{
    const headers:Record<string,string>={"Content-Type":"application/json"};
    if(token)headers.Authorization=`Bearer ${token}`;
    const response=await fetch(`${process.env.STORAGE_API_URL||"http://127.0.0.1:8080"}/api/talent-vectors/upsert`,{
      method:"POST",
      headers,
      body:JSON.stringify(candidate),
      signal:AbortSignal.timeout(8000),
    });
    if(!response.ok)return {status:"unavailable",httpStatus:response.status};
    const data=await response.json().catch(()=>({}));
    return {status:"stored",embeddingSource:data.embeddingSource||"unknown"};
  }catch{
    return {status:"unavailable"};
  }
}

let crawlerState = { status:"idle", startedAt:"", finishedAt:"", message:"尚未执行采集", pid:0 };
let runtimeAi = { provider:process.env.AI_PROVIDER||"google", model:process.env.GEMINI_MODEL||"gemini-2.5-flash", baseUrl:process.env.AI_BASE_URL||"", apiKey:process.env.GEMINI_API_KEY||"" };

const clamp = (value: unknown, fallback = 80) => {
  const n = Number(value);
  // Number(undefined)=NaN, Number(null)=0, Number(0)=0
  // Must NOT use || because 0 is a valid score (0 || 80 = 80 — bug!)
  if (!Number.isFinite(n)) return fallback;
  return Math.max(0, Math.min(100, n));
};
const normalize = (value: any, job: typeof jobs[number], ownerUserId?: number | null): Assessment => ({
  id: crypto.randomUUID(), createdAt: new Date().toISOString(), jobId: job.id, jobTitle: job.title,
  candidateName: typeof value.candidateName === "string" ? value.candidateName : undefined,
  candidateId: typeof value.candidateId === "string" && value.candidateId ? value.candidateId : undefined,
  ownerUserId: ownerUserId ?? (Number.isFinite(Number(value.ownerUserId)) ? Number(value.ownerUserId) : null),
  score: clamp(value.score), matchLevel: String(value.matchLevel || "良好匹配"),
  radar: {
    technical: clamp(value.radar?.technical), experience: clamp(value.radar?.experience),
    collaboration: clamp(value.radar?.collaboration), education: clamp(value.radar?.education), softSkills: clamp(value.radar?.softSkills),
  },
  experienceMatch: { relevance: clamp(value.experienceMatch?.relevance), alignment: clamp(value.experienceMatch?.alignment) },
  skillGaps: Array.isArray(value.skillGaps) ? value.skillGaps.slice(0, 5).map(String) : [],
  highlights: Array.isArray(value.highlights) ? value.highlights.slice(0, 5).map(String) : [],
  recommendation: typeof value.recommendation === "string" ? value.recommendation : undefined,
  matching: value.matching && typeof value.matching === "object" ? value.matching as MatchCoverageResult : undefined,
  scoreSource: typeof value.scoreSource === "string" ? value.scoreSource : undefined,
  scoreLocked: value.scoreLocked === true,
  evaluationSource: typeof value.evaluationSource === "string" ? value.evaluationSource : undefined,
  resumeParse: value.resumeParse && typeof value.resumeParse === "object" ? {
    parser: String(value.resumeParse.parser || "unknown"),
    pageCount: Number.isFinite(Number(value.resumeParse.pageCount)) ? Number(value.resumeParse.pageCount) : undefined,
    ocrApplied: typeof value.resumeParse.ocrApplied === "boolean" ? value.resumeParse.ocrApplied : undefined,
    ocrPages: Array.isArray(value.resumeParse.ocrPages) ? value.resumeParse.ocrPages.map(Number).filter(Number.isFinite) : [],
    layout: String(value.resumeParse.layout || "unknown"),
    qualityStatus: String(value.resumeParse.qualityStatus || "needs_review"),
    qualityScore: Number.isFinite(Number(value.resumeParse.qualityScore)) ? Number(value.resumeParse.qualityScore) : undefined,
    warnings: Array.isArray(value.resumeParse.warnings) ? value.resumeParse.warnings.map(String).slice(0, 20) : [],
  } : undefined,
  outcome: value.outcome && typeof value.outcome === "object" ? value.outcome : undefined,
});

const sharedAssessmentsPath = path.join(runtimeDataDir, "assessments_shared.json");
let sharedAssessmentsLoaded = false;

function assessmentsForUser(userId: number | null | undefined): Assessment[] {
  if (!Number.isFinite(Number(userId))) return [];
  return history;
}

function assessmentDedupeKey(item: { id?: string; candidateId?: string; jobId?: string }) {
  const candidateId = String(item.candidateId || "").trim();
  const jobId = String(item.jobId || "").trim();
  if (candidateId && jobId) return `${candidateId}::${jobId}`;
  return String(item.id || "").replace(/-u\d+$/, "");
}

function hydrateAssessment(item: any, fallbackOwner: number | null): Assessment | null {
  if (!item?.id) return null;
  return {
    id: String(item.id).replace(/-u\d+$/, ""),
    createdAt: String(item.createdAt || new Date().toISOString()),
    jobId: String(item.jobId || ""),
    jobTitle: String(item.jobTitle || ""),
    candidateName: item.candidateName ? String(item.candidateName) : undefined,
    candidateId: item.candidateId ? String(item.candidateId) : undefined,
    ownerUserId: Number.isFinite(Number(item.ownerUserId)) ? Number(item.ownerUserId) : fallbackOwner,
    score: clamp(item.score),
    matchLevel: String(item.matchLevel || "良好匹配"),
    radar: {
      technical: clamp(item.radar?.technical),
      experience: clamp(item.radar?.experience),
      collaboration: clamp(item.radar?.collaboration),
      education: clamp(item.radar?.education),
      softSkills: clamp(item.radar?.softSkills),
    },
    experienceMatch: {
      relevance: clamp(item.experienceMatch?.relevance),
      alignment: clamp(item.experienceMatch?.alignment),
    },
    skillGaps: Array.isArray(item.skillGaps) ? item.skillGaps.slice(0, 5).map(String) : [],
    highlights: Array.isArray(item.highlights) ? item.highlights.slice(0, 5).map(String) : [],
    recommendation: typeof item.recommendation === "string" ? item.recommendation : undefined,
    matching: item.matching && typeof item.matching === "object" ? item.matching as MatchCoverageResult : undefined,
    scoreSource: typeof item.scoreSource === "string" ? item.scoreSource : undefined,
    scoreLocked: item.scoreLocked === true,
    evaluationSource: typeof item.evaluationSource === "string" ? item.evaluationSource : undefined,
    resumeParse: item.resumeParse && typeof item.resumeParse === "object" ? {
      parser: String(item.resumeParse.parser || "unknown"),
      pageCount: Number.isFinite(Number(item.resumeParse.pageCount)) ? Number(item.resumeParse.pageCount) : undefined,
      ocrApplied: typeof item.resumeParse.ocrApplied === "boolean" ? item.resumeParse.ocrApplied : undefined,
      ocrPages: Array.isArray(item.resumeParse.ocrPages) ? item.resumeParse.ocrPages.map(Number).filter(Number.isFinite) : [],
      layout: String(item.resumeParse.layout || "unknown"),
      qualityStatus: String(item.resumeParse.qualityStatus || "needs_review"),
      qualityScore: Number.isFinite(Number(item.resumeParse.qualityScore)) ? Number(item.resumeParse.qualityScore) : undefined,
      warnings: Array.isArray(item.resumeParse.warnings) ? item.resumeParse.warnings.map(String).slice(0, 20) : [],
    } : undefined,
    outcome: item.outcome && typeof item.outcome === "object" ? item.outcome : undefined,
  };
}

async function loadAssessmentsForUser(userId: number | null | undefined) {
  const id = Number(userId);
  if (!Number.isFinite(id) || id <= 0) return;
  if (sharedAssessmentsLoaded) return;
  sharedAssessmentsLoaded = true;
  const byKey = new Map<string, Assessment>();
  const ingest = (items: any[], fallbackOwner: number | null) => {
    if (!Array.isArray(items)) return;
    for (const raw of items) {
      const item = hydrateAssessment(raw, fallbackOwner);
      if (!item) continue;
      const key = assessmentDedupeKey(item);
      const prev = byKey.get(key);
      if (!prev || String(item.createdAt) > String(prev.createdAt) || (item.score > prev.score && String(item.createdAt) >= String(prev.createdAt))) {
        byKey.set(key, item);
      }
    }
  };
  try {
    const raw = JSON.parse(await fs.readFile(sharedAssessmentsPath, "utf8"));
    ingest(Array.isArray(raw?.items) ? raw.items : Array.isArray(raw) ? raw : [], null);
  } catch { /* first run */ }
  try {
    const files = await fs.readdir(runtimeDataDir);
    for (const file of files) {
      const matched = /^assessments_u(\d+)\.json$/.exec(file);
      if (!matched) continue;
      try {
        const raw = JSON.parse(await fs.readFile(path.join(runtimeDataDir, file), "utf8"));
        ingest(Array.isArray(raw?.items) ? raw.items : Array.isArray(raw) ? raw : [], Number(matched[1]));
      } catch {}
    }
  } catch {}
  history.length = 0;
  history.push(...[...byKey.values()].sort((a, b) => String(b.createdAt).localeCompare(String(a.createdAt))));
  await persistAssessmentsForUser(id);
}

async function persistAssessmentsForUser(userId: number | null | undefined) {
  const id = Number(userId);
  if (!Number.isFinite(id) || id <= 0) return;
  sharedAssessmentsLoaded = true;
  await fs.mkdir(runtimeDataDir, { recursive: true });
  await fs.writeFile(
    sharedAssessmentsPath,
    JSON.stringify({ items: history, updatedAt: new Date().toISOString() }, null, 2),
    "utf8",
  );
}

async function pushAssessment(assessment: Assessment) {
  history.unshift(assessment);
  if (history.length > 2000) history.length = 2000;
  await persistAssessmentsForUser(assessment.ownerUserId);
}

async function persistCandidateAssessment(
  userId: number | null,
  candidate: Record<string, any>,
  raw: any,
  job: { id: string; title: string; description?: string; requirements?: string[] },
) {
  const ownerUserId = Number.isFinite(Number(userId)) && Number(userId) > 0 ? Number(userId) : null;
  await loadAssessmentsForUser(ownerUserId);
  const assessment = normalize(
    { ...raw, candidateId: candidate.id, candidateName: candidate.name || raw.candidateName },
    job as (typeof jobs)[number],
    ownerUserId,
  );
  const idx = history.findIndex((item) => (
    Number(item.ownerUserId) === Number(ownerUserId)
    && item.candidateId === candidate.id
    && item.jobId === job.id
  ));
  if (idx >= 0) {
    assessment.id = history[idx].id;
    assessment.createdAt = history[idx].createdAt;
    history[idx] = assessment;
    await persistAssessmentsForUser(ownerUserId);
    return assessment;
  }
  await pushAssessment(assessment);
  return assessment;
}

function resolveArchiveJob(body: Record<string, any>) {
  const typedTitle = String(body.jobTitle || "").trim();
  return jobs.find((item) => item.id === body.jobId)
    || (typedTitle
      ? { id: `custom-${typedTitle}`, title: typedTitle, description: "HR 自定义目标岗位", requirements: ["结合候选人技能、经历、学历和项目证据进行综合判断"] }
      : null);
}

function withLockedCoverageRadar(assessment: Assessment | null | undefined) {
  if (!assessment) return null;
  const coverage = (assessment as any).matching;
  if (!coverage || typeof coverage.score !== "number") return assessment;
  const expectedRadar = radarFieldsFromCoverage(coverage, coverage.score);
  const radarTech = Number((assessment as any).radar?.technical);
  const relevance = Number((assessment as any).experienceMatch?.relevance);
  if (radarTech === expectedRadar.technical && relevance === coverage.score) return assessment;
  return lockAssessmentToCoverage(assessment, coverage) as Assessment;
}

function latestAssessmentForCandidate(owned: Assessment[], candidate: Record<string, any> | undefined | null) {
  if (!candidate) return null;
  const found = owned.find((item) => item.candidateId && item.candidateId === candidate.id)
    || owned.find((item) => (item.candidateName || "匿名候选人") === (candidate.name || "匿名候选人"))
    || null;
  return withLockedCoverageRadar(found);
}

function assessmentsForCandidate(owned: Assessment[], candidate: Record<string, any> | undefined | null): Assessment[] {
  if (!candidate) return [];
  const candidateId = String(candidate.id || "").trim();
  const candidateName = String(candidate.name || "匿名候选人").trim();
  return owned
    .filter((item) => {
      if (candidateId && item.candidateId && item.candidateId === candidateId) return true;
      if (candidateId && item.candidateId) return false;
      return (item.candidateName || "匿名候选人") === candidateName;
    })
    .map((item) => item)
    .sort((a, b) => String(b.createdAt).localeCompare(String(a.createdAt)));
}

function resumeFingerprint(text: string) {
  return `${createHash("sha1").update(String(text || "").trim()).digest("hex")}:graph-v4`;
}

function parseCachedJobFit(raw: unknown): GraphJobFit | null {
  if (!raw || typeof raw !== "object") return null;
  const item = raw as Record<string, unknown>;
  const jobId = String(item.jobId || "").trim();
  if (!jobId) return null;
  return coverageToJobFit({
    jobId,
    jobTitle: String(item.jobTitle || ""),
    score: Number(item.score) || 0,
    matched: Array.isArray(item.matched) ? item.matched.map(String) : [],
    gaps: Array.isArray(item.gaps) ? item.gaps.map(String) : [],
    requirements: Array.isArray(item.requirements) ? item.requirements.map(String) : [],
    source: item.source === "assessment" || item.source === "cache" ? item.source : "rules",
  });
}

function readJobFitCache(candidateId: string, fingerprint: string): GraphJobFit[] | null {
  const id = String(candidateId || "").trim();
  if (!id) return null;
  try {
    const rows = loadJobFitCache.all(id) as Array<{ payload_json: string; resume_fingerprint: string }>;
    if (!rows.length) return null;
    if (rows.some((row) => String(row.resume_fingerprint || "") !== fingerprint)) return null;
    const fits = rows.map((row) => parseCachedJobFit(JSON.parse(row.payload_json))).filter(Boolean) as GraphJobFit[];
    return fits.length ? fits : null;
  } catch {
    return null;
  }
}

function writeJobFitCache(candidateId: string, fingerprint: string, fits: GraphJobFit[]) {
  const id = String(candidateId || "").trim();
  if (!id) return;
  const now = new Date().toISOString();
  clearJobFitCache.run(id);
  for (const fit of fits) {
    replaceJobFitCache.run(
      id,
      fit.jobId,
      fit.jobTitle,
      fit.score,
      fit.recommended ? 1 : 0,
      fingerprint,
      fit.source,
      JSON.stringify(fit),
      now,
    );
  }
}

function coverageFitForJob(job: { id: string; title: string; requirements?: string[] }, resumeText: string): GraphJobFit {
  const coverage = evaluateRequiredSkillCoverage(roleRequirementsFor(job.id, job.title), resumeText);
  return coverageToJobFit({
    jobId: job.id,
    jobTitle: job.title,
    score: coverage.score,
    matched: coverage.matchedSkills.filter((item) => item.kind !== "preferred").map((item) => item.skill),
    gaps: coverage.missingSkills.map((item) => item.skill),
    requirements: job.requirements || [],
    source: "rules",
  });
}

function computeGraphJobFits(candidate: Record<string, any>, owned: Assessment[]): GraphJobFit[] {
  const resume = String(candidate.profileText || "").trim();
  const assessed = assessmentsForCandidate(owned, candidate).map((item) => {
    const job = jobs.find((row) => row.id === item.jobId);
    return assessmentToJobFit({
      jobId: item.jobId,
      jobTitle: item.jobTitle,
      score: item.score,
      skillGaps: item.skillGaps,
      matching: item.matching,
      requirements: job?.requirements || [],
    });
  });
  const anchor = assessed[0];
  const ranked = resume
    ? jobs
      .map((job) => {
        const fit = coverageFitForJob(job, resume);
        if (!anchor || job.id === anchor.jobId) return fit;
        const score = calibrateRelatedScore(
          anchor.score,
          fit.score,
          jobFamilyOf(job.id, job.title) === jobFamilyOf(anchor.jobId, anchor.jobTitle),
        );
        return withRecommendFlag({ ...fit, score, summary: summarizeJobFit(fit.jobTitle, score, fit.gaps) });
      })
      .sort((a, b) => b.score - a.score || a.jobTitle.localeCompare(b.jobTitle, "zh"))
    : [];
  const merged = mergeGraphJobs(assessed, ranked, { limit: GRAPH_JOB_LIMIT, minScore: RECOMMEND_MIN_SCORE });
  return padGraphJobFits(merged, { skills: Array.isArray(candidate.skills) ? candidate.skills.map(String) : [], assessed: assessed[0] || null });
}

function snapshotAssessment(item: Assessment | null | undefined) {
  if (!item) return null;
  return {
    id: item.id,
    createdAt: item.createdAt,
    jobId: item.jobId,
    jobTitle: item.jobTitle,
    candidateId: item.candidateId,
    candidateName: item.candidateName,
    score: item.score,
    matchLevel: item.matchLevel,
    radar: item.radar,
    experienceMatch: item.experienceMatch,
    skillGaps: item.skillGaps,
    highlights: item.highlights,
    recommendation: item.recommendation,
    matching: item.matching,
    scoreSource: item.scoreSource,
    scoreLocked: item.scoreLocked,
    evaluationSource: item.evaluationSource,
  };
}

function applyLibraryEvaluation(candidate: Record<string, any>, owned: Assessment[], fits?: GraphJobFit[]) {
  const list = assessmentsForCandidate(owned, candidate);
  const latest = list[0] || latestAssessmentForCandidate(owned, candidate);
  const jobFits = fits || (Array.isArray(candidate.jobFits) ? candidate.jobFits as GraphJobFit[] : []);
  candidate.latestAssessment = snapshotAssessment(latest);
  candidate.assessments = list.slice(0, 8).map((item) => snapshotAssessment(item)).filter(Boolean);
  candidate.jobFits = jobFits;
  candidate.recommendedJobs = recommendedJobLabels(jobFits);
  if (latest && Number.isFinite(Number(latest.score))) candidate.projectScore = latest.score;
  return candidate;
}

function syncCandidateJobFits(candidate: Record<string, any>, owned: Assessment[], options?: { force?: boolean }) {
  const fingerprint = resumeFingerprint(String(candidate.profileText || ""));
  const cached = options?.force ? null : readJobFitCache(String(candidate.id || ""), fingerprint);
  const computed = cached && cached.length ? cached : computeGraphJobFits(candidate, owned);
  const latest = assessmentsForCandidate(owned, candidate)[0];
  const fits = padGraphJobFits(computed, {
    skills: Array.isArray(candidate.skills) ? candidate.skills.map(String) : [],
    assessed: latest
      ? assessmentToJobFit({
          jobId: latest.jobId,
          jobTitle: latest.jobTitle,
          score: latest.score,
          skillGaps: latest.skillGaps,
          matching: latest.matching,
        })
      : null,
  });
  if (!cached || cached.length < GRAPH_JOB_LIMIT) writeJobFitCache(String(candidate.id || ""), fingerprint, fits);
  applyLibraryEvaluation(candidate, owned, fits);
  return { fits, fingerprint, cached: Boolean(cached) && cached.length >= GRAPH_JOB_LIMIT };
}

type DemoShowcase = {
  candidates: Array<Record<string, any>>;
  assessments: Array<Record<string, any>>;
  favoriteIds: string[];
  interviewTemplates: Array<Record<string, any>>;
};

let demoShowcaseCache: DemoShowcase | null = null;
async function loadDemoShowcase(): Promise<DemoShowcase> {
  if (demoShowcaseCache) return demoShowcaseCache;
  const filePath = path.join(runtimeDataDir, "demo-showcase.json");
  const raw = JSON.parse(await fs.readFile(filePath, "utf8"));
  demoShowcaseCache = raw as DemoShowcase;
  return demoShowcaseCache;
}

function buildDemoInterviews(templates: Array<Record<string, any>>, now = Date.now()) {
  return templates.map((tpl) => {
    const start = now + Number(tpl.offsetHours || 24) * 3600000;
    return {
      id: String(tpl.id),
      candidateId: String(tpl.candidateId),
      candidateName: String(tpl.candidateName),
      jobId: String(tpl.jobId || ""),
      jobTitle: String(tpl.jobTitle || "待定岗位"),
      title: String(tpl.title || `${tpl.candidateName} · 面试`),
      startsAt: new Date(start).toISOString(),
      endsAt: new Date(start + 3600000).toISOString(),
      timezone: "Asia/Shanghai",
      format: "视频",
      customFormat: "",
      location: "",
      meetingUrl: tpl.status === "scheduled" ? "https://meeting.example.com/demo" : "",
      recruiterOwner: String(tpl.recruiterOwner || "待分配"),
      coordinator: String(tpl.coordinator || ""),
      interviewers: Array.isArray(tpl.interviewers) ? tpl.interviewers : ["待分配"],
      round: String(tpl.round || "初试"),
      customRound: "",
      status: String(tpl.status || "pending"),
      priority: String(tpl.priority || "普通"),
      customPriority: "",
      tagIds: ["tag-tech"],
      focusAreas: Array.isArray(tpl.focusAreas) ? tpl.focusAreas : [],
      questions: [],
      internalNotes: "",
      candidateNotes: "",
      contactStatus: "not_contacted",
      reminderMinutes: 30,
      isPinned: tpl.candidateId === "demo-hanmuchuan",
      createdAt: new Date(now - 86400000).toISOString(),
      updatedAt: new Date(now).toISOString(),
    };
  });
}

function injectDemoAssessments(userId: number, assessments: Array<Record<string, any>>, candidates: Array<Record<string, any>>) {
  const ownedKeys = new Set(history.map((item) => assessmentDedupeKey(item)));
  const added: Assessment[] = [];
  assessments.forEach((sample, index) => {
    const id = String(sample.id);
    const key = assessmentDedupeKey({ id, candidateId: sample.candidateId, jobId: sample.jobId });
    if (ownedKeys.has(key)) return;
    const byId = sample.candidateId
      ? candidates.find((item) => item.id === sample.candidateId)
      : undefined;
    const byName = candidates.find((item) => item.name === sample.candidateName);
    const linked = byId || byName;
    added.push({
      id,
      createdAt: new Date(Date.now() - (index + 1) * 45 * 60000).toISOString(),
      jobId: String(sample.jobId),
      jobTitle: String(sample.jobTitle),
      candidateName: String(sample.candidateName),
      candidateId: linked?.id ? String(linked.id) : (sample.candidateId ? String(sample.candidateId) : undefined),
      ownerUserId: userId,
      score: Number(sample.score),
      matchLevel: String(sample.matchLevel),
      radar: sample.radar || {},
      experienceMatch: sample.experienceMatch || { relevance: 80, alignment: 80 },
      skillGaps: Array.isArray(sample.skillGaps) ? sample.skillGaps : [],
      highlights: Array.isArray(sample.highlights) ? sample.highlights : [],
    });
    ownedKeys.add(key);
  });
  if (added.length) history.unshift(...added);
  return added.length;
}

/** Merge showcase candidates/interviews/favorites into a user HR file and hydrate in-memory assessments. */
async function seedDemoForUser(userId: number, options?: { replaceIsolationOnly?: boolean }) {
  if (!Number.isFinite(userId) || userId <= 0) throw new Error("无效用户");
  const demo = await loadDemoShowcase();
  const state = await readHrState(userId);
  const existingIds = new Set(state.candidates.map((item) => String(item.id)));
  const demoCandidates: Array<Record<string, any>> = demo.candidates.map((item) => ({
    ...item,
    createdAt: item.createdAt || new Date().toISOString(),
  }));

  // Drop the isolation smoke-test row when seeding a clean showcase.
  let candidates = state.candidates.filter((item) => String(item.name) !== "隔离验证候选人");
  if (options?.replaceIsolationOnly) {
    candidates = candidates.filter((item) => !String(item.id).startsWith("demo-"));
  }
  const deletedCandidateIds = new Set(await readDeletedCandidateIds());
  demoCandidates.forEach((candidate) => {
    if (deletedCandidateIds.has(String(candidate.id))) return;
    const idx = candidates.findIndex((item) => item.id === candidate.id);
    if (idx >= 0) candidates[idx] = { ...candidates[idx], ...candidate };
    else candidates.unshift(candidate);
  });
  candidates = candidates.filter((item) => !deletedCandidateIds.has(String(item.id)));

  const demoInterviewIds = new Set(demo.interviewTemplates.map((item) => String(item.id)));
  const interviews = [
    ...buildDemoInterviews(demo.interviewTemplates).map((item) => normalizeInterview(item, candidates)),
    ...state.interviews.filter((item) => !demoInterviewIds.has(String(item.id))),
  ];

  const favorites = Array.from(new Set([...(demo.favoriteIds || []), ...state.favorites.filter((id) => candidates.some((c) => c.id === id))]));
  const next: HrState = {
    ...state,
    candidates,
    interviews,
    favorites,
  };
  await lockedWrite(() => writeHrState(next, userId, { persistCandidates: true }));
  await loadAssessmentsForUser(userId);
  const assessmentAdded = injectDemoAssessments(
    userId,
    demo.assessments.filter((item) => !deletedCandidateIds.has(String(item.candidateId || ""))),
    next.candidates,
  );
  if (assessmentAdded > 0) await persistAssessmentsForUser(userId);
  return {
    userId,
    candidates: next.candidates.length,
    interviews: next.interviews.length,
    favorites: next.favorites.length,
    assessmentsAdded: assessmentAdded,
    seededIds: demoCandidates.map((item) => item.id),
    alreadyHad: [...existingIds].filter((id) => String(id).startsWith("demo-")),
  };
}

function fallbackAssessment(job: typeof jobs[number], resumeText: string) {
  // ── 从岗位要求拆解关键词 ──
  const keywords = job.requirements
    .flatMap(r => r.split(/[、/，,]/).map(k => k.trim()))
    .filter(k => k.length > 2);
  const hitKeywords = keywords.filter(k =>
    resumeText.toLowerCase().includes(k.toLowerCase()),
  );
  const signalRate = keywords.length ? hitKeywords.length / keywords.length : 0;

  // ── 文本长度贡献：每 200 字 +1，上限 5（鼓励提交真实内容）──
  const textBonus = Math.min(5, Math.floor(resumeText.length / 200));

  // ── 技能覆盖贡献：0–55 分（核心维度）──
  const skillCoverage = Math.round(signalRate * 55);

  // ── 基础分：只有命中证据时才给 ──
  const baseScore = signalRate > 0 ? 20 : 0;

  // ── 组合：0–100 分 ──
  const score = Math.min(88, baseScore + skillCoverage + textBonus);

  // ── 等级 ──
  const matchLevel =
    score >= 80 ? "优秀匹配"
    : score >= 60 ? "良好匹配"
    : score >= 30 ? "待观察"
    : "差距较大";

  // ── 雷达：按信号率缩放，无证据的软维度不高于 50 ──
  const radarBase = Math.max(0, Math.round(score * 0.7));
  const hasSignals = signalRate > 0;
  return {
    score,
    matchLevel,
    radar: {
      technical: Math.min(88, radarBase + (hasSignals ? 10 : 0)),
      experience: Math.min(88, radarBase + (hasSignals ? 8 : 0)),
      collaboration: 50,
      education: 50,
      softSkills: 50,
    },
    experienceMatch: {
      relevance: Math.round(signalRate * 80),
      alignment: Math.round(signalRate * 75),
    },
    skillGaps: hasSignals
      ? keywords.filter(k => !resumeText.toLowerCase().includes(k.toLowerCase())).slice(0, 5)
      : ["未提供有效技能证据，无法进行缺口分析"],
    highlights: hasSignals
      ? [
          `候选人简历命中 ${hitKeywords.length}/${keywords.length} 项岗位关键词`,
          ...hitKeywords.slice(0, 3).map(k => `具备「${k}」相关经验`),
        ]
      : ["简历中未检测到与岗位要求匹配的关键技能"],
  };
}

async function enrichJobFitNarrative(fit: GraphJobFit, candidate: Record<string, any>, token?: string | null) {
  if (fit.source === "assessment") return fit;
  const resumeText = String(candidate.profileText || "").trim();
  if (resumeText.length < 30) return fit;
  try {
    const headers: Record<string, string> = { "Content-Type": "application/json", Accept: "application/json" };
    if (token) headers.Authorization = `Bearer ${token}`;
    const upstream = await fetch(`${process.env.STORAGE_API_URL || "http://127.0.0.1:8080"}/api/ai/evaluate`, {
      method: "POST",
      headers,
      body: JSON.stringify({
        resumeText,
        jobId: fit.jobId,
        jobTitle: fit.jobTitle,
        jobDescription: `负责${fit.jobTitle}相关工作`,
        jobRequirements: fit.requirements || [],
        candidateName: candidate.name || "",
      }),
      signal: AbortSignal.timeout(8000),
    });
    if (!upstream.ok) return fit;
    const raw: any = await upstream.json();
    return {
      ...fit,
      summary: String(raw.recommendation || raw.summary || fit.summary),
      matched: Array.isArray(raw.highlights) && raw.highlights.length ? raw.highlights.map(String).slice(0, 6) : fit.matched,
      gaps: Array.isArray(raw.skillGaps) && raw.skillGaps.length ? raw.skillGaps.map(String).slice(0, 6) : fit.gaps,
    };
  } catch {
    return fit;
  }
}

function compactCjkOcrSpaces(value:string){
  let next=value;
  let previous="";
  while(next!==previous){
    previous=next;
    next=next.replace(/([一-鿿])[ \t]+(?=[一-鿿])/g,"$1");
  }
  return next;
}

function normalizeDetectedJobTitle(value:string){
  return compactCjkOcrSpaces(value)
    .trim()
    .replace(/\s*([/·｜|])\s*/g,"$1")
    .replace(/\s{2,}/g," ");
}

function extractResumeFields(text: string) {
  // ── Pre-process: strip OCR noise, normalize ──────────────────────────
  // Remove common OCR garbled chars, zero-width chars, BOM
  const clean = compactCjkOcrSpaces(text
    .replace(/[​-‍﻿]/g, "")  // zero-width / BOM
    .replace(/[\x00-\x08\x0B\x0C\x0E-\x1F]/g, " ") // control chars except \t\n
    .replace(/[|｜]{2,}/g, " ") // pipe bars often generated by OCR on table borders
    .replace(/\t/g, " ")
    .replace(/ {2,}/g, " "));
  const lines = clean.split(/\r?\n/).map(l => l.trim()).filter(l => l.length > 0);

  // ── Name extraction ─────────────────────────────────────────────────
  let name = "";

  // 1) Label-based: "姓名：张三" / "Name: John Smith" / OCR-variant "姓 名: 张三"
  const labelPatterns = [
    /(?:姓\s*名|名字|候选人|应聘者|求职者|Name|Full\s*Name)\s*[：:=\s]\s*([^\n]{1,30}?)(?:[\s\|｜]|$)/i,
    /姓\s*名\s*[：:]*\s*([^\n]{1,30})/i,
  ];
  for (const p of labelPatterns) {
    const m = clean.match(p);
    if (m) { name = m[1].trim(); break; }
  }

  // 2) First non-empty line — only accept if it passes full name validation
  if (!name && lines.length >= 1) {
    const first = lines[0].replace(/[^\w\s一-鿿\-'.]/g, "").trim();
    if (first.length >= 2 && first.length <= 30 &&
        !/\d/.test(first) && !/@/.test(first)) {
      const _blFirst = /简历|个人|电话|手机|邮箱|学校|大学|公司|有限|集团|岗位|职位|联系|地址|专业|学历|工程师|经理|主管|总监|专员|助理|开发|前端|后端|算法|测试|运维|产品|设计|运营|部门|技术|研发|项目|经验|教育|工作|实习生|顾问|架构师|研究员|分析师|科学家|开发者|程序员|高级|资深|初级|中级|见习|入门|首席|主任|擅长|精通|熟悉|掌握/;
      if (!_blFirst.test(first)) {
        // For pure CJK first lines, require a surname
        if (/^[一-鿿]{2,4}$/.test(first)) {
          const _sFirst = "李王张刘陈杨赵黄周吴徐孙马胡朱郭何罗高林郑梁谢唐许冯宋韩邓彭曹曾田萧潘袁蔡蒋余于杜叶程魏苏吕丁任卢姚钟姜崔谭陆范汪廖石金韦贾夏付方白邹孟熊秦邱江尹薛闫段雷侯龙史陶黎贺顾毛郝龚邵万钱严覃武戴莫孔";
          const _cFirst = new Set(["欧阳","上官","司马","诸葛","东方","慕容","令狐","皇甫","尉迟","公羊","澹台","太史","申屠","公孙","夏侯"]);
          const pf2 = first.slice(0, 2);
          if (_sFirst.includes(first[0]) || _cFirst.has(pf2)) {
            name = first;
          }
        } else if (/[A-Za-z]/.test(first) && /[一-鿿]/.test(first)) {
          // Mixed Latin+CJK is OCR garbage (e.g. "AAA主"), not a person name.
        } else {
          // Non-CJK: English name etc. — also reject known tech terms
          if (!/^(Java|Python|React|Vue|Spring|Golang|Node|Angular|Docker|Redis|MySQL|Linux|Nginx|Kafka|Git|Spring\s*Boot)$/i.test(first)) {
            name = first;
          }
        }
      }
    }
  }

  // 3) First valid CJK name (2-4 chars) in the first 200 chars.
  //    Strip label prefixes first so "姓名张三" → "张三" for surname detection.
  //    Surname must start a word, not be mid-word in a job title.
  //    Prefer 3-char names → 2-char → 4-char.
  if (!name) {
    const block = clean.slice(0, 200)
      .replace(/姓\s*名[：:\s]*|名字[：:\s]*|候选人[：:\s]*|应聘者[：:\s]*|求职者[：:\s]*|Name\s*[：:\s]*/gi, " ")
      .replace(/\s+/g, "");
    const _bl = /简历|个人|电话|手机|邮箱|学校|大学|公司|有限|集团|岗位|职位|联系|地址|专业|学历|工程师|经理|主管|总监|专员|助理|开发|前端|后端|算法|测试|运维|产品|设计|运营|部门|技术|研发|项目|经验|教育|工作|实习生|顾问|架构师|研究员|分析师|科学家|开发者|程序员|高级|资深|初级|中级|见习|入门|首席|主任|擅长|精通|熟悉|掌握/;
    const _tl = /^(Java|Python|React|Vue|Spring|Golang|Node|Angular|Docker|Redis|MySQL|Linux|Nginx|Kafka|Git)$/i;
    const _surnames = "李王张刘陈杨赵黄周吴徐孙马胡朱郭何罗高林郑梁谢唐许冯宋韩邓彭曹曾田萧潘袁蔡蒋余于杜叶程魏苏吕丁任卢姚钟姜崔谭陆范汪廖石金韦贾夏付方白邹孟熊秦邱江尹薛闫段雷侯龙史陶黎贺顾毛郝龚邵万钱严覃武戴莫孔";
    const _compound = new Set(["欧阳","上官","司马","诸葛","东方","慕容","令狐","皇甫","尉迟","公羊","澹台","太史","申屠","公孙","夏侯"]);
    const LENGTHS = [3, 2, 4];
    for (let i = 0; i < block.length; i++) {
      if (!/^[一-鿿]$/.test(block[i])) continue;
      const prefix2 = block.slice(i, i + 2);
      const hasSurname = _surnames.includes(block[i]) || _compound.has(prefix2);
      if (!hasSurname) continue;
      // Surname must start a word: preceding char must NOT be CJK
      if (i > 0 && /^[一-鿿]$/.test(block[i - 1])) continue;
      let blacklistedLonger = false; // if 3-char was rejected by blacklist, skip 2-char prefix
      for (const len of LENGTHS) {
        if (i + len > block.length) continue;
        const sub = block.slice(i, i + len);
        if (!/^[一-鿿]+$/.test(sub)) continue;
        if (_bl.test(sub) || _tl.test(sub)) {
          if (len === 3) blacklistedLonger = true;
          continue;
        }
        if (len === 2 && blacklistedLonger) continue; // skip truncation of rejected 3-char name
        name = sub; break;
      }
      if (name) break;
    }
  }

  // 4) Common Chinese surname sweep — same label-stripping + surname-start logic
  if (!name) {
    const surnames = "李王张刘陈杨赵黄周吴徐孙马胡朱郭何罗高林郑梁谢唐许冯宋韩邓彭曹曾田萧潘袁蔡蒋余于杜叶程魏苏吕丁任卢姚钟姜崔谭陆范汪廖石金韦贾夏付方白邹孟熊秦邱江尹薛闫段雷侯龙史陶黎贺顾毛郝龚邵万钱严覃武戴莫孔";
    const block = clean.slice(0, 200)
      .replace(/姓\s*名[：:\s]*|名字[：:\s]*|候选人[：:\s]*|应聘者[：:\s]*|求职者[：:\s]*|Name\s*[：:\s]*/gi, " ")
      .replace(/\s+/g, "");
    const _bl = /简历|个人|电话|手机|邮箱|学校|大学|公司|有限|集团|岗位|职位|联系|地址|专业|学历|工程师|经理|主管|总监|专员|助理|开发|前端|后端|算法|测试|运维|产品|设计|运营|部门|技术|研发|项目|经验|教育|工作|实习生|顾问|架构师|研究员|分析师|科学家|开发者|程序员|高级|资深|初级|中级|见习|入门|首席|主任|擅长|精通|熟悉|掌握/;
    // Try lengths in order: 3 → 2 → 4 (3-char names are most common in China)
    const LENGTHS = [3, 2, 4];
    for (let i = 0; i < block.length - 1; i++) {
      if (!surnames.includes(block[i])) continue;
      if (i > 0 && /^[一-鿿]$/.test(block[i - 1])) continue;
      let blacklistedLonger = false;
      for (const len of LENGTHS) {
        if (i + len > block.length) continue;
        const sub = block.slice(i, i + len);
        if (!/^[一-鿿]+$/.test(sub)) continue;
        if (_bl.test(sub)) { if (len === 3) blacklistedLonger = true; continue; }
        if (len === 2 && blacklistedLonger) continue;
        name = sub; break;
      }
      if (name) break;
    }
  }

  // 5) Foreign name: 2+ capitalized words in sequence
  if (!name) {
    const m = clean.match(/(?:^|\n)\s*([A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,3})\s*(?:\n|$|[|｜])/);
    if (m) {
      const candidate = m[1].trim();
      // Reject known tech terms that look like person names (e.g. "Spring Boot")
      const _techMulti = /^(Spring\s*Boot|Machine\s*Learning|Deep\s*Learning|React\s*Native|Node\.?js|Type\s*Script|Java\s*Script)$/i;
      if (!_techMulti.test(candidate)) name = candidate;
    }
  }
  // Fallback: any capitalized word pair in first 300 chars
  if (!name) {
    const m = clean.slice(0, 300).match(/\b([A-Z][a-z]{1,20}\s+[A-Z][a-z]{1,20})\b/);
    if (m) {
      const candidate = m[1].trim();
      const _techMulti2 = /^(Spring\s*Boot|Machine\s*Learning|Deep\s*Learning|React\s*Native|Node\.?js|Type\s*Script|Java\s*Script)$/i;
      if (!_techMulti2.test(candidate)) name = candidate;
    }
  }

  // Sanitize: strip non-name cruft; collapse spaces between CJK chars (OCR artifact)
  if (name) {
    name = name.replace(/[|｜\d@#\$%^&\*\(\)\+\=\[\]\{\}\\/<>~`]/g, "").trim();
    // Collapse spaces between adjacent CJK characters: "张 三" → "张三"
    name = name.replace(/([一-鿿])\s+([一-鿿])/g, "$1$2");
    // Reject if contains common non-name keywords (anywhere in the string)
    if (/简历|个人|电话|手机|邮箱|学校|大学|公司|有限|集团|岗位|职位|联系|地址|专业|学历|工程师|经理|主管|总监|专员|助理|开发|前端|后端|算法|测试|运维|产品|设计|运营|部门|技术|研发|项目|经验|教育|工作|实习生|顾问|架构师|研究员|分析师|科学家|开发者|程序员|高级|资深|初级|中级|见习|入门|首席|主任|擅长|精通|熟悉|掌握/.test(name)) {
      name = "";
    }
    // Reject tech keywords used as names (single-word and multi-word combos)
    const _techWords = new Set([
      "java","python","react","vue","spring","golang","node","angular","docker","redis",
      "mysql","linux","nginx","kafka","git","hadoop","spark","flutter","kubernetes",
      "webpack","vite","typescript","javascript","node.js","springboot","postgresql",
      "mongodb","elasticsearch","graphql","tensorflow","pytorch","scala","rust","c++","c#",
    ]);
    // Single exact match
    const _singleTech = /^(Java|Python|React|Vue|Spring|Golang|Node|Angular|Docker|Redis|MySQL|Linux|Nginx|Kafka|Git|Spring\s*Boot|Machine\s*Learning|Deep\s*Learning|React\s*Native|Type\s*Script|Java\s*Script|Node\.js)$/i;
    if (_singleTech.test(name)) { name = ""; }
    // Multi-word: if ALL space-separated words are known tech terms, reject
    else {
      const parts = name.split(/\s+/);
      if (parts.length >= 2 && parts.every(w => _techWords.has(w.toLowerCase().replace(/[.\-+#]/g, "")))) {
        name = "";
      }
    }
  }

  // ── Cleaner CJK sweep (after sanitization): surname-based, 3→2→4 ──
  if (!name) {
    const block = clean.slice(0, 200)
      .replace(/姓\s*名[：:\s]*|名字[：:\s]*|候选人[：:\s]*|应聘者[：:\s]*|求职者[：:\s]*|Name\s*[：:\s]*/gi, " ")
      .replace(/\s+/g, "");
    const _bl2 = /简历|个人|电话|手机|邮箱|学校|大学|公司|有限|集团|岗位|职位|联系|地址|专业|学历|工程师|经理|主管|总监|专员|助理|开发|前端|后端|算法|测试|运维|产品|设计|运营|部门|技术|研发|项目|经验|教育|工作|实习生|顾问|高级|资深|初级|中级|见习|入门|首席|主任|擅长|精通|熟悉|掌握|架构师|研究员|分析师|科学家|开发者|程序员/;
    const _tl2 = /^(Java|Python|React|Vue|Spring|Golang|Node|Angular|Docker|Redis|MySQL|Linux|Nginx|Kafka|Git)$/i;
    const _s2 = "李王张刘陈杨赵黄周吴徐孙马胡朱郭何罗高林郑梁谢唐许冯宋韩邓彭曹曾田萧潘袁蔡蒋余于杜叶程魏苏吕丁任卢姚钟姜崔谭陆范汪廖石金韦贾夏付方白邹孟熊秦邱江尹薛闫段雷侯龙史陶黎贺顾毛郝龚邵万钱严覃武戴莫孔";
    const _c2 = new Set(["欧阳","上官","司马","诸葛","东方","慕容","令狐","皇甫","尉迟","公羊","澹台","太史","申屠","公孙","夏侯"]);
    const L3 = [3, 2, 4];
    for (let i = 0; i < block.length; i++) {
      if (!/^[一-鿿]$/.test(block[i])) continue;
      const prefix2 = block.slice(i, i + 2);
      const hasSurname = _s2.includes(block[i]) || _c2.has(prefix2);
      if (!hasSurname) continue;
      if (i > 0 && /^[一-鿿]$/.test(block[i - 1])) continue;
      let blacklistedLonger = false;
      for (const len of L3) {
        if (i + len > block.length) continue;
        const sub = block.slice(i, i + len);
        if (!/^[一-鿿]+$/.test(sub)) continue;
        if (_bl2.test(sub) || _tl2.test(sub)) { if (len === 3) blacklistedLonger = true; continue; }
        if (len === 2 && blacklistedLonger) continue;
        name = sub; break;
      }
      if (name) break;
    }
  }

  if (name && /[A-Za-z]/.test(name) && /[一-鿿]/.test(name)) name = "";
  if (!name) {
    name = pickResumeHeaderName(clean);
  }
  const skillKeywords = [
    "Java","Python","Go","Golang","C++","C#","Rust","JavaScript","TypeScript","React","Vue","Angular",
    "Node.js","Express","Spring","Spring Boot","Django","Flask","FastAPI","Kubernetes","K8s","Docker","AWS","Azure","GCP",
    "MySQL","PostgreSQL","MongoDB","Redis","Kafka","RabbitMQ","Elasticsearch","微服务",
    "分布式","机器学习","深度学习","NLP","LLM","RAG","PyTorch","TensorFlow","Transformer","数据分析",
    "产品设计","项目管理","UI设计","UX","Figma","Sketch","Photoshop","SQL","Linux","Git","CI/CD","Jenkins","Terraform","Ansible","Spark","Hadoop","Flink","Hive","Scala",
    "PHP","Ruby","Shell","HTML","CSS","Sass","Webpack","Vite","Next.js","Nuxt","GraphQL","gRPC","Protobuf","Nginx","Tomcat",
    "系统设计","架构设计","性能优化","Swift","Kotlin","Flutter","React Native",
    "网络安全","渗透测试","安全审计","Selenium","Appium","Jest","Mocha","Cypress",
    "Tableau","Power BI","Excel","大模型微调","模型部署","向量数据库",
  ];
  const found = skillKeywords.filter(s => text.toLowerCase().includes(s.toLowerCase()));
  const skills = found.length ? found.slice(0, 8) : [];

  // ── Desired role extraction ────────────────────────────────────────────
  // Resume headers often place the target role directly below the name.
  let desiredJobTitle="";
  const labeledIntent=clean.match(new RegExp(`${JOB_INTENT_LABEL_PATTERN.source}[：:\\s]*([^\\n]{2,40})`, "i"));
  if(labeledIntent){
    desiredJobTitle=normalizeDetectedJobTitle(labeledIntent[1]).replace(/[，,。；;].*$/,"").trim();
  }
  if(!desiredJobTitle){
    const roleBlock=[lines.slice(0,12).join("\n"), clean].join("\n");
    const match=roleBlock.match(JOB_TITLE_CAPTURE_PATTERN);
    if(match) desiredJobTitle=normalizeDetectedJobTitle(match[1]).replace(/[，,。；;].*$/,"").trim();
  }

  // ── Years ──────────────────────────────────────────────────────────────
  let years = 0;
  const yearsPatterns = [
    /(\d+)\s*(?:年|工作年限|工作经验|相关经验|experience)/i,
    /(?:工作年限|从业|experience)[：:\s]*\s*(\d+)/i,
    /(\d+)\s*年\s*(?:以上|左右)?\s*(?:工作|开发|项目|从业)/,
    /(\d+)\+?\s*years?/i,
    /([一二三四五六七八九十两])\s*年(?:以上|左右)?\s*(?:工作|开发|项目|经验|前端|后端)?/,
  ];
  const chineseYears: Record<string, number> = { 一: 1, 二: 2, 两: 2, 三: 3, 四: 4, 五: 5, 六: 6, 七: 7, 八: 8, 九: 9, 十: 10 };
  for (const p of yearsPatterns) {
    const m = text.match(p);
    if (m) {
      years = Math.min(99, chineseYears[m[1]] ?? parseInt(m[1], 10));
      if (Number.isFinite(years) && years > 0) break;
    }
  }

  // ── Education ──────────────────────────────────────────────────────────
  let education = "";
  if (/博士|Ph\.?D|Doctorate/i.test(text)) education = "博士";
  else if (/硕士|研究生|Master|MBA|EMBA/i.test(text)) education = "硕士";
  else if (/专科|大专|Associate/i.test(text)) education = "专科";
  else if (/高中|中专|职高|High School/i.test(text)) education = "高中及以下";
  else if (/本科|学士|Bachelor|B\.S\.|B\.A\./i.test(text)) education = "本科";

  // ── Experience ─────────────────────────────────────────────────────────
  let experience = "";
  const expPatterns = [
    /(?:工作经历|项目经历|项目经验|工作经验|工作履历|Experience|Work)[：:\s]*([\s\S]{0,500}?)(?:\n\s*(?:教育|技能|证书|语言|自我评价|个人信息|联系方式|Education|Skills|$))/i,
    /(?:经历|经验)[：:\s]*([\s\S]{0,400}?)(?:\n\s*(?:教育|技能|证书|$))/i,
  ];
  for (const p of expPatterns) {
    const m = text.match(p);
    if (m && m[1].trim().length > 10) { experience = m[1].trim().slice(0, 500); break; }
  }
  if (!experience) {
    const fp = text.split(/\n\s*\n/).find(p => p.trim().length > 40);
    if (fp) experience = fp.trim().slice(0, 500);
  }

  return { name, skills: skills.slice(0, 8), years: String(years), education, experience, desiredJobTitle };
}

function matchJobByDesiredTitle(desiredTitle: string) {
  const normalized = normalizeDetectedJobTitle(desiredTitle);
  if (!normalized) return null;
  const resolvedId = resolveRoleTemplateId("", normalized);
  return jobs.find((item) => item.id === resolvedId)
    || jobs.find((item) => normalizeDetectedJobTitle(item.title) === normalized)
    || jobs.find((item) => {
      const title = normalizeDetectedJobTitle(item.title);
      return Boolean(title) && (title.includes(normalized) || normalized.includes(title));
    })
    || null;
}

function attachResumeEvidence(text: string, fields: ReturnType<typeof extractResumeFields>) {
  const audit = buildResumeFieldEvidence(text, fields);
  return {
    ...fields,
    fieldEvidence: audit.evidence,
    evidenceCoverage: audit.coverage,
  };
}

async function startServer() {
  const app = express();
  const port = Number(process.env.PORT || 3000);
  app.use(express.json({ limit: "2mb" }));
  app.post("/api/_debug-session", (req, res) => {
    const body = req.body && typeof req.body === "object" ? req.body : {};
    const data = body.data && typeof body.data === "object" ? body.data as Record<string, unknown> : { payload: body };
    debugSessionLog(String(body.hypothesisId || "X"), String(body.location || "client"), String(body.message || "client log"), data);
    res.json({ ok: true });
  });

  const STORAGE_API = process.env.STORAGE_API_URL || "http://127.0.0.1:8080";
  const JAVA_API = process.env.JAVA_API_URL || "http://127.0.0.1:8081";
  type AssignableMember = { id: number; name: string; email: string; role: string };
  const memberDirectoryPath = path.join(runtimeDataDir, "registered_members.json");
  const verifiedMembers = new Map<number, AssignableMember>();
  let memberDirectoryLoaded = false;

  async function ensureMemberDirectoryLoaded() {
    if (memberDirectoryLoaded) return;
    memberDirectoryLoaded = true;
    try {
      const rows = JSON.parse(await fs.readFile(memberDirectoryPath, "utf8"));
      if (Array.isArray(rows)) {
        rows.forEach((row: AssignableMember) => {
          if (Number.isFinite(Number(row.id)) && row.name) {
            verifiedMembers.set(Number(row.id), { ...row, id: Number(row.id) });
          }
        });
      }
    } catch {
      // The directory is created after the first verified account is observed.
    }
  }

  async function rememberVerifiedMember(raw: Record<string, unknown>) {
    await ensureMemberDirectoryLoaded();
    const id = Number(raw.id || raw.user_id);
    const name = String(raw.name || "").trim();
    if (!Number.isFinite(id) || !name) return;
    const next = {
      id,
      name,
      email: String(raw.email || ""),
      role: String(raw.role || "user"),
    };
    const previous = verifiedMembers.get(id);
    if (previous && JSON.stringify(previous) === JSON.stringify(next)) return;
    verifiedMembers.set(id, next);
    await fs.mkdir(path.dirname(memberDirectoryPath), { recursive: true });
    await fs.writeFile(
      memberDirectoryPath,
      JSON.stringify(Array.from(verifiedMembers.values()), null, 2),
      "utf8",
    );
  }

  async function loadRegisteredMembers(token: string): Promise<AssignableMember[]> {
    await ensureMemberDirectoryLoaded();
    try {
      const response = await fetch(`${STORAGE_API}/api/auth/members`, {
        headers: { Authorization: `Bearer ${token}`, Accept: "application/json" },
        signal: AbortSignal.timeout(3000),
      });
      if (response.ok) {
        const payload = await response.json() as { items?: AssignableMember[] };
        if (Array.isArray(payload.items)) {
          for (const member of payload.items) await rememberVerifiedMember(member);
          return payload.items;
        }
      }
    } catch {
      // Backwards-compatible fallback for an older auth service.
    }
    return Array.from(verifiedMembers.values()).sort((a, b) => a.name.localeCompare(b.name, "zh-CN"));
  }

  // ── JWT auth middleware ─────────────────────────────────────────────────
  // Verifies tokens by forwarding to FastAPI GET /api/auth/me.
  // NO caching — every request is verified so logout / role-change / disable
  // take effect immediately.

  async function verifyToken(token: string): Promise<Record<string, unknown> | null> {
    try {
      const resp = await fetch(`${STORAGE_API}/api/auth/me`, {
        headers: { Authorization: `Bearer ${token}` },
        signal: AbortSignal.timeout(3000),
      });
      if (!resp.ok) return null;
      const user = await resp.json() as Record<string, unknown>;
      await rememberVerifiedMember(user);
      return user;
    } catch {
      return null; // FastAPI unreachable → reject (fail closed)
    }
  }

  const AUTH_COOKIE_NAME = "talentmatch_token";

  function _extractToken(req: express.Request): string | null {
    // 1. Authorization: Bearer header (API calls)
    const header = req.headers["authorization"];
    if (header && header.startsWith("Bearer ")) return header.slice(7);
    // 2. Cookie fallback (browser navigation / inline fetches)
    if (req.headers.cookie) {
      const match = req.headers.cookie.match(new RegExp(`(?:^|;\\s*)${AUTH_COOKIE_NAME}=([^;]+)`));
      if (match) return match[1];
    }
    return null;
  }

  async function getAssignableMembers(req: express.Request): Promise<AssignableMember[]> {
    const token = _extractToken(req);
    if (!token) throw Object.assign(new Error("请先登录"), { status: 401 });
    return loadRegisteredMembers(token);
  }

  function resolveMember(
    members: AssignableMember[],
    rawId: unknown,
    fieldLabel: string,
    required = false,
  ): AssignableMember | null {
    if (rawId === undefined || rawId === null || rawId === "") {
      if (required) throw Object.assign(new Error(`请选择${fieldLabel}`), { status: 400 });
      return null;
    }
    const id = Number(rawId);
    const member = members.find((item) => item.id === id);
    if (!member) throw Object.assign(new Error(`${fieldLabel}必须是已注册且启用的账号`), { status: 400 });
    return member;
  }

  function requireAuth(role?: string): express.RequestHandler {
    return async (req, res, next) => {
      const token = _extractToken(req);
      if (!token) {
        if (String(req.originalUrl||req.url||"").includes("/candidates/archive")) {
          debugUnifyLog("H7", "server.ts:requireAuth", "archive auth missing token", { path: req.originalUrl||req.url, method: req.method });
        }
        return res.status(401).json({ error: "请先登录" });
      }
      const user = await verifyToken(token);
      if (!user) {
        if (String(req.originalUrl||req.url||"").includes("/candidates/archive")) {
          debugUnifyLog("H7", "server.ts:requireAuth", "archive auth verify failed", { path: req.originalUrl||req.url, method: req.method, tokenLen: token.length });
        }
        return res.status(401).json({ error: "登录已过期，请重新登录" });
      }
      if (role && user.role !== role) {
        return res.status(403).json({ error: "需要管理员权限" });
      }
      (req as any).authUser = user;
      next();
    };
  }

  function requireAdmin(): express.RequestHandler {
    return requireAuth("admin");
  }

  // Public paths that may be accessed through the proxy without auth
  const PUBLIC_PROXY_PATHS = new Set([
    "/api/auth/login",
    "/api/auth/register/send-code",
    "/api/auth/register",
    "/api/auth/password/forgot/send-code",
    "/api/auth/password/reset",
    "/api/home/demo-jobs",
    "/api/home/showcase",
    "/api/health",
    "/api/search/jobs/preview",
    "/api/jobs/preview",
    "/api/real-jobs/preview",
    "/api/talent-vectors/health",
    "/api/company-agent/health",
    "/api/ai/public/providers",
    "/api/ai/health",
  ]);

  // Client-supplied identity headers that must NEVER be forwarded
  const STRIP_HEADERS = new Set([
    "x-user-id", "x-user-role", "x-user-email", "x-user-name",
    "x-authenticated-user-id", "x-authenticated-user-role",
  ]);

  // ── Authenticated proxy middleware ─────────────────────────────────────
  // All proxy requests require a valid JWT unless the target path is in
  // the public whitelist.  Client-supplied identity headers are stripped
  // and replaced with server-verified values.

  const proxyPlatform = (baseUrl: string) => async (req: express.Request, res: express.Response) => {
    try {
      const body: any = req.body || {};
      const isWrapped = typeof body.url === "string" && body.method;
      const forwardPath: string = (isWrapped ? body.url : req.url).replace(/^\/api\/platform\/storage/, "").replace(/^\/api\/platform\/java/, "");
      const forwardMethod: string = isWrapped ? body.method : req.method;
      const forwardBody: any = isWrapped ? body.body : body;
      // #region agent log
      if (forwardPath.startsWith("/api/company-agent")) {
        debugUnifyLog("A5", "server.ts:proxyPlatform", "company-agent proxy request", {
          runId: "post-fix",
          baseUrl,
          wrapped: isWrapped,
          forwardPath,
          forwardMethod,
        });
      }
      // #endregion

      // ── Auth check ──────────────────────────────────────────────────
      const isPublic = PUBLIC_PROXY_PATHS.has(forwardPath) || forwardPath.startsWith("/docs") || forwardPath.startsWith("/redoc") || forwardPath.startsWith("/openapi.json");
      let authUser: Record<string, unknown> | null = null;

      // Use _extractToken() for consistency — supports both Authorization
      // header AND cookie-based tokens.  The proxy must not trust raw
      // Authorization headers without verification.
      const extractedToken = _extractToken(req);

      if (!isPublic) {
        if (!extractedToken) {
          return res.status(401).json({ error: "请先登录" });
        }
        authUser = await verifyToken(extractedToken);
        if (!authUser) {
          return res.status(401).json({ error: "登录已过期，请重新登录" });
        }
      } else {
        // For public paths, still try to verify if token present (optional)
        if (extractedToken) {
          authUser = await verifyToken(extractedToken);
        }
      }

      // ── Build safe headers ──────────────────────────────────────────
      const forwardHeaders: Record<string, string> = {
        "Content-Type": "application/json",
        Accept: "application/json",
      };
      // Forward the verified token as Authorization header so FastAPI
      // can validate JWT independently.  Always reconstruct from the
      // extracted token (which may come from cookie) — never trust the
      // raw client-supplied Authorization header verbatim.
      if (extractedToken) {
        forwardHeaders["Authorization"] = `Bearer ${extractedToken}`;
      }

      // Inject server-verified identity (trusted by Java backend)
      if (authUser) {
        forwardHeaders["X-Authenticated-User-Id"] = String(authUser.id || authUser.user_id || "");
        forwardHeaders["X-Authenticated-User-Role"] = String(authUser.role || "user");
      }

      // ── Build target URL with query string for GET requests ──────────
      let targetUrl = `${baseUrl}${forwardPath}`;
      if (forwardMethod === "GET" && forwardBody && typeof forwardBody === "object" && Object.keys(forwardBody).length > 0) {
        const params = new URLSearchParams();
        for (const [k, v] of Object.entries(forwardBody)) {
          if (v !== undefined && v !== null) params.append(k, String(v));
        }
        targetUrl += (forwardPath.includes("?") ? "&" : "?") + params.toString();
      }

      const upstream = await fetch(targetUrl, {
        method: forwardMethod,
        headers: forwardHeaders,
        body: ["GET", "HEAD"].includes(forwardMethod) ? undefined : JSON.stringify(forwardBody || {}),
      });
      // #region agent log
      if (forwardPath.startsWith("/api/company-agent")) {
        debugUnifyLog("A5", "server.ts:proxyPlatform", "company-agent proxy response", {
          runId: "post-fix",
          forwardPath,
          status: upstream.status,
          contentType: upstream.headers.get("content-type") || "",
        });
      }
      // #endregion
      const contentType = upstream.headers.get("content-type") || "application/json; charset=utf-8";

      // ── Forward Set-Cookie headers ─────────────────────────────────
      // FastAPI sets HttpOnly cookies (talentmatch_token) on login.
      // Express res.append() handles multiple Set-Cookie values correctly
      // (it stores them internally as an array for this header).
      // Fallback: iterate raw headers for older Node runtimes.
      try {
        const setCookieValues: string[] =
          (upstream.headers as any).getSetCookie?.() || [];
        for (const cookie of setCookieValues) {
          res.append("Set-Cookie", cookie);
        }
      } catch {
        // Fallback for environments that lack getSetCookie().
        // Read each set-cookie header individually from the raw header
        // list to avoid the comma-join problem.
        const raw = (upstream.headers as any).raw?.() || {};
        const rawCookies: string[] = raw["set-cookie"] || [];
        if (rawCookies.length > 0) {
          for (const cookie of rawCookies) {
            res.append("Set-Cookie", cookie);
          }
        } else {
          // Last resort — single joined header (may truncate).
          const joined = upstream.headers.get("set-cookie");
          if (joined) {
            // Split carefully: cookies are separated by ", " only when
            // followed by a new cookie name (word=).  In practice the
            // comma+space between two HttpOnly cookie strings is reliable.
            const parts = joined.split(/,(?=\s*\w+=)/);
            for (const part of parts) {
              res.append("Set-Cookie", part.trim());
            }
          }
        }
      }

      // ── SSE streaming passthrough ──────────────────────────────────
      // For EventSource endpoints we must pipe the upstream stream
      // byte-for-byte instead of buffering with .text().
      const isStream = contentType.includes("text/event-stream") ||
                       contentType.includes("application/x-ndjson");

      if (isStream && upstream.body) {
        // Pipe SSE / NDJSON streams directly to client.
        // Readable.fromWeb (Node 16.5+, stable in 18+) converts the
        // web ReadableStream into a Node.js Readable.
        try {
          const { Readable } = await import("node:stream");
          if (typeof (Readable as any).fromWeb === "function") {
            const nodeStream = (Readable as any).fromWeb(upstream.body);
            res.status(upstream.status).type(contentType);
            const cacheCtrl = upstream.headers.get("cache-control");
            if (cacheCtrl) res.setHeader("Cache-Control", cacheCtrl);
            const connHdr = upstream.headers.get("connection");
            if (connHdr) res.setHeader("Connection", connHdr);
            const xAccel = upstream.headers.get("x-accel-buffering");
            if (xAccel) res.setHeader("X-Accel-Buffering", xAccel);
            nodeStream.pipe(res);
            return;
          }
        } catch {
          // fromWeb not available — fall through
        }
      }

      res.status(upstream.status).type(contentType).send(await upstream.text());
    } catch {
      res.status(503).json({ error: "平台数据服务暂未启动", upstream: baseUrl });
    }
  };
  app.use("/api/platform/java", proxyPlatform(JAVA_API));
  app.use("/api/platform/storage", proxyPlatform(STORAGE_API));
  // ── Proxy /api/jobs to FastAPI's MySQL-backed endpoint ───────────────
  // Previously returned a hardcoded array; now reads the live job_postings
  // table so the frontend job picker + trends dropdown stay in sync with DB.
  app.get("/api/jobs", async (req, res) => {
    try {
      // FastAPI /api/real-jobs reads from MySQL job_postings table
      const upstream = await fetch(`${STORAGE_API}/api/real-jobs?limit=200`, {
        headers: { Accept: "application/json" },
        signal: AbortSignal.timeout(5000),
      });
      if (!upstream.ok) throw new Error(`HTTP ${upstream.status}`);
      const data = await upstream.json();
      const items = (data.records || data.items || []).map((r: any) => ({
        id: r.record_id || r.id || "",
        name: r.job_title || r.title || r.name || "",
        company: r.company || "",
        city: r.city || "",
        category: r.category || "",
      }));
      // Also merge with our curated presets so known jobs always appear
      const presetItems = jobs.map(j => ({ id: j.id, name: j.title }));
      // Deduplicate by id
      const seen = new Set(presetItems.map(j => j.id));
      const merged = [...presetItems, ...items.filter((i: any) => i.id && !seen.has(i.id) && seen.add(i.id))];
      return res.json({ items: merged });
    } catch (err: any) {
      // Fallback to the static preset list when FastAPI is unreachable
      console.warn("[jobs] FastAPI unavailable, returning presets:", String(err));
      return res.json({ items: jobs.map(j => ({ id: j.id, name: j.title })) });
    }
  });

  // ── Auto-fill job description + requirements from title ──────────────
  app.post("/api/jobs/auto-fill", async (req, res) => {
    const title = String(req.body.title || "").trim();
    if (!title) return res.status(400).json({ error: "请提供岗位名称" });
    // Check if it matches an existing preset
    const existing = jobs.find(j => j.title === title || j.id === title);
    if (existing) return res.json({ jobId: existing.id, title: existing.title, description: existing.description, requirements: existing.requirements });

    // ── Proxy to FastAPI AI Hub (uses configured task: job_auto_fill) ──
    try {
      const upstream = await fetch(`${STORAGE_API}/api/ai/chat/completions`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify({
          model_name: null, provider_id: null,  // let backend auto-select via task config
          messages: [
            { role: "system", content: "你是招聘经理。对给定岗位生成描述和要求。只返回JSON：{\"title\":\"岗位名\",\"description\":\"1句话（50字内）\",\"requirements\":[\"要求1\",\"要求2\",\"要求3\"]}。中文。要求需具体（技能、年限），不要泛泛。" },
            { role: "user", content: `岗位名称：${title}` },
          ],
          temperature: 0.3, max_tokens: 512,
        }),
        signal: AbortSignal.timeout(15000),
      });
      if (upstream.ok) {
        const aiResult = await upstream.json();
        const content = aiResult.choices?.[0]?.message?.content || "{}";
        let parsed: any = {};
        try { parsed = JSON.parse(content); } catch {
          const m = content.match(/\{[^}]+\}/); if (m) try { parsed = JSON.parse(m[0]); } catch {}
        }
        return res.json({
          jobId: "",
          title: parsed.title || title,
          description: parsed.description || `负责${title}相关工作`,
          requirements: Array.isArray(parsed.requirements) ? parsed.requirements.slice(0, 5).map(String) : [`${title}相关经验`, "良好的沟通与团队协作能力"],
        });
      }
      console.log("[auto-fill] FastAPI AI Hub returned HTTP", upstream.status);
    } catch (e) { console.log("[auto-fill] FastAPI AI Hub unreachable:", String(e).slice(0, 80)); }

    // Fallback — simple keywords
    res.json({ jobId: "", title, description: `负责${title}相关工作`, requirements: [`${title}相关经验`, "良好的沟通与团队协作能力", "自驱力与学习能力"] });
  });

  // ═══════════════════════════════════════════════════════════════════════
  // Admin panel proxy — direct (non-wrapped) proxy to FastAPI /admin/*
  // and /api/admin/*.  Supports cookie-based auth for browser navigation
  // and SSE EventSource connections.
  // ═══════════════════════════════════════════════════════════════════════
  const adminProxyHandler = async (req: express.Request, res: express.Response) => {
    try {
      // req.originalUrl preserves the full path including mount prefix.
      // e.g. /admin/logs, /admin/data-quality, /api/admin/logs/stream
      const forwardPath = req.originalUrl;
      const forwardMethod = req.method;
      const pathOnly = forwardPath.split("?")[0];
      const isAdminPage = pathOnly === "/admin" || pathOnly.startsWith("/admin/");
      const isPublicLogin = pathOnly === "/admin/login";

      // ── Auth: Cookie-based (admin pages / SSE) or Bearer ──────────
      const token = _extractToken(req);
      let authUser: Record<string, unknown> | null = null;
      if (!isPublicLogin) {
        if (!token) {
          if (isAdminPage && forwardMethod === "GET") {
            return res.redirect(
              303,
              `/admin/login?next=${encodeURIComponent(forwardPath)}&reason=required`,
            );
          }
          return res.status(401).json({ error: "请先登录" });
        }
        authUser = await verifyToken(token);
        if (!authUser) {
          if (isAdminPage && forwardMethod === "GET") {
            return res.redirect(
              303,
              `/admin/login?next=${encodeURIComponent(forwardPath)}&reason=expired`,
            );
          }
          return res.status(401).json({ error: "登录已过期，请重新登录" });
        }
        if (authUser.role !== "admin") {
          if (isAdminPage && forwardMethod === "GET") {
            return res.redirect(
              303,
              `/admin/login?next=${encodeURIComponent(forwardPath)}&reason=forbidden`,
            );
          }
          return res.status(403).json({ error: "需要管理员权限" });
        }
      }

      // ── Build forward headers ─────────────────────────────────────
      const forwardHeaders: Record<string, string> = {
        Accept: "application/json, text/html, text/event-stream, */*",
      };
      // Forward Content-Type only for requests with a body
      const reqContentType = req.headers["content-type"];
      if (reqContentType) forwardHeaders["Content-Type"] = reqContentType;
      // Always pass the verified token as Bearer to FastAPI
      if (token && authUser) {
        forwardHeaders["Authorization"] = `Bearer ${token}`;
      }
      // Inject verified identity
      if (authUser) {
        forwardHeaders["X-Authenticated-User-Id"] = String(authUser.id || authUser.user_id || "");
        forwardHeaders["X-Authenticated-User-Role"] = String(authUser.role || "user");
      }
      // The FastAPI admin routes also accept cookie-based auth, so forward
      // the cookie too (doubles as backup in case Bearer forwarding fails).
      if (req.headers.cookie) {
        forwardHeaders["Cookie"] = req.headers.cookie;
      }

      const target = `${STORAGE_API}${forwardPath}`;
      const upstream = await fetch(target, {
        method: forwardMethod,
        headers: forwardHeaders,
        body: ["GET", "HEAD"].includes(forwardMethod) ? undefined
             : typeof req.body === "string" ? req.body
             : JSON.stringify(req.body || {}),
        // Do not set redirect: 'follow' — admin pages are direct
      });

      const contentType = upstream.headers.get("content-type") || "text/html; charset=utf-8";

      // ── Forward Set-Cookie ─────────────────────────────────────────
      try {
        const setCookieValues: string[] =
          (upstream.headers as any).getSetCookie?.() || [];
        for (const cookie of setCookieValues) {
          res.append("Set-Cookie", cookie);
        }
      } catch { /* best effort */ }

      // ── SSE streaming passthrough ──────────────────────────────────
      const isStream = contentType.includes("text/event-stream");
      if (isStream && upstream.body) {
        try {
          const { Readable } = await import("node:stream");
          if (typeof (Readable as any).fromWeb === "function") {
            const upstreamStream = (Readable as any).fromWeb(upstream.body) as NodeJS.ReadableStream;

            // Create a keep-alive heartbeat that fires every 15 seconds
            // to prevent proxies and browsers from closing the idle connection.
            let heartbeatTimer: ReturnType<typeof setInterval> | null = null;
            let streamClosed = false;

            const heartbeatStream = new (Readable as any)({
              read() { /* passive — data comes from upstreamStream or timer */ }
            });

            const closeStream = () => {
              if (streamClosed) return;
              streamClosed = true;
              if (heartbeatTimer) {
                clearInterval(heartbeatTimer);
                heartbeatTimer = null;
              }
              if (!(upstreamStream as any).destroyed) {
                (upstreamStream as any).destroy();
              }
              if (!heartbeatStream.destroyed) {
                heartbeatStream.destroy();
              }
            };

            // Pipe upstream data through
            upstreamStream.on("data", (chunk: Buffer) => {
              if (!heartbeatStream.destroyed) heartbeatStream.push(chunk);
            });
            upstreamStream.on("end", () => {
              if (heartbeatTimer) {
                clearInterval(heartbeatTimer);
                heartbeatTimer = null;
              }
              if (!heartbeatStream.destroyed) heartbeatStream.push(null);
            });
            upstreamStream.on("error", (err: Error) => {
              if (heartbeatTimer) {
                clearInterval(heartbeatTimer);
                heartbeatTimer = null;
              }
              if (!heartbeatStream.destroyed) heartbeatStream.destroy(err);
            });
            heartbeatStream.on("error", () => {
              if (!res.writableEnded) res.end();
            });
            res.once("close", closeStream);

            // Send heartbeat comment every 15 seconds to keep SSE alive
            heartbeatTimer = setInterval(() => {
              if (!heartbeatStream.destroyed) {
                heartbeatStream.push(Buffer.from(": heartbeat\n\n"));
              }
            }, 15000);

            res.status(upstream.status).type(contentType);
            const cacheCtrl = upstream.headers.get("cache-control");
            if (cacheCtrl) res.setHeader("Cache-Control", cacheCtrl);
            else res.setHeader("Cache-Control", "no-cache");
            res.setHeader("Connection", "keep-alive");
            const xAccel = upstream.headers.get("x-accel-buffering");
            if (xAccel) res.setHeader("X-Accel-Buffering", xAccel);
            // Disable Node.js response buffering for SSE
            res.flushHeaders?.();

            heartbeatStream.pipe(res);
            return;
          }
        } catch {
          // Fall through to buffered response
        }
      }

      // For non-streaming responses, use the upstream status directly.
      // FastAPI returns 404 for production /docs — preserve that.
      const body = await upstream.text();
      res.status(upstream.status).type(contentType).send(body);
    } catch (err: any) {
      // Distinguish connection-refused (503) from auth failures (401)
      if (err?.code === "ECONNREFUSED" || err?.cause?.code === "ECONNREFUSED") {
        res.status(503).json({ error: "管理后台暂未启动", upstream: STORAGE_API });
      } else {
        res.status(502).json({ error: "管理后台代理错误" });
      }
    }
  };

  // Static assets proxy — forward /static/admin/* to FastAPI without auth
  // so that admin pages served at :3000/admin can load their JS/CSS.
  app.use("/static/admin", async (req: express.Request, res: express.Response) => {
    try {
      const target = `${STORAGE_API}${req.originalUrl}`;
      const upstream = await fetch(target, { method: "GET" });
      const ct = upstream.headers.get("content-type") || "text/css";
      res.status(upstream.status).type(ct).send(Buffer.from(await upstream.arrayBuffer()));
    } catch { res.status(502).send("Static asset unavailable"); }
  });

  // Register admin proxy for /admin/* and /api/admin/* BEFORE the SPA
  // catch-all.  We use app.use() for prefix matching.
  app.use("/admin", adminProxyHandler);
  app.use("/api/admin", adminProxyHandler);
  app.use("/api/ai/providers", adminProxyHandler);
  app.use("/api/ai/models", adminProxyHandler);
  app.use("/api/ai/seed", adminProxyHandler);
  app.use("/api/ai/health", adminProxyHandler);

  // ═══════════════════════════════════════════════════════════════════════
  // Auth proxy — forwards /api/auth/login, /api/auth/logout, /api/auth/me
  // to FastAPI.  Extracts token from Bearer header or cookie, verifies it,
  // forwards with the verified identity.  For login (no token yet), the
  // path is whitelisted and the raw credentials are forwarded.
  // ═══════════════════════════════════════════════════════════════════════
  const AUTH_PUBLIC_PATHS = new Set([
    "/login",
    "/register/send-code",
    "/register",
    "/password/forgot/send-code",
    "/password/reset",
  ]);
  const authProxyHandler = async (req: express.Request, res: express.Response) => {
    try {
      // req.url is relative to the mount path (/api/auth), e.g. /login, /logout, /me
      const forwardPath = "/api/auth" + req.url;
      const token = _extractToken(req);
      // Check isPublic against the mount-relative path (req.url), not forwardPath
      const isPublic = AUTH_PUBLIC_PATHS.has(req.url);

      let authUser: Record<string, unknown> | null = null;
      if (token) {
        authUser = await verifyToken(token);
      }

      if (!isPublic && !authUser) {
        return res.status(401).json({ error: "请先登录" });
      }

      const forwardHeaders: Record<string, string> = {
        "Content-Type": "application/json",
        Accept: "application/json",
      };
      if (token) {
        forwardHeaders["Authorization"] = `Bearer ${token}`;
      }
      if (authUser) {
        forwardHeaders["X-Authenticated-User-Id"] = String(authUser.id || authUser.user_id || "");
        forwardHeaders["X-Authenticated-User-Role"] = String(authUser.role || "user");
      }

      const target = `${STORAGE_API}${forwardPath}`;
      const upstream = await fetch(target, {
        method: req.method,
        headers: forwardHeaders,
        body: ["GET", "HEAD"].includes(req.method) ? undefined : JSON.stringify(req.body || {}),
      });
      const contentType = upstream.headers.get("content-type") || "application/json; charset=utf-8";

      // Forward Set-Cookie (login sets cookie, logout deletes it)
      try {
        const setCookieValues: string[] = (upstream.headers as any).getSetCookie?.() || [];
        for (const cookie of setCookieValues) {
          res.append("Set-Cookie", cookie);
        }
      } catch {
        const joined = upstream.headers.get("set-cookie");
        if (joined) {
          const parts = joined.split(/,(?=\s*\w+=)/);
          for (const part of parts) {
            res.append("Set-Cookie", part.trim());
          }
        }
      }

      res.status(upstream.status).type(contentType).send(await upstream.text());
    } catch (err: any) {
      if (err?.code === "ECONNREFUSED" || err?.cause?.code === "ECONNREFUSED") {
        res.status(503).json({ error: "认证服务暂未启动", upstream: STORAGE_API });
      } else {
        res.status(502).json({ error: "认证代理错误" });
      }
    }
  };
  app.get("/api/auth/members", async (req, res) => {
    const token = _extractToken(req);
    if (!token) return res.status(401).json({ error: "请先登录" });
    const user = await verifyToken(token);
    if (!user) return res.status(401).json({ error: "登录已过期，请重新登录" });
    const items = await loadRegisteredMembers(token);
    res.json({ items });
  });
  app.use("/api/auth", authProxyHandler);

  // ═══════════════════════════════════════════════════════════════════════
  // Protected routes below — all require a valid JWT
  // ═══════════════════════════════════════════════════════════════════════
  app.use("/api/hr", requireAuth());
  app.use("/api/notifications", requireAuth());
  app.use("/api/assessments", requireAuth());
  app.use("/api/graph", requireAuth());
  app.use("/api/resumes", requireAuth());
  app.use("/api/evaluate", requireAuth());
  app.use("/api/vector", requireAuth());
  // Login-required product routes (any authenticated role)
  app.use("/api/crawler", requireAuth());
  // Admin-only routes
  app.use("/api/ai/settings", requireAdmin());

  app.get("/api/hr/state", async (req,res)=>{
    const userId = authUserId(req);
    const state = await readHrState(userId);
    await loadAssessmentsForUser(userId);
    const owned = assessmentsForUser(userId);
    const candidates = (state.candidates||[]).map((candidate:any)=>applyLibraryEvaluation({...candidate}, owned));
    // #region agent log
    const stages = candidates.map((c:any)=>({id:c.id,name:c.name,stage:c.stage||""}));
    debugUnifyLog("H1", "server.ts:/api/hr/state", "hr state candidates", {
      runId: "post-fix",
      userId,
      total: stages.length,
      archived: stages.filter((c)=>String(c.stage).includes("归档")).length,
      stages,
    });
    debugSessionLog("D", "server.ts:/api/hr/state", "hr state score fields", {
      runId: "post-fix",
      userId,
      candidates: candidates.slice(0, 8).map((c:any)=>({
        id: c.id,
        projectScore: Number(c.projectScore)||0,
        collaborationScore: Number(c.collaborationScore)||0,
        experienceYears: Number(c.experienceYears)||0,
        skillsLen: Array.isArray(c.skills)?c.skills.length:0,
        latestAssessmentScore: c.latestAssessment?.score ?? null,
      })),
    });
    // #endregion
    res.json({ ...state, candidates });
  });
  app.post("/api/hr/seed-demo", async (req, res, next) => {
    try {
      const userId = authUserId(req);
      if (!userId) return res.status(401).json({ error: "请先登录" });
      const result = await seedDemoForUser(userId, { replaceIsolationOnly: true });
      res.status(201).json({ ok: true, message: "已写入展示用模拟简历与评估/面试/特别关注", ...result });
    } catch (error) {
      next(error);
    }
  });
  app.get("/api/hr/favorites",async(req,res)=>{
    const state=await readHrState(authUserId(req));
    const authUser=(req as any).authUser||{};
    const userId=Number(authUser.id||authUser.user_id);
    await loadAssessmentsForUser(userId);
    const owned=assessmentsForUser(userId);
    const items=state.favorites.map(id=>state.candidates.find(candidate=>candidate.id===id)).filter(Boolean).map(candidate=>applyLibraryEvaluation({...candidate},owned));
    res.json({items});
  });
  app.put("/api/hr/favorites/:candidateId",async(req,res,next)=>{try{const state=await readHrState(authUserId(req));const candidate=state.candidates.find(item=>item.id===req.params.candidateId);if(!candidate)return res.status(404).json({error:"候选人不存在"});if(!state.favorites.includes(candidate.id))state.favorites.unshift(candidate.id);await lockedWrite(()=>writeHrState(state, authUserId(req)));res.json({favorite:true,candidateId:candidate.id})}catch(error){next(error)}});
  app.delete("/api/hr/favorites/:candidateId",async(req,res,next)=>{try{const state=await readHrState(authUserId(req));state.favorites=state.favorites.filter(id=>id!==req.params.candidateId);await lockedWrite(()=>writeHrState(state, authUserId(req)));res.json({favorite:false,candidateId:req.params.candidateId})}catch(error){next(error)}});
  app.post("/api/hr/candidates", async (req,res,next)=>{try{
    const avatarInput=String(req.body.avatar||"");
    if(avatarInput&&(!/^data:image\/(png|jpe?g|webp);base64,/.test(avatarInput)||avatarInput.length>1_500_000)){
      return res.status(400).json({error:"头像格式不支持或图片过大，请上传 2MB 以内的 png/jpg/webp 图片"});
    }
    const state=await readHrState(authUserId(req));const item={id:crypto.randomUUID(),name:String(req.body.name||"匿名候选人").trim()||"匿名候选人",email:String(req.body.email||""),phone:String(req.body.phone||""),stage:String(req.body.stage||"待评估"),skills:Array.isArray(req.body.skills)?req.body.skills:String(req.body.skills||"").split(/[,，、]/).filter(Boolean),experienceYears:Number(req.body.experienceYears||0),education:String(req.body.education||"未填写"),projectScore:Number(req.body.projectScore||0),collaborationScore:Number(req.body.collaborationScore||0),profileText:String(req.body.profileText||req.body.resumeText||""),avatar:avatarInput||undefined,createdAt:new Date().toISOString()};state.candidates.unshift(item);await lockedWrite(()=>writeHrState(state, authUserId(req), { persistCandidates: true }));
    // #region agent log
    const uid=authUserId(req);
    await loadAssessmentsForUser(uid);
    debugUnifyLog("H2", "server.ts:POST /api/hr/candidates", "candidate created without assessment upsert", {
      userId: uid,
      candidateId: item.id,
      name: item.name,
      stage: item.stage,
      assessmentCount: assessmentsForUser(uid).filter((a)=>a.candidateId===item.id || a.candidateName===item.name).length,
    });
    // #endregion
    const vectorCapture=await captureTalentVector(item,_extractToken(req));res.status(201).json({...item,vectorCapture})}catch(e){next(e)}});
  app.post("/api/hr/candidates/archive", async (req,res,next)=>{try{
    debugUnifyLog("H2", "server.ts:POST /api/hr/candidates/archive", "archive handler enter", {
      runId: "post-fix",
      userId: authUserId(req),
      candidateId: String(req.body?.candidateId||""),
      name: String(req.body?.name||""),
      hasAssessment: Boolean(req.body?.assessment),
    });
    const avatarInput=String(req.body.avatar||"");
    if(avatarInput&&(!/^data:image\/(png|jpe?g|webp);base64,/.test(avatarInput)||avatarInput.length>1_500_000)){
      return res.status(400).json({error:"头像格式不支持或图片过大，请上传 2MB 以内的 png/jpg/webp 图片"});
    }
    const userId=authUserId(req);
    const state=await readHrState(userId);
    const requestedId=String(req.body.candidateId||"").trim();
    const name=String(req.body.name||"匿名候选人").trim()||"匿名候选人";
    let candidate=(requestedId&&state.candidates.find((item)=>item.id===requestedId))
      || state.candidates.find((item)=>item.name===name);
    const skills=Array.isArray(req.body.skills)?req.body.skills:String(req.body.skills||"").split(/[,，、]/).filter(Boolean);
    if(!candidate){
      candidate={
        id:crypto.randomUUID(),
        name,
        email:String(req.body.email||""),
        phone:String(req.body.phone||""),
        stage:"已归档",
        skills,
        experienceYears:Number(req.body.experienceYears||0),
        education:String(req.body.education||"未填写"),
        projectScore:Number(req.body.projectScore||0),
        collaborationScore:Number(req.body.collaborationScore||0),
        profileText:String(req.body.profileText||req.body.resumeText||""),
        avatar:avatarInput||undefined,
        createdAt:new Date().toISOString(),
      };
      state.candidates.unshift(candidate);
    }else{
      candidate.name=name;
      candidate.stage="已归档";
      candidate.education=String(req.body.education||candidate.education||"未填写");
      candidate.experienceYears=Number(req.body.experienceYears ?? candidate.experienceYears ?? 0);
      candidate.skills=skills.length?skills:candidate.skills;
      if(req.body.profileText||req.body.resumeText) candidate.profileText=String(req.body.profileText||req.body.resumeText||"");
      if(avatarInput) candidate.avatar=avatarInput;
    }
    const job=resolveArchiveJob(req.body||{});
    let assessment=null;
    if(req.body.assessment&&typeof req.body.assessment==="object"&&job){
      assessment=await persistCandidateAssessment(userId, candidate, req.body.assessment, job);
      candidate.projectScore=assessment.score;
      candidate.collaborationScore=assessment.radar.collaboration;
    }
    await loadAssessmentsForUser(userId);
    syncCandidateJobFits(candidate, assessmentsForUser(userId), { force: true });
    await lockedWrite(()=>writeHrState(state, userId, { persistCandidates: true }));
    if(!assessment){
      assessment=latestAssessmentForCandidate(assessmentsForUser(userId), candidate);
    }
    // #region agent log
    debugUnifyLog("H2", "server.ts:POST /api/hr/candidates/archive", "archive unified candidate+assessment", {
      runId: "post-fix",
      userId,
      candidateId: candidate.id,
      name: candidate.name,
      stage: candidate.stage,
      assessmentId: assessment?.id||"",
      assessmentCount: assessmentsForUser(userId).filter((item)=>item.candidateId===candidate.id || item.candidateName===candidate.name).length,
    });
    // #endregion
    const vectorCapture=await captureTalentVector(candidate,_extractToken(req));
    res.status(201).json({...candidate,assessment,vectorCapture});
  }catch(e){next(e)}});
  // ── Node server liveness ──────────────────────────────────────────────
  app.get("/api/health", (_req, res) => {
    const sourceFp = process.env.SOURCE_FINGERPRINT || "";
    res.json({
      status: "ok",
      service: "xh-202621-frontend-gateway",
      sourceFingerprint: sourceFp,
      upstreams: {
        storage: STORAGE_API,
        java: JAVA_API,
      },
      nodeVersion: process.version,
    });
  });

  app.get("/api/vector/health",async(_req,res)=>{try{const response=await fetch(`${STORAGE_API}/api/talent-vectors/health`,{signal:AbortSignal.timeout(1800)});res.status(response.status).send(await response.text())}catch{res.status(503).json({status:"unavailable",detail:"Milvus 向量服务未启动"})}});
  // ── Interviews CRUD ──────────────────────────────────────────────────────
  const VALID_STATUSES=["pending","scheduled","in_progress","completed","cancelled"];
  app.get("/api/hr/interviews",async(req,res,next)=>{try{
    const state=await readHrState(authUserId(req));
    let list=state.interviews;
    const q=req.query as Record<string,string>;
    if(q.status&&VALID_STATUSES.includes(q.status)) list=list.filter(iv=>iv.status===q.status);
    if(q.candidateId) list=list.filter(iv=>iv.candidateId===q.candidateId);
    if(q.jobTitle) list=list.filter(iv=>String(iv.jobTitle||"").includes(q.jobTitle!));
    if(q.tag) list=list.filter(iv=>(iv.tagIds||[]).includes(q.tag));
    if(q.dateFrom) list=list.filter(iv=>new Date(iv.startsAt)>=new Date(q.dateFrom!));
    if(q.dateTo) list=list.filter(iv=>new Date(iv.startsAt)<=new Date(q.dateTo!));
    if(q.isPinned==="1") list=list.filter(iv=>Boolean(iv.isPinned));
    if(q.onlyFavorites==="1") list=list.filter(iv=>state.favorites.includes(iv.candidateId));
    if(q.owner) list=list.filter(iv=>String(iv.recruiterOwner||"")===q.owner);
    if(q.search){const s=q.search.toLowerCase();list=list.filter(iv=>`${iv.candidateName}${iv.jobTitle}${iv.recruiterOwner||""}${iv.coordinator||""}${(iv.interviewers||[]).join(" ")}${iv.title}`.toLowerCase().includes(s))}
    if(q.round) list=list.filter(iv=>iv.round===q.round);
    if(q.priority) list=list.filter(iv=>iv.priority===q.priority);
    // sort by startsAt descending (newest first)
    list=[...list].sort((a,b)=>new Date(String(b.startsAt||"")).getTime()-new Date(String(a.startsAt||"")).getTime());
    // pagination
    const page=Math.max(1,Number(q.page)||1);
    const pageSize=Math.min(100,Math.max(1,Number(q.pageSize)||200));
    const total=list.length;
    const items=list.slice((page-1)*pageSize,page*pageSize);
    res.json({items,total,page,pageSize});
  }catch(e){next(e)}});

  app.get("/api/hr/interviews/:id",async(req,res,next)=>{try{
    const state=await readHrState(authUserId(req));
    const iv=state.interviews.find(x=>x.id===req.params.id);
    if(!iv) return res.status(404).json({error:"面试记录不存在"});
    res.json(iv);
  }catch(e){next(e)}});

  app.post("/api/hr/interviews",async(req,res,next)=>{try{
    const state=await readHrState(authUserId(req));
    const body=req.body||{};
    // validate
    if(!body.candidateId) return res.status(400).json({error:"请选择候选人"});
    const candidate=state.candidates.find(c=>c.id===body.candidateId);
    if(!candidate) return res.status(400).json({error:"候选人不存在"});
    if(!body.startsAt) return res.status(400).json({error:"请设置面试开始时间"});
    if(!body.endsAt) return res.status(400).json({error:"请设置面试结束时间"});
    if(new Date(body.endsAt)<=new Date(body.startsAt)) return res.status(400).json({error:"结束时间必须晚于开始时间"});
    if(body.status&&!VALID_STATUSES.includes(body.status)) return res.status(400).json({error:`状态值无效，允许：${VALID_STATUSES.join(", ")}`});
    const members=await getAssignableMembers(req);
    const recruiterOwner=resolveMember(members,body.recruiterOwnerId,"招聘负责人",true)!;
    const coordinator=resolveMember(members,body.coordinatorId,"面试协调人");
    const requestedInterviewerIds=Array.isArray(body.interviewerIds)?body.interviewerIds:[];
    const interviewerMembers=requestedInterviewerIds.map((id:unknown)=>resolveMember(members,id,"面试官",true)!);
    const now=new Date().toISOString();
    const item={
      id:crypto.randomUUID(),
      candidateId:body.candidateId,
      candidateName:candidate.name||"匿名候选人",
      jobId:body.jobId||"",
      jobTitle:body.jobTitle||"待定岗位",
      title:body.title||`${candidate.name||"匿名候选人"} · ${body.round||"面试"}`,
      startsAt:body.startsAt,
      endsAt:body.endsAt,
      timezone:body.timezone||"Asia/Shanghai",
      format:body.format||"视频",
      customFormat:body.customFormat||"",
      location:body.location||"",
      meetingUrl:body.meetingUrl||"",
      recruiterOwnerId:recruiterOwner.id,
      recruiterOwner:recruiterOwner.name,
      coordinatorId:coordinator?.id??null,
      coordinator:coordinator?.name||"",
      interviewerIds:interviewerMembers.map(member=>member.id),
      interviewers:interviewerMembers.map(member=>member.name),
      round:body.round||"初试",
      customRound:body.customRound||"",
      status:body.status||"scheduled",
      priority:body.priority||"普通",
      customPriority:body.customPriority||"",
      tagIds:Array.isArray(body.tagIds)?body.tagIds:[],
      focusAreas:Array.isArray(body.focusAreas)?body.focusAreas.filter(Boolean):[],
      questions:Array.isArray(body.questions)?body.questions.filter(Boolean):[],
      internalNotes:body.internalNotes||"",
      candidateNotes:body.candidateNotes||"",
      contactStatus:body.contactStatus||"not_contacted",
      reminderMinutes:typeof body.reminderMinutes==="number"?body.reminderMinutes:30,
      isPinned:Boolean(body.isPinned),
      createdAt:now,
      updatedAt:now,
    };
    state.interviews.unshift(item);
    if(candidate) candidate.stage="待面试";
    state.notifications=buildNotifications(state.interviews,state.candidates,state.notifications||[]);
    await lockedWrite(()=>writeHrState(state, authUserId(req)));
    res.status(201).json(item);
  }catch(e){next(e)}});

  app.patch("/api/hr/interviews/:id",async(req,res,next)=>{try{
    const state=await readHrState(authUserId(req));
    const iv=state.interviews.find(x=>x.id===req.params.id);
    if(!iv) return res.status(404).json({error:"面试记录不存在"});
    const body=req.body||{};
    // validate time if both provided
    if(body.startsAt||body.endsAt){
      const startsAt=body.startsAt||iv.startsAt;
      const endsAt=body.endsAt||iv.endsAt;
      if(new Date(endsAt)<=new Date(startsAt)) return res.status(400).json({error:"结束时间必须晚于开始时间"});
    }
    if(body.status&&!VALID_STATUSES.includes(body.status)) return res.status(400).json({error:`状态值无效`});
    if(body.recruiterOwnerId!==undefined||body.coordinatorId!==undefined||body.interviewerIds!==undefined){
      const members=await getAssignableMembers(req);
      if(body.recruiterOwnerId!==undefined){
        const recruiterOwner=resolveMember(members,body.recruiterOwnerId,"招聘负责人",true)!;
        iv.recruiterOwnerId=recruiterOwner.id;
        iv.recruiterOwner=recruiterOwner.name;
      }
      if(body.coordinatorId!==undefined){
        const coordinator=resolveMember(members,body.coordinatorId,"面试协调人");
        iv.coordinatorId=coordinator?.id??null;
        iv.coordinator=coordinator?.name||"";
      }
      if(body.interviewerIds!==undefined){
        const ids=Array.isArray(body.interviewerIds)?body.interviewerIds:[];
        const interviewerMembers=ids.map((id:unknown)=>resolveMember(members,id,"面试官",true)!);
        iv.interviewerIds=interviewerMembers.map(member=>member.id);
        iv.interviewers=interviewerMembers.map(member=>member.name);
      }
    }
    // allowed update keys
    const allowed=["startsAt","endsAt","timezone","format","customFormat","location","meetingUrl","round","customRound","status","priority","customPriority","tagIds","focusAreas","questions","internalNotes","candidateNotes","contactStatus","reminderMinutes","isPinned","title","jobTitle","jobId","candidateId"];
    for(const key of allowed){
      if(body[key]!==undefined){
        if(Array.isArray(body[key])) (iv as any)[key]=body[key].filter(Boolean);
        else (iv as any)[key]=body[key];
      }
    }
    // legacy compat keys
    if(body.interviewer&&!Array.isArray(body.interviewers)) iv.interviewers=[String(body.interviewer)];
    if(body.notes&&!body.internalNotes) iv.internalNotes=String(body.notes);
    if(body.tags&&!body.tagIds) iv.tagIds=body.tags.map(String).filter(Boolean);
    iv.updatedAt=new Date().toISOString();
    // update candidate stage
    const candidate=state.candidates.find(c=>c.id===iv.candidateId);
    if(candidate){
      const s=iv.status;
      if(s==="completed") candidate.stage="已面试";
      else if(s==="cancelled") candidate.stage="待评估";
      else if(s==="scheduled"||s==="in_progress") candidate.stage="待面试";
    }
    state.notifications=buildNotifications(state.interviews,state.candidates,state.notifications||[]);
    await lockedWrite(()=>writeHrState(state, authUserId(req)));
    res.json(iv);
  }catch(e){next(e)}});

  app.delete("/api/hr/interviews/:id",async(req,res,next)=>{try{
    const state=await readHrState(authUserId(req));
    const idx=state.interviews.findIndex(x=>x.id===req.params.id);
    if(idx===-1) return res.status(404).json({error:"面试记录不存在"});
    state.interviews.splice(idx,1);
    state.notifications=buildNotifications(state.interviews,state.candidates,state.notifications||[]);
    await lockedWrite(()=>writeHrState(state, authUserId(req)));
    res.json({deleted:true,id:req.params.id});
  }catch(e){next(e)}});

  // ── Interview Tags CRUD ──────────────────────────────────────────────────
  app.get("/api/hr/interview-tags",async(req,res,next)=>{try{
    const state=await readHrState(authUserId(req));
    res.json({items:state.interviewTags||[]});
  }catch(e){next(e)}});

  app.post("/api/hr/interview-tags",async(req,res,next)=>{try{
    const state=await readHrState(authUserId(req));
    const name=String(req.body.name||"").trim();
    if(!name) return res.status(400).json({error:"标签名称不能为空"});
    if((state.interviewTags||[]).some(t=>t.name===name)) return res.status(400).json({error:"标签名称已存在"});
    const tag={id:crypto.randomUUID(),name,color:req.body.color||"#6366f1",createdAt:new Date().toISOString()};
    state.interviewTags=(state.interviewTags||[]).concat([tag]);
    await lockedWrite(()=>writeHrState(state, authUserId(req)));
    res.status(201).json(tag);
  }catch(e){next(e)}});

  app.patch("/api/hr/interview-tags/:id",async(req,res,next)=>{try{
    const state=await readHrState(authUserId(req));
    const tag=(state.interviewTags||[]).find(t=>t.id===req.params.id);
    if(!tag) return res.status(404).json({error:"标签不存在"});
    if(req.body.name!==undefined) tag.name=String(req.body.name).trim();
    if(req.body.color!==undefined) tag.color=String(req.body.color);
    await lockedWrite(()=>writeHrState(state, authUserId(req)));
    res.json(tag);
  }catch(e){next(e)}});

  app.delete("/api/hr/interview-tags/:id",async(req,res,next)=>{try{
    const state=await readHrState(authUserId(req));
    const tagIdx=(state.interviewTags||[]).findIndex(t=>t.id===req.params.id);
    if(tagIdx===-1) return res.status(404).json({error:"标签不存在"});
    // remove tag from all interviews
    state.interviews.forEach(iv=>{if(iv.tagIds) iv.tagIds=iv.tagIds.filter((tid:string)=>tid!==req.params.id)});
    state.interviewTags!.splice(tagIdx,1);
    await lockedWrite(()=>writeHrState(state, authUserId(req)));
    res.json({deleted:true,id:req.params.id});
  }catch(e){next(e)}});

  // ── Candidate detail ─────────────────────────────────────────────────────
  app.get("/api/hr/candidates/:id",async(req,res,next)=>{try{
    const userId=authUserId(req);
    const state=await readHrState(userId);
    const c=state.candidates.find(x=>x.id===req.params.id);
    if(!c) return res.status(404).json({error:"候选人不存在"});
    await loadAssessmentsForUser(userId);
    res.json(applyLibraryEvaluation({...c}, assessmentsForUser(userId)));
  }catch(e){next(e)}});

  app.patch("/api/hr/candidates/:id",async(req,res,next)=>{try{
    const state=await readHrState(authUserId(req));
    const c=state.candidates.find(x=>x.id===req.params.id);
    if(!c) return res.status(404).json({error:"候选人不存在"});
    if(req.body.avatar!==undefined){
      const avatar=String(req.body.avatar||"");
      if(avatar&&(!/^data:image\/(png|jpe?g|webp);base64,/.test(avatar)||avatar.length>1_500_000)){
        return res.status(400).json({error:"头像格式不支持或图片过大，请上传 2MB 以内的 png/jpg/webp 图片"});
      }
    }
    const allowed=["name","email","phone","stage","education","experienceYears","profileText","avatar"];
    for(const key of allowed){if(req.body[key]!==undefined) (c as any)[key]=req.body[key]}
    if(req.body.skills) c.skills=Array.isArray(req.body.skills)?req.body.skills:String(req.body.skills).split(/[,，、]/).filter(Boolean);
    await lockedWrite(()=>writeHrState(state, authUserId(req), { persistCandidates: true }));
    // #region agent log
    const uid=authUserId(req);
    await loadAssessmentsForUser(uid);
    debugUnifyLog("H2", "server.ts:PATCH /api/hr/candidates", "candidate patched", {
      userId: uid,
      candidateId: c.id,
      name: c.name,
      stage: c.stage,
      assessmentCount: assessmentsForUser(uid).filter((a)=>a.candidateId===c.id || a.candidateName===c.name).length,
    });
    // #endregion
    res.json(c);
  }catch(e){next(e)}});

  app.delete("/api/hr/candidates/:id",async(req,res,next)=>{try{
    const userId=authUserId(req);
    const candidateId=String(req.params.id||"").trim();
    if(!candidateId) return res.status(400).json({error:"缺少候选人编号"});
    const state=await readHrState(userId);
    const candidate=state.candidates.find(item=>item.id===candidateId);
    const candidateName=String(candidate?.name||req.body?.name||"").trim();
    state.candidates=state.candidates.filter(item=>item.id!==candidateId);
    state.favorites=state.favorites.filter(id=>id!==candidateId);
    if(Array.isArray(state.developmentPlans)){
      state.developmentPlans=state.developmentPlans.filter((plan:Record<string,any>)=>plan.candidateId!==candidateId);
    }
    const deletedCandidateIds=Array.from(new Set([...(await readDeletedCandidateIds()), candidateId]));
    await lockedWrite(async()=>{
      await writeSharedCandidates(state.candidates||[], { deletedCandidateIds });
      await writeHrState(state, userId);
    });
    await loadAssessmentsForUser(userId);
    const before=history.length;
    history.splice(0, history.length, ...history.filter(item=>{
      if(item.candidateId && item.candidateId===candidateId) return false;
      if(candidateName && (item.candidateName||"匿名候选人")===candidateName) return false;
      return true;
    }));
    const removedAssessments=before-history.length;
    await persistAssessmentsForUser(userId);
    try { clearJobFitCache.run(candidateId); } catch {}
    // #region agent log
    debugUnifyLog("D1", "server.ts:DELETE /api/hr/candidates/:id", "candidate deleted from results+pool", {
      runId: "post-fix",
      userId,
      candidateId,
      candidateName,
      removedAssessments,
      remainingCandidates: state.candidates.length,
      remainingAssessments: history.length,
    });
    // #endregion
    res.json({deleted:true,candidateId,removedAssessments});
  }catch(e){next(e)}});

  app.delete("/api/assessments/:id",async(req,res,next)=>{try{
    const userId=authUserId(req);
    await loadAssessmentsForUser(userId);
    const assessmentId=String(req.params.id||"").trim();
    const idx=history.findIndex(item=>item.id===assessmentId);
    if(idx<0) return res.status(404).json({error:"评估记录不存在"});
    const removed=history.splice(idx,1)[0];
    await persistAssessmentsForUser(userId);
    debugUnifyLog("D1", "server.ts:DELETE /api/assessments/:id", "assessment record deleted", {
      runId: "post-fix",
      userId,
      assessmentId,
      candidateId: removed.candidateId||"",
      name: removed.candidateName||"",
    });
    res.json({deleted:true,id:assessmentId});
  }catch(e){next(e)}});

  // ── Talent development plans ────────────────────────────────────────────
  // This is the first persistent HR-only talent-development slice. Plans are
  // stored in the same locked HR state repository as candidates/interviews so
  // they survive gateway restarts and cannot be lost through concurrent writes.
  app.get("/api/hr/learning-resources/search",async(req,res,next)=>{try{
    const query=String(req.query.q||"").trim();
    if(query.length<2)return res.status(400).json({error:"请提供至少 2 个字符的技能关键词"});
    const result=await searchMicrosoftLearnResources({
      query,
      token:String(process.env.MICROSOFT_LEARN_API_TOKEN||""),
      endpoint:String(process.env.MICROSOFT_LEARN_API_URL||"https://learn.microsoft.com/api/v1/modules"),
      limit:Math.min(12,Math.max(1,Number(req.query.limit||6))),
    });
    res.json({query,...result});
  }catch(e){next(e)}});

  app.get("/api/hr/development-plans",async(req,res,next)=>{try{
    const state=await readHrState(authUserId(req));
    const items=(state.developmentPlans||[])
      .map((plan:Record<string,any>)=>({
        ...plan,
        candidate:state.candidates.find(candidate=>candidate.id===plan.candidateId)||null,
        progress:Array.isArray(plan.tasks)&&plan.tasks.length
          ?Math.round(plan.tasks.filter((task:any)=>task.status==="completed").length/plan.tasks.length*100)
          :0,
      }))
      .sort((a:Record<string,any>,b:Record<string,any>)=>String(b.updatedAt||b.createdAt).localeCompare(String(a.updatedAt||a.createdAt)));
    res.json({items});
  }catch(e){next(e)}});

  app.post("/api/hr/development-plans",async(req,res,next)=>{try{
    const state=await readHrState(authUserId(req));
    const candidateId=String(req.body.candidateId||"").trim();
    const candidate=state.candidates.find(item=>item.id===candidateId);
    if(!candidate)return res.status(404).json({error:"候选人不存在"});
    const duplicate=(state.developmentPlans||[]).find(plan=>plan.candidateId===candidateId&&["draft","active","paused"].includes(plan.status));
    if(duplicate)return res.status(409).json({error:"该人才已有进行中的培养方案",planId:duplicate.id});

    const authUser=(req as any).authUser||{};
    const userId=Number(authUser.id||authUser.user_id);
    await loadAssessmentsForUser(userId);
    const latestAssessment=latestAssessmentForCandidate(assessmentsForUser(userId), candidate);
    const gaps=(Array.isArray(req.body.skillGaps)?req.body.skillGaps:latestAssessment?.skillGaps||[])
      .map((item:any)=>String(item).trim()).filter(Boolean).slice(0,6);
    const targetJob=String(req.body.targetJob||latestAssessment?.jobTitle||candidate.targetPosition||"目标岗位").trim();
    const owner=String(req.body.owner||"HR 负责人").trim()||"HR 负责人";
    const durationDays=Math.min(180,Math.max(30,Number(req.body.durationDays||90)));
    const now=new Date().toISOString();
    const focus=gaps.length?gaps:["岗位实践","业务理解","协作与沟通"];
    const requestGapDetails=Array.isArray(req.body.skillGapDetails)?req.body.skillGapDetails:[];
    const assessmentGapDetails=Array.isArray(latestAssessment?.matching?.missingSkills)?latestAssessment.matching.missingSkills:[];
    const availableDetails=requestGapDetails.length?requestGapDetails:assessmentGapDetails;
    const gapDetails:LearningGap[]=focus.map((skill:string,index:number)=>{
      const detail=availableDetails.find((item:any)=>String(item.skill)===skill)||{};
      return {
        skill,
        weight:Number(detail.weight||Math.max(1,focus.length-index)),
        dimension:String(detail.dimension||"工程实践"),
        prerequisites:Array.isArray(detail.prerequisites)?detail.prerequisites.map(String):[],
        learningOrder:Number(detail.learningOrder||index+1),
        sourceRequirement:String(detail.requirementEvidence?.sourceRequirement||detail.sourceRequirement||""),
      };
    });
    const tasks=generateLearningTasks(gapDetails,targetJob,owner,durationDays).map(task=>({...task,id:crypto.randomUUID()}));
    const item={
      id:crypto.randomUUID(),
      candidateId,
      candidateName:candidate.name||"匿名候选人",
      targetJob,
      sourceAssessmentId:latestAssessment?.id||null,
      baselineScore:Number(req.body.baselineScore??latestAssessment?.score??0),
      targetScore:Math.min(100,Math.max(Number(req.body.targetScore||80),Number(latestAssessment?.score||0)+5)),
      skillGaps:focus,
      owner,
      mentor:String(req.body.mentor||"").trim(),
      status:String(req.body.status||"active"),
      durationDays,
      startDate:String(req.body.startDate||now.slice(0,10)),
      reviewDate:String(req.body.reviewDate||new Date(Date.now()+durationDays*86400000).toISOString().slice(0,10)),
      summary:String(req.body.summary||`${candidate.name||"该人才"}具备培养潜力，围绕 ${focus.slice(0,3).join("、")} 建立阶段目标，并通过真实项目证据进行复评。`),
      tasks,
      reviews:[],
      createdAt:now,
      updatedAt:now,
    };
    state.developmentPlans=[item,...(state.developmentPlans||[])];
    candidate.stage="培养中";
    await lockedWrite(()=>writeHrState(state, authUserId(req)));
    res.status(201).json({...item,candidate,progress:0});
  }catch(e){next(e)}});

  app.patch("/api/hr/development-plans/:id",async(req,res,next)=>{try{
    const state=await readHrState(authUserId(req));
    const plan=(state.developmentPlans||[]).find(item=>item.id===req.params.id);
    if(!plan)return res.status(404).json({error:"培养方案不存在"});
    const allowed=["targetJob","targetScore","owner","mentor","status","reviewDate","summary"];
    for(const key of allowed){
      if(req.body[key]!==undefined)plan[key]=key==="targetScore"?Math.min(100,Math.max(0,Number(req.body[key]))):String(req.body[key]);
    }
    if(Array.isArray(req.body.tasks)){
      const updates=new Map(req.body.tasks.map((task:any)=>[String(task.id),task]));
      plan.tasks=(plan.tasks||[]).map((task:any)=>{
        const update=updates.get(String(task.id)) as Record<string,any>|undefined;
        if(!update)return task;
        const status=["pending","in_progress","completed"].includes(String(update.status))?String(update.status):task.status;
        return {...task,status,completedAt:status==="completed"?(task.completedAt||new Date().toISOString()):null};
      });
    }
    const completed=(plan.tasks||[]).filter((task:any)=>task.status==="completed").length;
    if(plan.tasks?.length&&completed===plan.tasks.length)plan.status="completed";
    plan.updatedAt=new Date().toISOString();
    await lockedWrite(()=>writeHrState(state, authUserId(req)));
    res.json({...plan,progress:plan.tasks?.length?Math.round(completed/plan.tasks.length*100):0});
  }catch(e){next(e)}});

  app.post("/api/hr/development-plans/:id/reviews",async(req,res,next)=>{try{
    const userId=authUserId(req);
    const state=await readHrState(userId);
    const plan=(state.developmentPlans||[]).find(item=>item.id===req.params.id);
    if(!plan)return res.status(404).json({error:"培养方案不存在"});
    const completedTasks=(plan.tasks||[]).filter((task:any)=>task.status==="completed");
    if(!completedTasks.length)return res.status(409).json({error:"至少完成一项阶段任务后才能记录学习成效复评"});
    const authUser=(req as any).authUser||{};
    const numericUserId=Number(authUser.id||authUser.user_id);
    await loadAssessmentsForUser(numericUserId);
    const sourceAssessmentId=String(req.body.sourceAssessmentId||"").trim();
    const sourceAssessment=sourceAssessmentId
      ? assessmentsForUser(numericUserId).find(item=>item.id===sourceAssessmentId)
      : null;
    if(sourceAssessmentId&&!sourceAssessment)return res.status(404).json({error:"复评记录不存在或不属于当前用户"});
    if(sourceAssessment?.candidateId&&String(sourceAssessment.candidateId)!==String(plan.candidateId)){
      return res.status(400).json({error:"复评记录与培养对象不一致"});
    }
    if(!sourceAssessment&&(req.body.scoreAfter===undefined||req.body.scoreAfter==="")){
      return res.status(400).json({error:"请提供复评分数或关联同一候选人的复评记录"});
    }
    const previousReviews=Array.isArray(plan.reviews)?plan.reviews:[];
    const scoreBefore=previousReviews.length
      ?Number(previousReviews[previousReviews.length-1].scoreAfter)
      :Number(plan.baselineScore||0);
    const evidence=Array.isArray(req.body.evidence)
      ?req.body.evidence
      :String(req.body.evidence||"").split(/\r?\n|[；;]/);
    const observedAt=String(req.body.observedAt||new Date().toISOString());
    if(!Number.isFinite(Date.parse(observedAt)))return res.status(400).json({error:"observedAt 不是有效时间"});
    const review=evaluateLearningOutcome({
      scoreBefore,
      scoreAfter:sourceAssessment?Number(sourceAssessment.score):Number(req.body.scoreAfter),
      targetScore:Number(plan.targetScore||100),
      evidence:evidence.map(String),
      assessor:String(req.body.assessor||plan.owner||"HR 负责人"),
      observedAt,
      sourceAssessmentId:sourceAssessment?.id||null,
    });
    if(Date.parse(review.observedAt)<Date.parse(`${plan.startDate}T00:00:00Z`)){
      return res.status(400).json({error:"复评时间不能早于培养方案开始时间"});
    }
    const savedReview={id:crypto.randomUUID(),...review,createdAt:new Date().toISOString()};
    plan.reviews=[...previousReviews,savedReview];
    plan.latestScore=review.scoreAfter;
    plan.effectStatus=review.status;
    if(review.status==="met_target"&&completedTasks.length===(plan.tasks||[]).length)plan.status="completed";
    plan.updatedAt=new Date().toISOString();
    await lockedWrite(()=>writeHrState(state,userId));
    res.status(201).json({review:savedReview,plan:{...plan,progress:plan.tasks?.length?Math.round(completedTasks.length/plan.tasks.length*100):0}});
  }catch(e){next(e)}});

  app.delete("/api/hr/development-plans/:id",async(req,res,next)=>{try{
    const state=await readHrState(authUserId(req));
    const before=(state.developmentPlans||[]).length;
    state.developmentPlans=(state.developmentPlans||[]).filter(item=>item.id!==req.params.id);
    if(state.developmentPlans.length===before)return res.status(404).json({error:"培养方案不存在"});
    await lockedWrite(()=>writeHrState(state, authUserId(req)));
    res.json({deleted:true,id:req.params.id});
  }catch(e){next(e)}});

  // ── Enhanced Notifications ──────────────────────────────────────────────
  app.get("/api/notifications",async(req,res)=>{try{
    const state=await readHrState(authUserId(req));
    const items=(state.notifications||[]).sort((a,b)=>String(b.time).localeCompare(String(a.time))).slice(0,20);
    const unread=items.filter(n=>!n.readAt).length;
    res.json({items,unread});
  }catch{res.json({items:[],unread:0})}});

  app.patch("/api/notifications/:id/read",async(req,res,next)=>{try{
    const state=await readHrState(authUserId(req));
    const n=(state.notifications||[]).find(x=>x.id===req.params.id);
    if(!n) return res.status(404).json({error:"通知不存在"});
    n.readAt=new Date().toISOString();
    await lockedWrite(()=>writeHrState(state, authUserId(req)));
    res.json(n);
  }catch(e){next(e)}});

  app.post("/api/notifications/read-all",async(req,res,next)=>{try{
    const state=await readHrState(authUserId(req));
    const now=new Date().toISOString();
    (state.notifications||[]).forEach(n=>{if(!n.readAt) n.readAt=now});
    await lockedWrite(()=>writeHrState(state, authUserId(req)));
    res.json({marked:true});
  }catch(e){next(e)}});
  app.post("/api/hr/jobs", async (req,res,next)=>{try{const state=await readHrState(authUserId(req));const item={...req.body,id:crypto.randomUUID(),createdAt:new Date().toISOString(),source:"HR手动创建"};state.jobs.unshift(item);await writeHrState(state, authUserId(req));res.status(201).json(item)}catch(e){next(e)}});
  app.delete("/api/hr/jobs/:jobId", async (req,res,next)=>{try{const state=await readHrState(authUserId(req));const before=state.jobs.length;state.jobs=state.jobs.filter((job:any)=>job.id!==req.params.jobId);if(state.jobs.length===before)return res.status(404).json({error:"岗位不存在或并非手动创建"});await writeHrState(state, authUserId(req));res.json({deleted:true,jobId:req.params.jobId})}catch(e){next(e)}});

  app.get("/api/crawler/status", (_req,res)=>res.json(crawlerState));
  app.post("/api/crawler/refresh", (req,res)=>{
    if(crawlerState.status==="running")return res.status(409).json(crawlerState);
    const script=path.join(projectRoot,"scripts","refresh_jobs_runtime.py");
    const mode=req.body?.mode==="deep"?"deep":"quick";const allowed=["tencent","huawei","baidu","meituan"];const selected=(Array.isArray(req.body?.sources)?req.body.sources:[]).filter((x:any)=>allowed.includes(String(x)));const sources=mode==="deep"?"china,imports":(selected.length?selected:allowed).join(",");const target=mode==="deep"?Math.max(10000,Number(req.body?.target||100000)):Math.min(3000,Math.max(100,Number(req.body?.target||1000)));
    crawlerState={status:"running",startedAt:new Date().toISOString(),finishedAt:"",message:mode==="deep"?"后端深度岗位采集正在运行":`正在从 ${selected.length||allowed.length} 个公开招聘源快速采集`,pid:0};
    const child=spawn(process.env.PYTHON_COMMAND||"python",[script],{cwd:projectRoot,windowsHide:true,env:{...process.env,CRAWL_RESET:"0",CHINA_JOB_TARGET:String(target),CHINA_JOB_SOURCES:sources,CHINA_JOB_BALANCED:"1",ENABLE_TENCENT:"1",ENABLE_IMPORTS:mode==="deep"?"1":"0"},stdio:"ignore"});
    crawlerState.pid=child.pid||0;
    child.on("error",err=>{crawlerState={...crawlerState,status:"failed",finishedAt:new Date().toISOString(),message:`采集启动失败：${err.message}`}});
    child.on("exit",code=>{crawlerState={...crawlerState,status:code===0?"completed":"failed",finishedAt:new Date().toISOString(),message:code===0?"岗位采集、历史合并与搜索索引同步已完成":`采集任务退出，代码 ${code}`}});
    res.status(202).json(crawlerState);
  });

  app.get("/api/ai/settings",(_req,res)=>res.json({provider:runtimeAi.provider,model:runtimeAi.model,baseUrl:runtimeAi.baseUrl,apiKeyConfigured:Boolean(runtimeAi.apiKey),apiKeyMask:runtimeAi.apiKey?`${runtimeAi.apiKey.slice(0,4)}••••${runtimeAi.apiKey.slice(-4)}`:""}));
  app.post("/api/ai/settings", (req,res)=>{runtimeAi={provider:String(req.body.provider||"google"),model:String(req.body.model||"gemini-2.5-flash"),baseUrl:String(req.body.baseUrl||""),apiKey:String(req.body.apiKey||runtimeAi.apiKey||"")};res.json({provider:runtimeAi.provider,model:runtimeAi.model,baseUrl:runtimeAi.baseUrl,apiKeyConfigured:Boolean(runtimeAi.apiKey),apiKeyMask:runtimeAi.apiKey?`${runtimeAi.apiKey.slice(0,4)}••••${runtimeAi.apiKey.slice(-4)}`:""})});
  app.get("/api/assessments", async (req, res) => {
    const authUser = (req as any).authUser || {};
    const userId = Number(authUser.id || authUser.user_id);
    await loadAssessmentsForUser(userId);
    const rawItems = assessmentsForUser(userId).slice(0, 100);
    const items = rawItems.map((item) => withLockedCoverageRadar(item) || item);
    const stale = rawItems.filter((item, index) => {
      const aligned = items[index] as any;
      return Number((item as any).radar?.technical) !== Number(aligned?.radar?.technical);
    });
    if (stale.length) {
      debugSessionLog("F", "server.ts:GET /api/assessments", "stale radar realigned for graph/assessment pages", {
        runId: "post-fix",
        count: stale.length,
        samples: stale.slice(0, 3).map((item: any) => ({
          id: item.id,
          name: item.candidateName,
          matchingScore: item.matching?.score ?? item.score,
          radarTechnical: item.radar?.technical,
        })),
      });
    }
    // #region agent log
    debugUnifyLog("H2", "server.ts:GET /api/assessments", "assessments listed", {
      runId: "post-fix",
      userId,
      count: items.length,
      names: items.map((item)=>item.candidateName||""),
      candidateIds: items.map((item)=>item.candidateId||""),
    });
    // #endregion
    res.json({ items });
  });
  app.post("/api/assessments/samples",async(req,res)=>{
    const authUser = (req as any).authUser || {};
    const userId = Number(authUser.id || authUser.user_id);
    if (!Number.isFinite(userId)) return res.status(401).json({ error: "请先登录" });
    await loadAssessmentsForUser(userId);
    const state = await readHrState(userId);
    const owned = assessmentsForUser(userId);
    const existing=new Set(owned.map(x=>assessmentDedupeKey(x)));
    const added=assessmentSamples()
      .filter(x=>!existing.has(assessmentDedupeKey({id:x.id,candidateId:(x as any).candidateId,jobId:x.jobId})))
      .map(sample=>{
        const linked = state.candidates.find((c) => c.name === sample.candidateName);
        return {
          ...sample,
          id:sample.id,
          ownerUserId:userId,
          candidateId: linked?.id ? String(linked.id) : undefined,
        };
      });
    if (added.length) {
      history.unshift(...added);
      await persistAssessmentsForUser(userId);
    }
    res.status(201).json({added:added.length,items:assessmentsForUser(userId).slice(0,100)});
  });
  app.get("/api/assessments/governance-export", async (req, res) => {
    const authUser = (req as any).authUser || {};
    const userId = Number(authUser.id || authUser.user_id);
    await loadAssessmentsForUser(userId);
    const records = assessmentsForUser(userId).map((item) => ({
      assessment_id: item.id,
      candidate_id: item.candidateId || "",
      job_id: item.jobId,
      score: item.score,
      score_version: item.scoreSource || "legacy_unspecified",
      outcome: item.outcome?.binaryOutcome,
      decision: item.outcome?.decision || "",
      outcome_observed_at: item.outcome?.observedAt || "",
      outcome_source: item.outcome?.source || "",
    }));
    res.json({
      records,
      protectedAttributesIncluded: false,
      note: "群体属性必须通过独立、合规、去标识化的离线审计数据关联，不从简历推断。",
    });
  });
  app.get("/api/assessments/:id/report", async (req, res, next) => {
    try {
      const startedAt = performance.now();
      const authUser = (req as any).authUser || {};
      const userId = Number(authUser.id || authUser.user_id);
      await loadAssessmentsForUser(userId);
      const assessment = assessmentsForUser(userId).find((item) => item.id === req.params.id);
      if (!assessment) return res.status(404).json({ error: "评估记录不存在" });
      const format = String(req.query.format || "pdf").toLowerCase() as ReportFormat;
      const privacy = String(req.query.privacy || "redacted").toLowerCase() as ReportPrivacyMode;
      if (format !== "pdf" && format !== "docx") return res.status(400).json({ error: "format 必须为 pdf 或 docx" });
      if (privacy !== "redacted" && privacy !== "internal") return res.status(400).json({ error: "privacy 必须为 redacted 或 internal" });
      const state = await readHrState(userId);
      const candidate = state.candidates.find((item) => assessment.candidateId && item.id === assessment.candidateId)
        || state.candidates.find((item) => item.name === assessment.candidateName)
        || null;
      const report = buildAssessmentReport({ assessment, candidate, privacy });
      const fieldAudit = auditReportCompleteness(report);
      if (!fieldAudit.complete) return res.status(500).json({ error: "报告字段完整性检查失败", missing: fieldAudit.missing });
      if (privacy === "redacted") {
        const privacyAudit = auditRedaction(report, [assessment.candidateName || "", candidate?.email || "", candidate?.phone || ""]);
        if (!privacyAudit.passed) return res.status(500).json({ error: "报告脱敏检查失败", findings: privacyAudit.findings });
      }
      const content = await renderAssessmentReports([report], format);
      const elapsedMs = Math.round((performance.now() - startedAt) * 100) / 100;
      const filename = `TalentMatch_assessment_${report.reportId}.${format}`;
      res.setHeader("Content-Type", format === "pdf" ? "application/pdf" : "application/vnd.openxmlformats-officedocument.wordprocessingml.document");
      res.setHeader("Content-Disposition", `attachment; filename="${filename}"`);
      res.setHeader("Content-Length", String(content.length));
      res.setHeader("Cache-Control", "private, no-store");
      res.setHeader("X-Content-Type-Options", "nosniff");
      res.setHeader("X-Report-Count", "1");
      res.setHeader("X-Report-Privacy", privacy);
      res.setHeader("X-Report-Generation-Ms", String(elapsedMs));
      res.end(content);
    } catch (error) {
      next(error);
    }
  });
  app.post("/api/assessments/reports/batch", async (req, res, next) => {
    try {
      const startedAt = performance.now();
      const authUser = (req as any).authUser || {};
      const userId = Number(authUser.id || authUser.user_id);
      await loadAssessmentsForUser(userId);
      const ids = Array.isArray(req.body.ids) ? [...new Set(req.body.ids.map(String).filter(Boolean))] : [];
      if (!ids.length) return res.status(400).json({ error: "至少选择一条评估记录" });
      if (ids.length > 50) return res.status(400).json({ error: "单次最多批量生成 50 份报告" });
      const format = String(req.body.format || "pdf").toLowerCase() as ReportFormat;
      const privacy = String(req.body.privacy || "redacted").toLowerCase() as ReportPrivacyMode;
      if (format !== "pdf" && format !== "docx") return res.status(400).json({ error: "format 必须为 pdf 或 docx" });
      if (privacy !== "redacted" && privacy !== "internal") return res.status(400).json({ error: "privacy 必须为 redacted 或 internal" });
      const owned = assessmentsForUser(userId);
      const selected = ids.map((id) => owned.find((item) => item.id === id)).filter((item): item is Assessment => Boolean(item));
      if (selected.length !== ids.length) return res.status(404).json({ error: "部分评估记录不存在或不属于当前用户" });
      const state = await readHrState(userId);
      const reports = selected.map((assessment) => {
        const candidate = state.candidates.find((item) => assessment.candidateId && item.id === assessment.candidateId)
          || state.candidates.find((item) => item.name === assessment.candidateName)
          || null;
        const report = buildAssessmentReport({ assessment, candidate, privacy });
        const fieldAudit = auditReportCompleteness(report);
        if (!fieldAudit.complete) throw new Error(`报告 ${assessment.id} 字段不完整：${fieldAudit.missing.join(", ")}`);
        if (privacy === "redacted") {
          const privacyAudit = auditRedaction(report, [assessment.candidateName || "", candidate?.email || "", candidate?.phone || ""]);
          if (!privacyAudit.passed) throw new Error(`报告 ${assessment.id} 脱敏失败：${privacyAudit.findings.join(", ")}`);
        }
        return report;
      });
      const content = await renderAssessmentReports(reports, format);
      const elapsedMs = Math.round((performance.now() - startedAt) * 100) / 100;
      const filename = `TalentMatch_assessments_${reports.length}_${Date.now()}.${format}`;
      res.setHeader("Content-Type", format === "pdf" ? "application/pdf" : "application/vnd.openxmlformats-officedocument.wordprocessingml.document");
      res.setHeader("Content-Disposition", `attachment; filename="${filename}"`);
      res.setHeader("Content-Length", String(content.length));
      res.setHeader("Cache-Control", "private, no-store");
      res.setHeader("X-Content-Type-Options", "nosniff");
      res.setHeader("X-Report-Count", String(reports.length));
      res.setHeader("X-Report-Privacy", privacy);
      res.setHeader("X-Report-Generation-Ms", String(elapsedMs));
      res.end(content);
    } catch (error) {
      next(error);
    }
  });
  app.put("/api/assessments/:id/outcome", async (req, res, next) => {
    try {
      const authUser = (req as any).authUser || {};
      const userId = Number(authUser.id || authUser.user_id);
      await loadAssessmentsForUser(userId);
      const item = assessmentsForUser(userId).find((assessment) => assessment.id === req.params.id);
      if (!item) return res.status(404).json({ error: "评估记录不存在" });
      const decisions = new Set(["hired", "offered", "rejected", "withdrawn", "pending"]);
      const sources = new Set(["ats_import", "hr_manual", "api_sync"]);
      const decision = String(req.body.decision || "").trim();
      const source = String(req.body.source || "hr_manual").trim();
      if (!decisions.has(decision)) return res.status(400).json({ error: "结果必须为 hired、offered、rejected、withdrawn 或 pending" });
      if (!sources.has(source)) return res.status(400).json({ error: "结果来源必须为 ats_import、hr_manual 或 api_sync" });
      const observedAt = String(req.body.observedAt || new Date().toISOString());
      if (!Number.isFinite(Date.parse(observedAt))) return res.status(400).json({ error: "observedAt 不是有效时间" });
      if (Date.parse(observedAt) < Date.parse(item.createdAt)) return res.status(400).json({ error: "招聘结果时间不能早于评估时间" });
      const binaryOutcome = decision === "hired" || decision === "offered" ? 1 : decision === "rejected" ? 0 : null;
      item.outcome = {
        decision: decision as AssessmentOutcome["decision"],
        binaryOutcome,
        observedAt: new Date(observedAt).toISOString(),
        source: source as "ats_import" | "hr_manual" | "api_sync",
        recordedAt: new Date().toISOString(),
      };
      await persistAssessmentsForUser(userId);
      res.json({ assessmentId: item.id, outcome: item.outcome });
    } catch (error) {
      next(error);
    }
  });
  app.get("/api/assessments/:id", async (req, res) => {
    const authUser = (req as any).authUser || {};
    const userId = Number(authUser.id || authUser.user_id);
    await loadAssessmentsForUser(userId);
    const item = assessmentsForUser(userId).find(x => x.id === req.params.id);
    item ? res.json(withLockedCoverageRadar(item) || item) : res.status(404).json({ error: "评估记录不存在" });
  });
  app.get("/api/graph/recommendations",async(req,res,next)=>{try{
    const userId=authUserId(req);
    const candidateId=String(req.query.candidateId||"").trim();
    const force=String(req.query.force||"") === "1";
    if(!candidateId) return res.status(400).json({error:"缺少候选人编号"});
    const state=await readHrState(userId);
    const candidate=state.candidates.find(item=>item.id===candidateId);
    if(!candidate) return res.status(404).json({error:"候选人不存在"});
    await loadAssessmentsForUser(userId);
    const owned=assessmentsForUser(userId);
    const synced=syncCandidateJobFits(candidate, owned, { force });
    if(!synced.cached || !Array.isArray(candidate.jobFits) || candidate.jobFits.length===0){
      await lockedWrite(()=>writeHrState(state, userId, { persistCandidates: true }));
    }
    res.json({
      candidateId: candidate.id,
      cached: synced.cached,
      minScore: RECOMMEND_MIN_SCORE,
      jobs: synced.fits,
      recommended: recommendedJobLabels(synced.fits),
      latestAssessment: snapshotAssessment(latestAssessmentForCandidate(owned, candidate)),
    });
  }catch(error){next(error)}});

  app.post("/api/graph/job-fit",async(req,res,next)=>{try{
    const userId=authUserId(req);
    const state=await readHrState(userId);
    const candidate=state.candidates.find(item=>item.id===String(req.body.candidateId||""));
    const jobId=String(req.body.jobId||"").replace(/^job:/,"");
    const job=jobs.find(item=>item.id===jobId);
    if(!candidate||!job)return res.status(404).json({error:"候选人或岗位不存在"});
    await loadAssessmentsForUser(userId);
    const owned=assessmentsForUser(userId);
    const fingerprint=resumeFingerprint(String(candidate.profileText||""));
    const cached=readJobFitCache(String(candidate.id||""), fingerprint)?.find(item=>item.jobId===job.id);
    if(cached && !req.body.force) return res.json(cached);
    const assessed=assessmentsForCandidate(owned, candidate).find(item=>item.jobId===job.id);
    let fit=assessed
      ? assessmentToJobFit({
          jobId: assessed.jobId,
          jobTitle: assessed.jobTitle,
          score: assessed.score,
          skillGaps: assessed.skillGaps,
          matching: assessed.matching,
          requirements: job.requirements,
        })
      : coverageFitForJob(job, String(candidate.profileText||""));
    fit=await enrichJobFitNarrative(fit, candidate, _extractToken(req));
    const existing=readJobFitCache(String(candidate.id||""), fingerprint) || computeGraphJobFits(candidate, owned);
    const merged=existing.filter(item=>item.jobId!==fit.jobId);
    merged.unshift(fit);
    const display=mergeGraphJobs(
      assessmentsForCandidate(owned, candidate).map((item)=>{
        const row=jobs.find((j)=>j.id===item.jobId);
        return assessmentToJobFit({ jobId:item.jobId, jobTitle:item.jobTitle, score:item.score, skillGaps:item.skillGaps, matching:item.matching, requirements:row?.requirements||[] });
      }),
      merged,
    );
    writeJobFitCache(String(candidate.id||""), fingerprint, display);
    applyLibraryEvaluation(candidate, owned, display);
    await lockedWrite(()=>writeHrState(state, userId, { persistCandidates: true }));
    res.json(fit);
  }catch(error){next(error)}});

  // ═══════════════════════════════════════════════════════════════════════
  // POST /api/compare/ai — AI-powered candidate comparison analysis
  // ═══════════════════════════════════════════════════════════════════════
  app.post("/api/compare/ai", requireAuth(), async (req, res, next) => {
    try {
      const candidateA = req.body.candidateA || {};
      const candidateB = req.body.candidateB || {};
      const jobContext = req.body.jobContext || null;

      if (!candidateA.name || !candidateB.name) {
        return res.status(400).json({ error: "请提供两位候选人的基本信息" });
      }

      // Try FastAPI AI Hub first
      try {
        const upstream = await fetch(`${STORAGE_API}/api/ai/compare`, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            Accept: "application/json",
            Authorization: `Bearer ${_extractToken(req)}`,
          },
          body: JSON.stringify({ candidateA, candidateB, jobContext }),
          signal: AbortSignal.timeout(60000),
        });
        if (upstream.ok) {
          const aiResult = await upstream.json();
          return res.json(aiResult);
        }
        console.log("[compare/ai] FastAPI returned HTTP", upstream.status);
      } catch (e) {
        console.log("[compare/ai] FastAPI unreachable, using local fallback:", String(e).slice(0, 80));
      }

      // ── Local fallback: prefer locked evaluation dimensions, else profile heuristics ──
      const eduScore = (edu?: string) =>
        ({ "高中及以下": 30, "专科": 50, "本科": 70, "硕士": 88, "博士": 100 }[edu || ""] || 50);

      const computeMetrics = (c: Record<string, any>) => {
        const dims = c.dimensions && typeof c.dimensions === "object" ? c.dimensions : null;
        if (dims && Number.isFinite(Number(c.overallScore))) {
          return {
            skills: Math.round(Number(dims.skills) || 0),
            experience: Math.round(Number(dims.experience) || 0),
            education: Math.round(Number(dims.education) || 0),
            project: Math.round(Number(dims.project) || 0),
            collaboration: Math.round(Number(dims.collaboration) || 0),
            overall: Math.round(Number(c.overallScore)),
          };
        }
        const skills = c.skills?.length ? Math.min(100, 35 + c.skills.length * 12) : 0;
        const experience = c.experienceYears ? Math.min(100, Math.round(Number(c.experienceYears) / 8 * 100)) : 0;
        const education = eduScore(c.education);
        const project = Number(c.projectScore) || 0;
        const collaboration = Number(c.collaborationScore) || 0;
        return {
          skills, experience, education, project, collaboration,
          overall: Math.round((skills + experience + education + project + collaboration) / 5),
        };
      };

      const mA = computeMetrics(candidateA);
      const mB = computeMetrics(candidateB);

      const dimCompare: Record<string, any> = {};
      const dims = ["技能覆盖", "相关经验", "学历背景", "项目经历", "协作能力"];
      const keysA = [mA.skills, mA.experience, mA.education, mA.project, mA.collaboration];
      const keysB = [mB.skills, mB.experience, mB.education, mB.project, mB.collaboration];

      dims.forEach((dim, i) => {
        dimCompare[dim] = {
          candidateA: keysA[i],
          candidateB: keysB[i],
          comment: keysA[i] > keysB[i]
            ? `${candidateA.name || "候选人A"} 占优`
            : keysB[i] > keysA[i]
              ? `${candidateB.name || "候选人B"} 占优`
              : "持平",
        };
      });

      const totalA = mA.overall;
      const totalB = mB.overall;

      res.json({
        source: "local",
        summary: totalA > totalB
          ? `综合来看，${candidateA.name || "候选人A"}（${totalA}分）略优于${candidateB.name || "候选人B"}（${totalB}分），主要体现在技能覆盖和项目经验维度。`
          : totalB > totalA
            ? `综合来看，${candidateB.name || "候选人B"}（${totalB}分）略优于${candidateA.name || "候选人A"}（${totalA}分）。`
            : `两位候选人综合得分接近（${totalA}分 vs ${totalB}分），建议结合面试表现进一步评估。`,
        strengths: {
          candidateA: dims.filter((_, i) => keysA[i] > keysB[i]).map((d, _) => `${d}维度领先`),
          candidateB: dims.filter((_, i) => keysB[i] > keysA[i]).map((d, _) => `${d}维度领先`),
        },
        weaknesses: {
          candidateA: dims.filter((_, i) => keysA[i] < keysB[i]).map((d, _) => `${d}维度落后`),
          candidateB: dims.filter((_, i) => keysB[i] < keysA[i]).map((d, _) => `${d}维度落后`),
        },
        recommendation: totalA > totalB
          ? `建议优先推进${candidateA.name || "候选人A"}的面试流程，同时针对${candidateB.name || "候选人B"}的优势维度做补充考察。`
          : totalB > totalA
            ? `建议优先推进${candidateB.name || "候选人B"}的面试流程。`
            : "两位候选人各有优势，建议根据岗位侧重点安排面试。",
        dimensionComparison: dimCompare,
      });
    } catch (error) { next(error); }
  });

  // ═══════════════════════════════════════════════════════════════════════
  // GET /api/trends  — version-aware trend endpoint
  // ═══════════════════════════════════════════════════════════════════════
  app.get("/api/trends", async (req, res, next) => {
    const jobId = String(req.query.jobId || "java-backend-engineer");
    const refresh = req.query.refresh === "1";
    const now = Date.now();
    const dedupKey = `trends:${jobId}:${refresh ? "refresh" : "normal"}`;

    // ── helper: build full response envelope ──
    const envelope = (evolution: any, insight: any, meta: {
      cachedAt: string; cacheStatus: string; dataSource: string;
      datasetVersion: string; isStale: boolean; upstreamError?: string;
    }) => ({
      evolution,
      insight,
      cachedAt: meta.cachedAt,
      cacheStatus: meta.cacheStatus,
      dataSource: meta.dataSource,
      datasetVersion: meta.datasetVersion,
      generatedAt: evolution?.generatedAt || meta.cachedAt,
      isStale: meta.isStale,
      upstreamError: meta.upstreamError || undefined,
    });

    // ── Step 1: check in-flight dedup ──
    const existing = inflightRequests.get(dedupKey);
    if (existing) {
      try {
        return res.json(await existing);
      } catch { /* fall through to new request */ }
    }

    // ── Step 2: cached? ──
    if (!refresh) {
      const cached = latestTrend.get(jobId) as {
        payload_json: string; fetched_at: string;
        dataset_version: string; data_source: string;
      } | undefined;
      if (cached) {
        const age = now - new Date(cached.fetched_at).getTime();
        const csvMtime = skillTrendsMtimeMs();
        const cacheTime = new Date(cached.fetched_at).getTime();
        const csvNewer = csvMtime > 0 && csvMtime > cacheTime;
        if (age < CACHE_TTL_MS && !csvNewer) {
          const payload = JSON.parse(cached.payload_json);
          return res.json(envelope(payload.evolution, payload.insight, {
            cachedAt: cached.fetched_at,
            cacheStatus: "cached",
            dataSource: cached.data_source,
            datasetVersion: cached.dataset_version,
            isStale: false,
          }));
        }
      }
    } else {
      try { deleteTrendCache.run(jobId); } catch { /* best-effort */ }
    }

    // ── Step 3: create in-flight promise ──
    type TrendResult = Awaited<ReturnType<typeof envelope>>;
    let resolvePromise: (v: TrendResult) => void = () => {};
    let rejectPromise: (e: any) => void = () => {};
    const promise = new Promise<TrendResult>((resolve, reject) => {
      resolvePromise = resolve; rejectPromise = reject;
    });
    inflightRequests.set(dedupKey, promise as any);

    // ── Cleanup helper ──
    const cleanup = () => { inflightRequests.delete(dedupKey); };

    try {
      const javaBase = JAVA_API;

      // ── Refresh: notify Java to reload CSVs ──
      if (refresh) {
        try {
          const refreshResp = await fetch(`${javaBase}/api/refresh`, {
            method: "POST",
            signal: AbortSignal.timeout(3000),
          });
          const refreshBody = await refreshResp.json().catch(() => ({}));
          if (!refreshBody?.refreshed) {
            console.warn("[trends] Java /api/refresh did not confirm refresh");
          }
        } catch (e) {
          console.warn("[trends] Java /api/refresh failed:", String(e));
        }
      }

      // ── Fetch trend + insight in parallel ──
      const [trendResult, insightResult] = await Promise.allSettled([
        fetch(`${javaBase}/api/evolution?jobId=${encodeURIComponent(jobId)}`, {
          signal: AbortSignal.timeout(TREND_TIMEOUT_MS),
        }),
        fetch(`${javaBase}/api/ai-insight?topic=evolution`, {
          signal: AbortSignal.timeout(INSIGHT_TIMEOUT_MS),
        }).catch(() => null),
      ]);

      let evolution: any;
      let dataSource = "java-service";
      let datasetVersion = "";
      let cacheStatus = "refreshed";
      let isStale = false;
      let upstreamError: string | undefined;

      if (trendResult.status === "fulfilled" && trendResult.value.ok) {
        evolution = await trendResult.value.json();
        dataSource = evolution.dataSource || "java-service";
        datasetVersion = evolution.datasetVersion || "";
      } else {
        // ── Java failed; try cached ──
        const cached = latestTrend.get(jobId) as {
          payload_json: string; fetched_at: string;
          dataset_version: string; data_source: string;
        } | undefined;
        if (cached) {
          const cp = JSON.parse(cached.payload_json);
          evolution = cp.evolution;
          dataSource = cached.data_source;
          datasetVersion = cached.dataset_version;
          cacheStatus = "stale";
          isStale = true;
          upstreamError = trendResult.status === "fulfilled"
            ? `HTTP ${trendResult.value.status}`
            : "趋势服务不可达";
        } else {
          // ── No cache; try local CSV fallback ──
          try {
            evolution = await localEvolution(jobId);
            dataSource = "local-sample";
            datasetVersion = "local-sample";
            cacheStatus = "local-sample";
            isStale = true;
          } catch {
            cleanup();
            return next(new Error("趋势服务不可用且无本地缓存"));
          }
        }
      }

      // ── Insight (non-critical) ──
      let insight: any = null;
      if (insightResult.status === "fulfilled" && insightResult.value) {
        const ir = insightResult.value as Response;
        if (ir.ok) {
          try { insight = await ir.json(); } catch { /* ignore */ }
        }
      }

      const fetchedAt = new Date().toISOString();
      const finalVersion = datasetVersion || evolution?.datasetVersion || "";

      // ── Enrich roleOptions with live database jobs ───────────────────
      // The Java/CSV role list may be stale; merge in FastAPI's MySQL jobs
      // so that newly collected roles appear in the trends dropdown.
      try {
        const jobsResp = await fetch(`${STORAGE_API}/api/jobs`, {
          headers: { Accept: "application/json" },
          signal: AbortSignal.timeout(3000),
        });
        if (jobsResp.ok) {
          const jobsData = await jobsResp.json();
          const dbJobs = (jobsData.jobs || []).map((j: any) => ({
            roleId: j.id || j.role_id || "",
            role: j.name || j.role_name || "",
            recordCount: j.sourceCount || j.source_count || 0,
          }));
          const existing = new Set((evolution?.roleOptions || []).map((r: any) => r.roleId));
          const fresh = dbJobs.filter((j: any) => j.roleId && !existing.has(j.roleId));
          if (fresh.length > 0 && evolution) {
            evolution.roleOptions = [...(evolution.roleOptions || []), ...fresh];
          }
        }
      } catch { /* non-critical — keep whatever roleOptions we have */ }

      // ── Cache: persist successful upstream payloads (including kg/skill_trends.csv) ──
      if (cacheStatus === "refreshed" && dataSource !== "local-sample") {
        try {
          saveTrend.run(jobId, finalVersion, dataSource, fetchedAt,
            JSON.stringify({ evolution, insight }));
        } catch { /* best-effort */ }
        // Cleanup old rows
        try {
          database.exec(
            "DELETE FROM trend_snapshots WHERE id NOT IN (SELECT id FROM trend_snapshots ORDER BY id DESC LIMIT 200)"
          );
        } catch { /* best-effort */ }
      }

      const result = envelope(evolution, insight, {
        cachedAt: fetchedAt,
        cacheStatus,
        dataSource,
        datasetVersion: finalVersion,
        isStale,
        upstreamError,
      });

      resolvePromise(result);
      cleanup();
      res.json(result);

    } catch (error: any) {
      // ── Last resort: stale cache ──
      const cached = latestTrend.get(jobId) as {
        payload_json: string; fetched_at: string;
        dataset_version: string; data_source: string;
      } | undefined;
      if (cached) {
        const cp = JSON.parse(cached.payload_json);
        const result = envelope(cp.evolution, cp.insight, {
          cachedAt: cached.fetched_at,
          cacheStatus: "stale",
          dataSource: cached.data_source,
          datasetVersion: cached.dataset_version,
          isStale: true,
          upstreamError: error?.message || "未知错误",
        });
        resolvePromise(result);
        cleanup();
        return res.json(result);
      }
      rejectPromise(error);
      cleanup();
      next(error);
    }
  });

  app.post("/api/resumes/parse", upload.single("resume"), async (req, res, next) => {
    try {
      if (!req.file) return res.status(400).json({ error: "请选择简历文件" });
      const forceOcr = String(req.query.forceOcr || "").toLowerCase() === "true";
      const parsed = await parseResumeFile(req.file, { forceOcr });
      if (!parsed.text || parsed.quality.status === "failed") {
        return res.status(422).json({
          error: "未能可靠识别简历文字，请上传更清晰的文件或直接粘贴文本",
          ...parsed,
        });
      }
      res.json({ fileName: req.file.originalname, characters: parsed.text.length, ...parsed });
    } catch (error) { next(error); }
  });

  app.post("/api/resumes/extract", async (req, res, next) => {
    try {
      const resumeText = String(req.body.resumeText || "").trim();
      if (resumeText.length < 20) return res.status(400).json({ error: "简历内容过短，请上传完整简历（至少20字）" });

      const fallback = extractResumeFields(resumeText);
      console.log("[extract] regex fallback name:", JSON.stringify(fallback.name), "skills:", fallback.skills);

      // ── Try FastAPI AI resume extract first ──
      let aiUsed = false;
      try {
        const upstream = await fetch(`${STORAGE_API}/api/ai/resumes/extract`, {
          method: "POST",
          headers: { "Content-Type": "application/json", Accept: "application/json" },
          body: JSON.stringify({ resumeText }),
          signal: AbortSignal.timeout(45000),
        });
        if (upstream.ok) {
          const aiData = await upstream.json();
          aiUsed = true;
          console.log("[extract] AI name:", JSON.stringify(aiData.name), "skills:", aiData.skills);
          // Validate AI name: reject if it's a job descriptor or lacks valid surname
          const aiName = String(aiData.name || "").trim();
          const aiNameNonNameRegex = /简历|个人|电话|手机|邮箱|学校|大学|公司|有限|集团|岗位|职位|联系|地址|专业|学历|部门|技术|研发|项目|经验|教育|工作|毕业|在读|本科|硕士|博士/;
          const aiNameJobTitleRegex = /工程师|经理|专员|总监|主管|助理|实习生|顾问|架构师|研究员|分析师|科学家|开发者|程序员/;
          const aiNameRoleRegex = /开发|前端|后端|算法|测试|运维|产品|设计|运营|数据|安全|售前|销售|市场|人力|财务|行政/;
          const aiNameTechRegex = /^(Java|Python|React|Vue|Spring|Golang|Node|Angular|Docker|Kubernetes|Android|iOS|Flutter|Redis|MySQL|Linux|Nginx|Kafka|Spark|Hadoop|Git|Spring\s*Boot|Machine\s*Learning|Deep\s*Learning)$/i;
          // Reject bare descriptors like "资深"/"高级" that AI might hallucinate as a name
          const aiNameBareRegex = /^(高级|资深|初级|中级|见习|入门|首席|主任)$/;
          // Broader descriptor match: reject anything starting with these descriptors
          const aiNameDescriptorPrefix = /^(高级|资深|初级|中级|见习|入门|首席|主任|擅长|精通|熟悉|掌握)/;
          // Surname list for Chinese name validation
          const aiSurnames = "李王张刘陈杨赵黄周吴徐孙马胡朱郭何罗高林郑梁谢唐许冯宋韩邓彭曹曾田萧潘袁蔡蒋余于杜叶程魏苏吕丁任卢姚钟姜崔谭陆范汪廖石金韦贾夏付方白邹孟熊秦邱江尹薛闫段雷侯龙史陶黎贺顾毛郝龚邵万钱严覃武戴莫孔";
          const aiCompound = new Set(["欧阳","上官","司马","诸葛","东方","慕容","令狐","皇甫","尉迟","公羊","澹台","太史","申屠","公孙","夏侯"]);

          let aiNameOk = aiName.length >= 2 && aiName.length <= 30
            && !aiNameNonNameRegex.test(aiName)
            && !aiNameJobTitleRegex.test(aiName)
            && !aiNameRoleRegex.test(aiName)
            && !aiNameTechRegex.test(aiName)
            && !aiNameBareRegex.test(aiName)
            && !aiNameDescriptorPrefix.test(aiName)
            && !/^(高级|资深|初级|见习)?(前端|后端|全栈|算法|测试|运维|产品|设计|数据|安全|开发|Java|Python|Go|Web|App|移动|嵌入式)/.test(aiName);

          // For pure CJK names, also verify the name starts with a known surname
          if (aiNameOk && /^[一-鿿]{2,4}$/.test(aiName)) {
            const first2 = aiName.slice(0, 2);
            const hasSurname = aiSurnames.includes(aiName[0]) || aiCompound.has(first2);
            if (!hasSurname) {
              console.log("[extract] AI name rejected (no known surname):", JSON.stringify(aiName));
              aiNameOk = false;
            }
          }
          const normalizedAiName = compactCjkOcrSpaces(aiName);
          const name = aiNameOk && buildResumeFieldEvidence(resumeText, { name: normalizedAiName }).evidence.length
            ? normalizedAiName
            : fallback.name;
          // Merge: AI skills first, then regex fallback for gaps
          const aiSkills = (Array.isArray(aiData.skills) && aiData.skills.length > 0) ? aiData.skills.map(String) : [];
          const mergedSkills = keepEvidenceBackedValues(
            resumeText,
            "skill",
            [...new Set([...aiSkills, ...fallback.skills])].slice(0, 16),
          ).slice(0, 8);
          const aiExperience = (String(aiData.experience || "")).trim().slice(0, 400);
          const experience = aiExperience && buildResumeFieldEvidence(resumeText, { experience: aiExperience }).evidence.length
            ? aiExperience
            : fallback.experience;
          const matchedJobs = matchResumeToJobs(mergedSkills, experience);
          console.log("[extract] final name:", JSON.stringify(name), "skills:", mergedSkills, "source: ai + regex");
          const aiDesiredJobTitle=normalizeDetectedJobTitle(String(aiData.desiredJobTitle||aiData.jobTitle||aiData.targetJobTitle||""));
          const desiredJobTitle=aiDesiredJobTitle && buildResumeFieldEvidence(resumeText, { desiredJobTitle: aiDesiredJobTitle }).evidence.length
            ? aiDesiredJobTitle
            : fallback.desiredJobTitle;
          const aiYears = String(aiData.years || "0");
          const years = aiYears !== "0" && buildResumeFieldEvidence(resumeText, { years: aiYears }).evidence.length
            ? aiYears
            : fallback.years;
          const aiEducation = String(aiData.education || "");
          const education = aiEducation && buildResumeFieldEvidence(resumeText, { education: aiEducation }).evidence.length
            ? aiEducation
            : fallback.education;
          const fields = { name, skills: mergedSkills, years, education, experience, desiredJobTitle };
          return res.json({ ...attachResumeEvidence(resumeText, fields), source: "ai+regex", matchedJobs });
        }
        const extractErr = await upstream.text();
        console.log("[extract] FastAPI returned HTTP", upstream.status, extractErr.slice(0, 240));
        debugUnifyLog("O1", "server.ts:POST /api/resumes/extract", "fastapi extract result", {
          runId: "eval-debug",
          httpStatus: upstream.status,
          error: extractErr.slice(0, 240),
        });
      } catch (e) { console.log("[extract] FastAPI unreachable, using regex fallback:", String(e).slice(0, 80)); }

      // Regex fallback (no AI or AI unreachable)
      const matchedJobs = matchResumeToJobs(fallback.skills, fallback.experience);
      console.log("[extract] final name:", JSON.stringify(fallback.name), "source: regex");
      return res.json({ ...attachResumeEvidence(resumeText, fallback), source: "regex", matchedJobs: matchedJobs.slice(0, 3) });
    } catch (error) { next(error); }
  });

  app.post("/api/evaluate", async (req, res, next) => {
    try {
      const resumeText = String(req.body.resumeText || "").trim();
      const typedTitle = String(req.body.jobTitle || "").trim();
      const requestedJob = jobs.find(item => item.id === req.body.jobId)
        || (typedTitle ? { id: `custom-${typedTitle}`, title: typedTitle, description: "HR 自定义目标岗位", requirements: ["结合候选人技能、经历、学历和项目证据进行综合判断", "识别与自定义岗位名称相关的可迁移能力"] } : null);
      if (!requestedJob) return res.status(400).json({ error: "请选择或输入目标岗位" });
      if (resumeText.length < 30) return res.status(400).json({ error: "简历内容过短，请上传或输入完整简历" });

      let job = requestedJob;
      const resolvedTemplateId = resolveRoleTemplateId(job.id, job.title);
      const resolvedTemplateJob = resolvedTemplateId ? jobs.find((item) => item.id === resolvedTemplateId) : null;
      if (resolvedTemplateJob && resolvedTemplateJob.id !== job.id) {
        job = { ...job, id: resolvedTemplateJob.id, description: job.description || resolvedTemplateJob.description, requirements: job.requirements?.length ? job.requirements : resolvedTemplateJob.requirements };
      }
      let ruleCoverage = evaluateRequiredSkillCoverage(
        roleRequirementsFor(job.id, job.title),
        resumeText,
      );
      const inferredTitle = extractResumeFields(resumeText).desiredJobTitle || "";
      const inferredJob = matchJobByDesiredTitle(inferredTitle);
      let jobRematched = Boolean(resolvedTemplateJob && resolvedTemplateJob.id !== requestedJob.id);
      const allowInferredRematch = ruleCoverage.score === 0
        || !ruleCoverage.configurationValid
        || String(requestedJob.id).startsWith("custom-");
      if (inferredJob && inferredJob.id !== job.id && allowInferredRematch) {
        const inferredCoverage = evaluateRequiredSkillCoverage(
          roleRequirementsFor(inferredJob.id, inferredJob.title),
          resumeText,
        );
        debugUnifyLog("O7", "server.ts:POST /api/evaluate", "job rematch check", {
          runId: "post-fix",
          requestedJobId: requestedJob.id,
          requestedJobTitle: requestedJob.title,
          requestedScore: ruleCoverage.score,
          inferredTitle,
          inferredJobId: inferredJob.id,
          inferredJobTitle: inferredJob.title,
          inferredScore: inferredCoverage.score,
        });
        if (inferredCoverage.score > ruleCoverage.score) {
          job = inferredJob;
          ruleCoverage = inferredCoverage;
          jobRematched = true;
        }
      } else {
        debugUnifyLog("O7", "server.ts:POST /api/evaluate", "job rematch skipped", {
          runId: "post-fix",
          requestedJobId: requestedJob.id,
          requestedJobTitle: requestedJob.title,
          requestedScore: ruleCoverage.score,
          inferredTitle,
          inferredJobId: inferredJob?.id || "",
        });
      }

      // ── Try FastAPI AI evaluate first ──
      let raw: any = null;
      let evalSource = "regex";

      // Performance: when deterministic coverage is already clearly strong/weak,
      // skip the slow AI evaluation and rely on local fallback + lock().
      const shouldSkipAi =
        typeof ruleCoverage?.score === "number"
        && (ruleCoverage.score <= 25 || ruleCoverage.score >= 75);
      if (shouldSkipAi) {
        debugUnifyLog("O8", "server.ts:POST /api/evaluate", "skip AI evaluate (deterministic strong/weak)", {
          runId: "eval-debug",
          jobId: job.id,
          jobTitle: job.title,
          deterministicScore: ruleCoverage.score,
          requiredSkillCount: ruleCoverage.requiredSkillCount,
          missingRequiredCount: ruleCoverage.missingSkills?.filter((s) => s.kind !== "preferred")?.length ?? ruleCoverage.missingSkills?.length ?? 0,
        });
        raw = fallbackAssessment(job, resumeText);
        evalSource = "regex";
      } else {
      try {
        const upstream = await fetch(`${STORAGE_API}/api/ai/evaluate`, {
          method: "POST",
          headers: { "Content-Type": "application/json", Accept: "application/json" },
          body: JSON.stringify({
            resumeText, jobId: job.id, jobTitle: job.title,
            jobDescription: job.description,
            jobRequirements: job.requirements,
            candidateName: String(req.body.candidateName || ""),
            deterministicResult: ruleCoverage,
          }),
          signal: AbortSignal.timeout(30000),
        });
        if (upstream.ok) {
          raw = await upstream.json();
          evalSource = "ai";
          console.log("[evaluate] AI score:", raw.score, "backend eval source: ai");
        } else {
          const errText = await upstream.text();
          console.log("[evaluate] FastAPI returned HTTP", upstream.status, errText.slice(0, 240));
          debugUnifyLog("O2", "server.ts:POST /api/evaluate", "fastapi evaluate result", {
            runId: "eval-debug",
            httpStatus: upstream.status,
            evalSource,
            jobTitle: job.title,
            resumeLen: resumeText.length,
            error: errText.slice(0, 240),
          });
        }
        if (upstream.ok) {
          debugUnifyLog("O2", "server.ts:POST /api/evaluate", "fastapi evaluate result", {
            runId: "eval-debug",
            httpStatus: upstream.status,
            evalSource,
            jobTitle: job.title,
            resumeLen: resumeText.length,
          });
        }
      } catch (e) {
        console.log("[evaluate] FastAPI unreachable, using local fallback:", String(e).slice(0, 80));
        debugUnifyLog("O2", "server.ts:POST /api/evaluate", "fastapi evaluate error", {
          runId: "eval-debug",
          error: String(e).slice(0, 160),
          jobTitle: job.title,
          resumeLen: resumeText.length,
        });
      }
      }

      if (!raw) {
        // Fallback to local regex/keyword scoring
        raw = fallbackAssessment(job, resumeText);
        evalSource = "regex";
        console.log("[evaluate] local fallback score:", raw.score);
      }

      // The model may contribute dimension estimates, but the published score,
      // hits, gaps and evidence are always replaced by the deterministic rule result.
      raw = lockAssessmentToCoverage(raw, ruleCoverage);
      raw.evaluationSource = evalSource === "ai" ? "rules_with_model_dimensions" : "rules_only";
      raw.jobId = job.id;
      raw.jobTitle = job.title;
      raw.jobRematched = jobRematched;
      raw.requestedJobTitle = requestedJob.title;
      console.log("[evaluate] deterministic score:", raw.score, "locked:", raw.scoreLocked, "job:", job.title, "rematched:", jobRematched);

      raw.candidateName = String(req.body.candidateName || raw.candidateName || "匿名候选人").trim() || "匿名候选人";
      if (req.body.resumeParse && typeof req.body.resumeParse === "object") raw.resumeParse = req.body.resumeParse;
      const authUser = (req as any).authUser || {};
      const ownerUserId = Number(authUser.id || authUser.user_id);
      const userId = authUserId(req);
      const state = await readHrState(userId);
      const requestedCandidateId = String(req.body.candidateId || "").trim();
      let candidate = (requestedCandidateId && state.candidates.find((x) => x.id === requestedCandidateId))
        || state.candidates.find((x) => x.name === raw.candidateName);

      if (!candidate) {
        const extractedFields = extractResumeFields(resumeText);
        candidate = {
          id: crypto.randomUUID(),
          name: raw.candidateName,
          email: "",
          phone: "",
          stage: "已评估",
          skills: extractedFields.skills || [],
          experienceYears: Number(extractedFields.years) || 0,
          education: extractedFields.education || "本科",
          projectScore: 0,
          collaborationScore: 0,
          profileText: resumeText,
          createdAt: new Date().toISOString(),
        };
        state.candidates.unshift(candidate);
      } else {
        candidate.stage = candidate.stage === "待评估" || !candidate.stage ? "已评估" : candidate.stage;
        if (resumeText && resumeText.length > 20) candidate.profileText = resumeText;
      }

      const assessment = await persistCandidateAssessment(
        Number.isFinite(ownerUserId) ? ownerUserId : userId,
        candidate,
        raw,
        job,
      );
      candidate.projectScore = assessment.score;
      candidate.collaborationScore = assessment.radar.collaboration;
      syncCandidateJobFits(candidate, assessmentsForUser(Number.isFinite(ownerUserId) ? ownerUserId : userId), { force: true });
      debugUnifyLog("H8", "server.ts:POST /api/evaluate", "candidate metrics before hr write", {
        runId: "post-fix",
        userId,
        candidateId: candidate.id,
        candidateName: candidate.name,
        assessmentId: assessment.id,
        projectScore: candidate.projectScore,
        collaborationScore: candidate.collaborationScore,
        radarTechnical: assessment.radar.technical,
        radarCollaboration: assessment.radar.collaboration,
        score: assessment.score,
      });
      debugSessionLog("B", "server.ts:POST /api/evaluate", "evaluate score vs radar mapped to graph", {
        runId: "post-fix",
        candidateId: candidate.id,
        assessmentScore: assessment.score,
        radarTechnical: assessment.radar.technical,
        radarCollaboration: assessment.radar.collaboration,
        mappedProjectScore: candidate.projectScore,
        scoreEqualsProjectScore: assessment.score === candidate.projectScore,
      });
      await lockedWrite(() => writeHrState(state, userId, { persistCandidates: true }));
      // #region agent log
      debugUnifyLog("H3", "server.ts:POST /api/evaluate", "evaluate persisted candidate+assessment", {
        runId: "post-fix",
        userId,
        ownerUserId,
        requestedCandidateId,
        candidateId: candidate.id,
        candidateCreated: !requestedCandidateId || requestedCandidateId !== candidate.id,
        assessmentId: assessment.id,
        name: assessment.candidateName,
        stage: candidate.stage,
      });
      // #endregion

      const vectorCapture = await captureTalentVector({ ...candidate, name: assessment.candidateName, skills: candidate?.skills || [], profileText: resumeText, projectScore: assessment.score, collaborationScore: assessment.radar.collaboration, updatedAt: assessment.createdAt },_extractToken(req));
      debugUnifyLog("O4", "server.ts:POST /api/evaluate", "evaluate done", {
        runId: "post-fix",
        evalSource,
        candidateId: candidate.id,
        assessmentId: assessment.id,
        score: assessment.score,
        jobId: job.id,
        jobTitle: job.title,
        jobRematched,
        requestedJobTitle: requestedJob.title,
      });
      res.json({
        ...assessment,
        vectorCapture,
        jobFits: candidate.jobFits || [],
        recommendedJobs: candidate.recommendedJobs || [],
      });
    } catch (error) {
      debugUnifyLog("O4", "server.ts:POST /api/evaluate", "evaluate handler error", {
        runId: "eval-debug",
        error: error instanceof Error ? error.message : String(error),
      });
      next(error);
    }
  });

  app.use((error: any, _req: express.Request, res: express.Response, _next: express.NextFunction) => {
    console.error(error); const status = error.status || (error.code === "LIMIT_FILE_SIZE" ? 413 : 500);
    res.status(status).json({ error: status === 413 ? "文件不能超过 10MB" : error.message || "服务器处理失败" });
  });

  if (process.env.NODE_ENV !== "production") {
    const vite = await createViteServer({ server: { middlewareMode: true }, appType: "spa" }); app.use(vite.middlewares);
  } else {
    const distPath = path.join(process.cwd(), "dist"); app.use(express.static(distPath)); app.get("*", (_req, res) => res.sendFile(path.join(distPath, "index.html")));
  }
  app.listen(port, "0.0.0.0", () => {
    console.log(`TalentMatch: http://localhost:${port}`);
    // Hydrate showcase resumes into existing per-user HR files (idempotent).
    void (async () => {
      try {
        const files = await fs.readdir(runtimeDataDir);
        for (const file of files) {
          const matched = /^hr_state_u(\d+)\.json$/.exec(file);
          if (!matched) continue;
          const userId = Number(matched[1]);
          if (!Number.isFinite(userId) || userId <= 0) continue;
          await loadAssessmentsForUser(userId);
          const result = await seedDemoForUser(userId, { replaceIsolationOnly: true });
          console.log(`[demo-seed] user ${userId}: candidates=${result.candidates}, assessments+=${result.assessmentsAdded}`);
        }
      } catch (error) {
        console.warn("[demo-seed] skipped:", error instanceof Error ? error.message : error);
      }
    })();
  });
}

startServer().catch(console.error);
