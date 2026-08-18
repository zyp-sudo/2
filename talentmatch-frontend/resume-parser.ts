import path from "node:path";
import { existsSync } from "node:fs";
import fs from "node:fs/promises";

import mammoth from "mammoth";
import { PDFParse } from "pdf-parse";


export type ResumeLayoutMode = "plain" | "multi_column" | "table" | "mixed" | "unknown";
export type ResumeQualityStatus = "ok" | "needs_review" | "failed";

export type ResumeInputFile = {
  originalname: string;
  mimetype: string;
  buffer: Buffer;
};

export type ResumePageDetail = {
  page: number;
  source: "native_text" | "ocr";
  characters: number;
  confidence: number;
  layout: ResumeLayoutMode;
};

export type ResumeParseResult = {
  text: string;
  parser: string;
  pageCount: number;
  ocrApplied: boolean;
  ocrPages: number[];
  layout: ResumeLayoutMode;
  pages: ResumePageDetail[];
  quality: {
    status: ResumeQualityStatus;
    score: number;
    warnings: string[];
  };
};

type OcrBlock = {
  text?: string;
  confidence?: number;
  bbox?: { x0: number; y0: number; x1: number; y1: number };
};

type OcrResult = {
  text: string;
  confidence: number;
  layout: ResumeLayoutMode;
};

const MAX_OCR_PAGES = 12;
const MIN_NATIVE_PAGE_CHARACTERS = 40;
const STORAGE_API = process.env.STORAGE_API_URL || "http://127.0.0.1:8080";


export function normalizeResumeText(value: string): string {
  return String(value || "")
    .replace(/[\u200B-\u200D\uFEFF]/g, "")
    .replace(/[\x00-\x08\x0B\x0C\x0E-\x1F]/g, " ")
    .replace(/\r\n?/g, "\n")
    .split("\n")
    .map((line) => line.replace(/[ \t]+$/g, "").replace(/^[ \t]+/g, ""))
    .filter((line, index, lines) => line || (index > 0 && lines[index - 1]))
    .join("\n")
    .replace(/\n{3,}/g, "\n\n")
    .trim();
}


export function scoreTextQuality(value: string): number {
  const text = normalizeResumeText(value);
  if (!text) return 0;
  const compact = text.replace(/\s/g, "");
  if (!compact) return 0;
  const plausible = (compact.match(/[\p{Script=Han}A-Za-z0-9@.+_\-:/，。；、（）()【】%]/gu) || []).length;
  const plausibleRatio = plausible / compact.length;
  const replacementRatio = (compact.match(/[�□■◆]/g) || []).length / compact.length;
  const lengthScore = Math.min(1, compact.length / 280);
  const sectionHits = ["教育", "工作", "项目", "技能", "经验", "education", "experience", "project", "skill"]
    .filter((keyword) => text.toLowerCase().includes(keyword)).length;
  const sectionScore = Math.min(1, sectionHits / 4);
  const score = plausibleRatio * 0.55 + lengthScore * 0.25 + sectionScore * 0.20 - replacementRatio * 1.5;
  return Math.round(Math.max(0, Math.min(1, score)) * 10000) / 10000;
}


export function detectTextLayout(value: string): ResumeLayoutMode {
  const lines = normalizeResumeText(value).split("\n").filter(Boolean);
  if (!lines.length) return "unknown";
  const tableLines = lines.filter((line) => /\S\t+\S/.test(line) || (line.match(/[|｜]/g) || []).length >= 2).length;
  if (tableLines >= 2) return "table";
  const splitLines = lines.filter((line) => /\S {4,}\S/.test(line)).length;
  if (splitLines >= 2 || splitLines / lines.length >= 0.2) return "multi_column";
  return "plain";
}


export function reconstructSpacedColumns(value: string): { text: string; layout: ResumeLayoutMode } {
  const lines = normalizeResumeText(value).split("\n").filter(Boolean);
  const splitLines = lines.map((line) => {
    const match = line.match(/^(.+?) {4,}(.+)$/);
    return match ? { left: match[1].trim(), right: match[2].trim() } : null;
  });
  const firstSplit = splitLines.findIndex(Boolean);
  const splitCount = splitLines.filter(Boolean).length;
  if (firstSplit < 0 || splitCount < 2 || splitCount / lines.length < 0.25) {
    return { text: normalizeResumeText(value), layout: detectTextLayout(value) };
  }

  const header = lines.slice(0, firstSplit);
  const left: string[] = [];
  const right: string[] = [];
  for (let index = firstSplit; index < lines.length; index += 1) {
    const split = splitLines[index];
    if (split) {
      left.push(split.left);
      right.push(split.right);
    } else {
      left.push(lines[index]);
    }
  }
  return {
    text: normalizeResumeText([...header, ...left, ...right].join("\n")),
    layout: "multi_column",
  };
}


function blockCenterX(block: OcrBlock): number {
  return ((block.bbox?.x0 || 0) + (block.bbox?.x1 || 0)) / 2;
}


function blockCenterY(block: OcrBlock): number {
  return ((block.bbox?.y0 || 0) + (block.bbox?.y1 || 0)) / 2;
}


export function reconstructOcrBlocks(blocks: OcrBlock[] | null | undefined, pageWidth: number): {
  text: string;
  layout: ResumeLayoutMode;
} {
  const usable = (blocks || []).filter((block) => normalizeResumeText(block.text || "") && block.bbox);
  if (!usable.length) return { text: "", layout: "unknown" };
  const full = usable.filter((block) => ((block.bbox?.x1 || 0) - (block.bbox?.x0 || 0)) >= pageWidth * 0.68);
  const narrow = usable.filter((block) => !full.includes(block));
  const left = narrow.filter((block) => blockCenterX(block) < pageWidth * 0.48);
  const right = narrow.filter((block) => blockCenterX(block) > pageWidth * 0.52);
  const isMultiColumn = left.length >= 2 && right.length >= 2;
  const byY = (a: OcrBlock, b: OcrBlock) => blockCenterY(a) - blockCenterY(b) || blockCenterX(a) - blockCenterX(b);

  let ordered: OcrBlock[];
  if (isMultiColumn) {
    const firstColumnY = Math.min(...narrow.map(blockCenterY));
    const lastColumnY = Math.max(...narrow.map(blockCenterY));
    const header = full.filter((block) => blockCenterY(block) <= firstColumnY).sort(byY);
    const footer = full.filter((block) => blockCenterY(block) >= lastColumnY).sort(byY);
    const middle = full.filter((block) => !header.includes(block) && !footer.includes(block)).sort(byY);
    const center = narrow.filter((block) => !left.includes(block) && !right.includes(block)).sort(byY);
    ordered = [
      ...header,
      ...left.sort(byY),
      ...middle,
      ...center,
      ...right.sort(byY),
      ...footer,
    ];
  } else {
    ordered = [...usable].sort(byY);
  }
  return {
    text: normalizeResumeText(ordered.map((block) => block.text || "").join("\n")),
    layout: isMultiColumn ? "multi_column" : "plain",
  };
}


function decodeHtml(value: string): string {
  const entities: Record<string, string> = {
    "&nbsp;": " ", "&amp;": "&", "&lt;": "<", "&gt;": ">", "&quot;": '"', "&#39;": "'",
  };
  return value
    .replace(/&(nbsp|amp|lt|gt|quot|#39);/g, (entity) => entities[entity] || entity)
    .replace(/&#(\d+);/g, (_match, code) => String.fromCodePoint(Number(code)));
}


export function structuredTextFromDocxHtml(html: string): { text: string; layout: ResumeLayoutMode } {
  const hasTable = /<table\b/i.test(html);
  const text = decodeHtml(html)
    .replace(/<br\s*\/?\s*>/gi, "\n")
    .replace(/<\/td\s*>/gi, "\t")
    .replace(/<\/tr\s*>/gi, "\n")
    .replace(/<\/(p|h[1-6]|li)\s*>/gi, "\n")
    .replace(/<li\b[^>]*>/gi, "• ")
    .replace(/<[^>]+>/g, "");
  return { text: normalizeResumeText(text), layout: hasTable ? "table" : detectTextLayout(text) };
}


function resolveTessdataPath(): string {
  const candidates = [
    process.env.TESSDATA_PATH,
    path.resolve(process.cwd(), "public", "tessdata"),
    path.resolve(process.cwd(), "dist", "tessdata"),
    path.resolve(process.cwd(), "talentmatch-frontend", "public", "tessdata"),
  ].filter(Boolean) as string[];
  const selected = candidates.find((candidate) =>
    existsSync(path.join(candidate, "chi_sim.traineddata.gz")) &&
    existsSync(path.join(candidate, "eng.traineddata.gz")),
  );
  if (!selected) throw new Error("本地 OCR 语言模型不存在，请检查 public/tessdata");
  return selected;
}


async function createOcrWorker(): Promise<any> {
  const tesseract = await import("tesseract.js");
  const langPath = resolveTessdataPath();
  const cachePath = path.resolve(process.cwd(), "data", ".tesseract-cache");
  await fs.mkdir(cachePath, { recursive: true });
  // `chi_sim` also includes Latin recognition. Using it as a single model avoids
  // a tesseract.js Node/Windows initialization defect observed with `chi_sim+eng`.
  const worker = await tesseract.createWorker("chi_sim", 1, {
    langPath,
    cachePath,
    gzip: true,
  });
  await worker.setParameters({
    tessedit_pageseg_mode: tesseract.PSM.AUTO,
    preserve_interword_spaces: "1",
    user_defined_dpi: "220",
  });
  return { worker, PSM: tesseract.PSM };
}


function peekImageSize(buffer: Buffer): { width: number; height: number } {
  if (buffer.length >= 24 && buffer[0] === 0x89 && buffer[1] === 0x50 && buffer[2] === 0x4e) {
    return { width: buffer.readUInt32BE(16), height: buffer.readUInt32BE(20) };
  }
  if (buffer.length > 12 && buffer[0] === 0xff && buffer[1] === 0xd8) {
    let offset = 2;
    while (offset + 9 < buffer.length) {
      if (buffer[offset] !== 0xff) break;
      const marker = buffer[offset + 1];
      const size = buffer.readUInt16BE(offset + 2);
      if (marker >= 0xc0 && marker <= 0xc3) {
        return { height: buffer.readUInt16BE(offset + 5), width: buffer.readUInt16BE(offset + 7) };
      }
      offset += 2 + size;
    }
  }
  return { width: 1800, height: 2400 };
}

const RESUME_SURNAMES = "李王张刘陈杨赵黄周吴徐孙马胡朱郭何罗高林郑梁谢唐许冯宋韩邓彭曹曾田萧潘袁蔡蒋余于杜叶程魏苏吕丁任卢姚钟姜崔谭陆范汪廖石金韦贾夏付方白邹孟熊秦邱江尹薛闫段雷侯龙史陶黎贺顾毛郝龚邵万钱严覃武戴莫孔沈董傅康乔文聂柳申向温樊安殷邢欧颜庄岳齐辛翟鲁褚阮童";
const RESUME_NAME_BLACKLIST = /简历|个人|电话|手机|邮箱|学校|大学|公司|岗位|职位|专业|学历|工程师|经理|主管|总监|专员|开发|前端|后端|算法|测试|运维|产品|设计|运营|技术|项目|经验|教育|工作|能力|技能/;

export function pickResumeHeaderName(value: string): string {
  const compact = String(value || "").replace(/[A-Za-z0-9@._:/\-]+/g, " ").replace(/\s+/g, "");
  if (!compact) return "";
  const window = compact.slice(0, 48);
  for (const len of [3, 2, 4]) {
    for (let index = 0; index < window.length; index += 1) {
      if (!RESUME_SURNAMES.includes(window[index])) continue;
      const sub = window.slice(index, index + len);
      if (!/^[一-鿿]+$/.test(sub) || RESUME_NAME_BLACKLIST.test(sub)) continue;
      return sub;
    }
  }
  return "";
}

export function repairResumeOcrText(value: string): string {
  return normalizeResumeText(value)
    .replace(/Al(?=GC| 方向|产品| 产品)/g, "AI")
    .replace(/热悉/g, "熟悉")
    .replace(/清东新区/g, "浦东新区")
    .replace(/后合管理/g, "后台管理")
    .replace(/移动冰/g, "移动端")
    .replace(/Nodejs/gi, "Node.js")
    .replace(/9ihub/gi, "github")
    .replace(/Axure\s*[<＜]\s*/g, "Axure | ");
}

async function recognizeWithRapidOcr(file: ResumeInputFile): Promise<OcrResult | null> {
  try {
    const form = new FormData();
    form.append(
      "file",
      new File([new Uint8Array(file.buffer)], file.originalname || "resume.png", {
        type: file.mimetype || "image/png",
      }),
    );
    const response = await fetch(`${STORAGE_API}/api/ocr/image`, {
      method: "POST",
      body: form,
      signal: AbortSignal.timeout(90000),
    });
    if (!response.ok) return null;
    const data = await response.json() as {
      text?: string;
      layout?: ResumeLayoutMode;
      confidence?: number;
    };
    const text = repairResumeOcrText(String(data.text || ""));
    if (text.length < 20) return null;
    return {
      text,
      confidence: Math.max(0, Math.min(1, Number(data.confidence || 0))),
      layout: data.layout === "multi_column" || data.layout === "plain" || data.layout === "table" || data.layout === "mixed"
        ? data.layout
        : detectTextLayout(text),
    };
  } catch {
    return null;
  }
}

async function recognizeWithWorker(workerBundle: any, image: Buffer, pageWidth: number): Promise<OcrResult> {
  const { worker, PSM } = workerBundle;
  const run = async (mode: string): Promise<OcrResult> => {
    await worker.setParameters({ tessedit_pageseg_mode: mode });
    const result = await worker.recognize(
      image,
      {},
      { text: true, blocks: true },
    );
    const measuredWidth = Number(result.data.width) || pageWidth;
    const reconstructed = reconstructOcrBlocks(result.data.blocks as OcrBlock[] | null, measuredWidth);
    const spacedColumns = reconstructSpacedColumns(result.data.text || "");
    const selected = spacedColumns.layout === "multi_column" ? spacedColumns : reconstructed;
    const selectedText = repairResumeOcrText(selected.text || normalizeResumeText(result.data.text || ""));
    return {
      text: selectedText,
      confidence: Math.max(0, Math.min(1, Number(result.data.confidence || 0) / 100)),
      layout: selected.layout === "unknown" ? detectTextLayout(selectedText) : selected.layout,
    };
  };

  const primary = await run(PSM.AUTO);
  const primaryScore = scoreTextQuality(primary.text) * 0.45 + primary.confidence * 0.55;
  if (primaryScore >= 0.58 && primary.text.length >= 50) return primary;
  const fallback = await run(PSM.SPARSE_TEXT);
  const fallbackScore = scoreTextQuality(fallback.text) * 0.45 + fallback.confidence * 0.55;
  return fallbackScore > primaryScore ? fallback : primary;
}


function summarizeResult(
  text: string,
  parser: string,
  pages: ResumePageDetail[],
  warnings: string[],
): ResumeParseResult {
  const normalized = normalizeResumeText(text);
  const qualityScore = pages.length
    ? pages.reduce((total, page) => total + page.confidence, 0) / pages.length
    : scoreTextQuality(normalized);
  const roundedScore = Math.round(Math.max(0, Math.min(1, qualityScore)) * 10000) / 10000;
  let status: ResumeQualityStatus = "ok";
  if (normalized.length < 20) status = "failed";
  else if (roundedScore < 0.62 || warnings.some((warning) => /truncated|low_confidence|page_without_text/.test(warning))) {
    status = "needs_review";
  }
  const layouts = new Set(pages.map((page) => page.layout).filter((layout) => layout !== "unknown"));
  const layout: ResumeLayoutMode = layouts.size > 1 ? "mixed" : (layouts.values().next().value || "unknown");
  return {
    text: normalized,
    parser,
    pageCount: pages.length,
    ocrApplied: pages.some((page) => page.source === "ocr"),
    ocrPages: pages.filter((page) => page.source === "ocr").map((page) => page.page),
    layout,
    pages,
    quality: { status, score: roundedScore, warnings: [...new Set(warnings)] },
  };
}


async function parseImage(file: ResumeInputFile): Promise<ResumeParseResult> {
  const size = peekImageSize(file.buffer);
  const rapid = await recognizeWithRapidOcr(file);
  const result = rapid || await (async () => {
    const bundle = await createOcrWorker();
    try {
      return await recognizeWithWorker(bundle, file.buffer, size.width);
    } finally {
      await bundle.worker.terminate();
    }
  })();
  const text = repairResumeOcrText(result.text);
  const confidence = result.confidence * 0.65 + scoreTextQuality(text) * 0.35;
  const warnings = confidence < 0.62 ? ["low_confidence_ocr"] : [];
  const engine = rapid ? "image_rapidocr" : "image_tesseract_ocr";
  return summarizeResult(text, engine, [{
    page: 1,
    source: "ocr",
    characters: text.length,
    confidence,
    layout: result.layout,
  }], warnings);
}


async function parsePdf(file: ResumeInputFile, forceOcr: boolean): Promise<ResumeParseResult> {
  const parser = new PDFParse({ data: file.buffer });
  const warnings: string[] = [];
  try {
    let textResult: Awaited<ReturnType<PDFParse["getText"]>> | null = null;
    try {
      textResult = await parser.getText();
    } catch {
      warnings.push("native_text_extraction_failed");
    }
    const total = textResult?.total || 0;
    const nativeByPage = new Map((textResult?.pages || []).map((page) => [page.num, normalizeResumeText(page.text || "")]));
    const candidatePages = (textResult?.pages || [])
      .filter((page) => {
        const text = nativeByPage.get(page.num) || "";
        return forceOcr || text.length < MIN_NATIVE_PAGE_CHARACTERS || scoreTextQuality(text) < 0.45 || detectTextLayout(text) === "multi_column";
      })
      .map((page) => page.num);
    if (!textResult || !textResult.pages.length) {
      candidatePages.push(...Array.from({ length: Math.min(total || MAX_OCR_PAGES, MAX_OCR_PAGES) }, (_value, index) => index + 1));
    }
    const uniqueCandidates = [...new Set(candidatePages)].slice(0, MAX_OCR_PAGES);
    if (candidatePages.length > MAX_OCR_PAGES || total > MAX_OCR_PAGES && uniqueCandidates.length === MAX_OCR_PAGES) {
      warnings.push("ocr_pages_truncated_at_12");
    }

    const ocrByPage = new Map<number, OcrResult>();
    if (uniqueCandidates.length || (!textResult && total === 0)) {
      const screenshot = await parser.getScreenshot({
        ...(uniqueCandidates.length ? { partial: uniqueCandidates } : { first: MAX_OCR_PAGES }),
        desiredWidth: 1800,
        imageDataUrl: false,
        imageBuffer: true,
      });
      let bundle: any = null;
      try {
        for (const page of screenshot.pages) {
          const buffer = Buffer.from(page.data);
          const rapid = await recognizeWithRapidOcr({
            originalname: `${file.originalname}.p${page.pageNumber}.png`,
            mimetype: "image/png",
            buffer,
          });
          if (rapid) {
            ocrByPage.set(page.pageNumber, rapid);
            continue;
          }
          if (!bundle) bundle = await createOcrWorker();
          ocrByPage.set(page.pageNumber, await recognizeWithWorker(bundle, buffer, page.width));
        }
      } finally {
        if (bundle) await bundle.worker.terminate();
      }
    }

    const pageCount = Math.max(total, ...nativeByPage.keys(), ...ocrByPage.keys(), 0);
    const pages: ResumePageDetail[] = [];
    const texts: string[] = [];
    for (let pageNumber = 1; pageNumber <= pageCount; pageNumber += 1) {
      const nativeText = nativeByPage.get(pageNumber) || "";
      const nativeQuality = scoreTextQuality(nativeText);
      const nativeLayout = detectTextLayout(nativeText);
      const ocr = ocrByPage.get(pageNumber);
      const ocrQuality = ocr ? ocr.confidence * 0.65 + scoreTextQuality(ocr.text) * 0.35 : 0;
      const useOcr = Boolean(ocr && (
        forceOcr ||
        nativeText.length < MIN_NATIVE_PAGE_CHARACTERS ||
        nativeQuality < 0.45 ||
        (nativeLayout === "multi_column" && ocrQuality >= nativeQuality - 0.05)
      ));
      const selectedText = useOcr ? (ocr?.text || "") : nativeText;
      const confidence = useOcr ? ocrQuality : nativeQuality;
      const layout = useOcr ? (ocr?.layout || "unknown") : nativeLayout;
      if (!selectedText) warnings.push(`page_without_text:${pageNumber}`);
      if (confidence < 0.55) warnings.push(`low_confidence_page:${pageNumber}`);
      texts.push(selectedText);
      pages.push({
        page: pageNumber,
        source: useOcr ? "ocr" : "native_text",
        characters: selectedText.length,
        confidence,
        layout,
      });
    }
    const parserName = pages.some((page) => page.source === "ocr")
      ? (pages.some((page) => page.source === "native_text") ? "pdf_hybrid_text_ocr" : "pdf_image_ocr")
      : "pdf_native_text";
    return summarizeResult(texts.join("\n\n"), parserName, pages, warnings);
  } finally {
    await parser.destroy();
  }
}


async function parseDocx(file: ResumeInputFile): Promise<ResumeParseResult> {
  const [raw, html] = await Promise.all([
    mammoth.extractRawText({ buffer: file.buffer }),
    mammoth.convertToHtml({ buffer: file.buffer }),
  ]);
  const structured = structuredTextFromDocxHtml(html.value || "");
  const rawText = normalizeResumeText(raw.value || "");
  const text = structured.text.length >= rawText.length * 0.7 ? structured.text : rawText;
  const confidence = scoreTextQuality(text);
  const warnings = [
    ...(raw.messages || []).map((message) => `docx:${message.type}`),
    ...(html.messages || []).map((message) => `docx:${message.type}`),
  ];
  return summarizeResult(text, structured.layout === "table" ? "docx_mammoth_structured" : "docx_mammoth", [{
    page: 1,
    source: "native_text",
    characters: text.length,
    confidence,
    layout: structured.layout,
  }], warnings);
}


export async function parseResumeFile(file: ResumeInputFile, options: { forceOcr?: boolean } = {}): Promise<ResumeParseResult> {
  const ext = path.extname(file.originalname).toLowerCase();
  if (ext === ".txt" || ext === ".md" || file.mimetype.startsWith("text/")) {
    const text = normalizeResumeText(file.buffer.toString("utf8"));
    const confidence = scoreTextQuality(text);
    return summarizeResult(text, "plain_text", [{
      page: 1,
      source: "native_text",
      characters: text.length,
      confidence,
      layout: detectTextLayout(text),
    }], []);
  }
  if (ext === ".docx") return parseDocx(file);
  if (ext === ".pdf") return parsePdf(file, Boolean(options.forceOcr));
  if (file.mimetype.startsWith("image/") || /\.(png|jpe?g|webp|bmp|tiff?)$/i.test(file.originalname)) {
    return parseImage(file);
  }
  throw Object.assign(new Error("暂不支持该文件格式，请上传 PDF、DOCX、TXT、PNG、JPG、WebP、BMP 或 TIFF"), { status: 415 });
}
