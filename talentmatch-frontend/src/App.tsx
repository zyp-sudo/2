import { lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { CSSProperties } from "react";
import { createPortal } from "react-dom";
import PlatformPage, { type PageKey, type JobSectionKey, TalentGraphPage } from "./PlatformPages";

const InterviewManagement = lazy(() => import("./pages/InterviewManagement"));
const DevelopmentPlans = lazy(() => import("./pages/DevelopmentPlans"));
import { Archive, LogOut, AlertTriangle, ArrowUpRight, Bell, CalendarDays, Check, ChevronDown, FileImage, FileText, FileUp, Handshake, Plus, RefreshCw, Sparkles, UserRound, X } from "lucide-react";
import CandidateCard, { type CardData, type ResultPanelState } from "./components/matching/CandidateCard";
import type { ResumeEvidenceAudit, ResumeFieldEvidence } from "../resume-evidence";
import MatchResultPanel, {
  PANEL_DEFAULT_H,
  PANEL_DEFAULT_W,
  PANEL_MINI_H,
  PANEL_MINI_W,
} from "./components/matching/MatchResultPanel";
import MatchWhiteboard, { type WhiteboardData, type BoardMode, type WhiteboardText } from "./components/matching/MatchWhiteboard";
import DraftPanel from "./components/matching/DraftPanel";
import LoginModal from "./components/auth/LoginModal";
import type { AssessmentViewModel } from "./types";
import { isLoggedIn, getSavedUser, logout, authFetch, type AuthUser } from "./auth";
import AuthGuard from "./components/auth/AuthGuard";
import { CandidateAvatar } from "./components/common/CandidateAvatar";
import { evaluateRequiredSkillCoverage, JOB_INTENT_LABEL_PATTERN, JOB_TITLE_CAPTURE_PATTERN, resolveRoleTemplateId, roleRequirementsFor } from "../match-engine";

type Job = { id:string; name:string; description?:string };
type Assessment = AssessmentViewModel;
type Candidate = { name:string; phone:string; email:string };
type Notice = { id:string;entityId?:string;candidateId?:string;type:"interview"|"resume";title:string;detail:string;time:string };
type ExistingCandidate = {
  id:string;
  name?:string;
  skills?:string[];
  experienceYears?:number;
  education?:string;
  profileText?:string;
  avatar?:string;
  stage?:string;
  latestAssessment?:{
    id?:string;
    jobId?:string;
    jobTitle?:string;
    score?:number;
    matchLevel?:string;
    skillGaps?:string[];
    highlights?:string[];
    radar?:{technical?:number;experience?:number;collaboration?:number;education?:number;softSkills?:number};
    experienceMatch?:{relevance?:number;alignment?:number};
    recommendation?:string;
    scoreSource?:string;
    scoreLocked?:boolean;
    matching?:AssessmentViewModel["matching"];
  };
  recommendedJobs?:Array<{jobId:string;jobTitle:string;score:number}>;
};

function libraryAssessmentToResult(item:NonNullable<ExistingCandidate["latestAssessment"]>):Assessment{
  const radar=item.radar||{};
  const exp=item.experienceMatch||{relevance:item.score||0,alignment:item.score||0};
  return {
    score:Number(item.score)||0,
    level:String(item.matchLevel||"已评估"),
    industry:Number(exp.relevance)||Number(item.score)||0,
    title:Number(exp.alignment)||Number(item.score)||0,
    gaps:Array.isArray(item.skillGaps)?item.skillGaps:[],
    strengths:Array.isArray(item.highlights)?item.highlights:[],
    radar:[Number(radar.technical)||0,Number(radar.experience)||0,Number(radar.collaboration)||0,Number(radar.education)||0,Number(radar.softSkills)||0],
    recommendation:item.recommendation,
    scoreSource:item.scoreSource,
    scoreLocked:item.scoreLocked,
    matching:item.matching,
  };
}

const MATCH_CARD_W = 268;
const MATCH_CARD_COLLAPSED_H = 168;

const rectsOverlap = (
  a: { x: number; y: number; w: number; h: number },
  b: { x: number; y: number; w: number; h: number },
  pad = 16,
) => !(a.x + a.w + pad <= b.x || b.x + b.w + pad <= a.x || a.y + a.h + pad <= b.y || b.y + b.h + pad <= a.y);

const findFreeResultPanelPosition = (
  preferred: { x: number; y: number },
  occupied: Array<{ x: number; y: number; w: number; h: number }>,
  workspaceW = 900,
  workspaceH = 700,
  panelW = PANEL_DEFAULT_W,
  panelH = PANEL_DEFAULT_H,
) => {
  const candidates = [
    preferred,
    { x: preferred.x, y: preferred.y + 40 },
    { x: preferred.x + 36, y: preferred.y },
    { x: preferred.x + 36, y: preferred.y + 48 },
    { x: Math.max(16, preferred.x - panelW - 24), y: preferred.y },
    { x: preferred.x, y: Math.max(16, preferred.y - 48) },
  ];
  for (let i = 0; i < 24; i++) {
    candidates.push({ x: 24 + (i % 4) * (panelW * 0.35), y: 24 + Math.floor(i / 4) * 48 });
  }
  for (const pos of candidates) {
    const x = Math.max(8, Math.min(pos.x, Math.max(8, workspaceW - panelW - 8)));
    const y = Math.max(8, Math.min(pos.y, Math.max(8, workspaceH - panelH - 8)));
    const box = { x, y, w: panelW, h: panelH };
    if (!occupied.some((item) => rectsOverlap(box, item))) return { x, y };
  }
  return {
    x: Math.max(8, Math.min(preferred.x, workspaceW - panelW - 8)),
    y: Math.max(8, Math.min(preferred.y, workspaceH - panelH - 8)),
  };
};

const defaultResultPanelNearCard = (
  card: { x: number; y: number },
  others: CardData[],
  workspaceW = 900,
  workspaceH = 700,
): ResultPanelState => {
  const occupied = [
    ...others.map((item) => ({ x: item.x, y: item.y, w: MATCH_CARD_W, h: MATCH_CARD_COLLAPSED_H })),
    ...others
      .filter((item) => item.resultPanel)
      .map((item) => ({
        x: item.resultPanel!.x,
        y: item.resultPanel!.y,
        w: item.resultPanel!.minimized ? PANEL_MINI_W : item.resultPanel!.width,
        h: item.resultPanel!.minimized ? PANEL_MINI_H : item.resultPanel!.height,
      })),
  ];
  const preferred = { x: card.x + MATCH_CARD_W + 28, y: card.y };
  const pos = findFreeResultPanelPosition(preferred, occupied, workspaceW, workspaceH);
  return { x: pos.x, y: pos.y, width: PANEL_DEFAULT_W, height: PANEL_DEFAULT_H, minimized: false };
};

const normalizeResultPanel = (raw: any): ResultPanelState | undefined => {
  if (!raw || typeof raw !== "object") return undefined;
  return {
    x: Math.max(8, Number(raw.x) || 24),
    y: Math.max(8, Number(raw.y) || 24),
    width: Math.min(360, Math.max(260, Number(raw.width) || PANEL_DEFAULT_W)),
    height: Math.min(560, Math.max(320, Number(raw.height) || PANEL_DEFAULT_H)),
    minimized: Boolean(raw.minimized),
  };
};

const hydrateCard = (card: CardData, all: CardData[]): CardData => {
  const next: CardData = {
    ...card,
    x: Math.max(72, Number(card.x) || 72),
    y: Math.max(84, Number(card.y) || 84),
    resultPanel: normalizeResultPanel(card.resultPanel),
  };
  if (next.result && !next.resultPanel) {
    next.resultPanel = defaultResultPanelNearCard(next, all.filter((item) => item.id !== next.id));
  }
  return next;
};

type LinkAnchor = { x: number; y: number; w: number; h: number };

const rectCenter = (r: LinkAnchor) => ({ x: r.x + r.w / 2, y: r.y + r.h / 2 });

const nearestEdgePoint = (from: LinkAnchor, to: LinkAnchor) => {
  const a = rectCenter(from);
  const b = rectCenter(to);
  const dx = b.x - a.x;
  const dy = b.y - a.y;
  if (Math.abs(dx) > Math.abs(dy)) {
    return {
      x: dx >= 0 ? from.x + from.w : from.x,
      y: Math.max(from.y + 12, Math.min(from.y + from.h - 12, a.y)),
    };
  }
  return {
    x: Math.max(from.x + 12, Math.min(from.x + from.w - 12, a.x)),
    y: dy >= 0 ? from.y + from.h : from.y,
  };
};

const buildLinkPath = (from: LinkAnchor, to: LinkAnchor) => {
  const start = nearestEdgePoint(from, to);
  const end = nearestEdgePoint(to, from);
  const dx = end.x - start.x;
  const dy = end.y - start.y;
  const curve = Math.min(80, Math.hypot(dx, dy) * 0.35);
  const horizontal = Math.abs(dx) >= Math.abs(dy);
  const c1 = horizontal
    ? { x: start.x + Math.sign(dx || 1) * curve, y: start.y }
    : { x: start.x, y: start.y + Math.sign(dy || 1) * curve };
  const c2 = horizontal
    ? { x: end.x - Math.sign(dx || 1) * curve, y: end.y }
    : { x: end.x, y: end.y - Math.sign(dy || 1) * curve };
  return {
    d: `M ${start.x} ${start.y} C ${c1.x} ${c1.y}, ${c2.x} ${c2.y}, ${end.x} ${end.y}`,
    start,
    end,
  };
};

const findFreeCardPosition = (cards: Array<{ x: number; y: number }>, workspaceW = 900, workspaceH = 700) => {
  const margin = 18;
  const startX = 88;
  const startY = 100;
  const stepX = MATCH_CARD_W + margin;
  const stepY = MATCH_CARD_COLLAPSED_H + margin;
  const maxCols = Math.max(1, Math.floor(Math.max(280, workspaceW - startX - 48) / stepX));
  const maxRows = Math.max(4, Math.floor(Math.max(320, workspaceH - startY - 48) / stepY));
  for (let i = 0; i < maxCols * maxRows + 12; i++) {
    const col = i % maxCols;
    const row = Math.floor(i / maxCols);
    const x = startX + col * stepX;
    const y = startY + row * stepY;
    const overlaps = cards.some(card =>
      Math.abs(card.x - x) < MATCH_CARD_W - 24 && Math.abs(card.y - y) < MATCH_CARD_COLLAPSED_H - 24
    );
    if (!overlaps) return { x, y };
  }
  return { x: startX + (cards.length % 3) * 28, y: startY + (cards.length % 5) * 28 };
};

const normalizeJobTitle=(value?:string|null)=>{
  let next=String(value??"").trim();
  let previous="";
  while(next!==previous){
    previous=next;
    next=next.replace(/([一-鿿])\s+(?=[一-鿿])/g,"$1");
  }
  return next.replace(/\s*([/·｜|])\s*/g,"$1").replace(/\s{2,}/g," ");
};

/** Rank canvas cards for a job by re-scoring resume text against that job (target job may differ). */
const rankEvaluatedCardsForJob=(
  cards:CardData[],
  jobId:string,
  jobName:string,
)=>{
  return cards
    .map(c=>{
      const sameJob=c.targetJobId===jobId||normalizeJobTitle(c.targetJobTitle)===normalizeJobTitle(jobName);
      const resume=(c.resumeText||"").trim();
      const profile=roleRequirementsFor(jobId,jobName);
      if(resume){
        const coverage=evaluateRequiredSkillCoverage(profile,resume);
        if(coverage.configurationValid){
          return{
            card:c,
            score:coverage.score,
            sameJob,
            scoreMode:(c.result
              ?(sameJob?"same-job-coverage":"cross-job-rescored")
              :(sameJob?"resume-coverage":"cross-job-resume")) as const,
          };
        }
      }
      if(sameJob&&c.result){
        return{card:c,score:c.result.score,sameJob,scoreMode:"same-job-stored" as const};
      }
      return{card:c,score:-1,sameJob,scoreMode:"unscorable" as const};
    })
    .filter(row=>row.score>=0)
    .sort((a,b)=>b.score-a.score||a.card.name.localeCompare(b.card.name,"zh"));
};

const compactCjkResumeText=(value:string)=>{
  let next=value.trim();
  let previous="";
  while(next!==previous){
    previous=next;
    next=next.replace(/([一-鿿])[ \t]+(?=[一-鿿])/g,"$1");
  }
  return next;
};

const organizeResumeText=(fields:{name?:string;skills?:string;years?:string;education?:string;experience?:string},rawText:string)=>{
  const structured=[
    `姓名：${fields.name?.trim()||"未填写"}`,
    `核心技能：${fields.skills?.trim()||"未填写"}`,
    `相关经验：${fields.years?.trim()?`${fields.years.trim()}年`:"未填写"}`,
    `学历：${fields.education?.trim()||"未填写"}`,
    `项目/工作经历：${fields.experience?.trim()||"未填写"}`,
  ].join("\n");
  const raw=rawText.trim();
  return raw?`${structured}\n\n原始简历：\n${raw}`:structured;
};

const preprocessResumeImage=async(file:File)=>{
  const bitmap=await createImageBitmap(file);
  const scan=document.createElement("canvas");
  scan.width=bitmap.width;
  scan.height=bitmap.height;
  const scanContext=scan.getContext("2d",{willReadFrequently:true});
  if(!scanContext){bitmap.close();return file}
  scanContext.drawImage(bitmap,0,0);
  const pixels=scanContext.getImageData(0,0,scan.width,scan.height).data;
  let minX=scan.width,minY=scan.height,maxX=0,maxY=0;
  const step=Math.max(2,Math.round(Math.min(scan.width,scan.height)/900));
  for(let y=0;y<scan.height;y+=step){
    for(let x=0;x<scan.width;x+=step){
      const offset=(y*scan.width+x)*4;
      if((pixels[offset]+pixels[offset+1]+pixels[offset+2])/3<242){
        minX=Math.min(minX,x);minY=Math.min(minY,y);maxX=Math.max(maxX,x);maxY=Math.max(maxY,y);
      }
    }
  }
  if(maxX<=minX||maxY<=minY){bitmap.close();return file}
  const padding=Math.max(24,Math.round(scan.width*.02));
  minX=Math.max(0,minX-padding);minY=Math.max(0,minY-padding);
  maxX=Math.min(scan.width,maxX+padding);maxY=Math.min(scan.height,maxY+padding);
  const cropWidth=maxX-minX,cropHeight=maxY-minY;
  const scale=Math.min(2,1800/cropWidth);
  const output=document.createElement("canvas");
  output.width=Math.max(1,Math.round(cropWidth*scale));
  output.height=Math.max(1,Math.round(cropHeight*scale));
  const context=output.getContext("2d");
  if(!context){bitmap.close();return file}
  context.filter="grayscale(1) contrast(1.3)";
  context.drawImage(bitmap,minX,minY,cropWidth,cropHeight,0,0,output.width,output.height);
  bitmap.close();
  return await new Promise<Blob>(resolve=>output.toBlob(blob=>resolve(blob||file),"image/png",1));
};

const preprocessResumeHeaderImage=async(file:File)=>{
  const bitmap=await createImageBitmap(file);
  const sourceX=Math.round(bitmap.width*.22);
  const sourceY=Math.round(bitmap.height*.1);
  const sourceWidth=Math.max(1,Math.round(bitmap.width*.56));
  const sourceHeight=Math.max(1,Math.round(bitmap.height*.21));
  const scale=Math.min(4,1600/sourceWidth);
  const output=document.createElement("canvas");
  output.width=Math.max(1,Math.round(sourceWidth*scale));
  output.height=Math.max(1,Math.round(sourceHeight*scale));
  const context=output.getContext("2d");
  if(!context){bitmap.close();return file}
  context.filter="grayscale(1) contrast(1.55)";
  context.drawImage(bitmap,sourceX,sourceY,sourceWidth,sourceHeight,0,0,output.width,output.height);
  bitmap.close();
  return await new Promise<Blob>(resolve=>output.toBlob(blob=>resolve(blob||file),"image/png",1));
};

const preprocessResumeNameImage=async(file:File)=>{
  const bitmap=await createImageBitmap(file);
  const sourceX=Math.round(bitmap.width*.375);
  const sourceY=Math.round(bitmap.height*.168);
  const sourceWidth=Math.max(1,Math.round(bitmap.width*.2));
  const sourceHeight=Math.max(1,Math.round(bitmap.height*.062));
  const scale=Math.min(5,1200/sourceWidth);
  const output=document.createElement("canvas");
  output.width=Math.max(1,Math.round(sourceWidth*scale));
  output.height=Math.max(1,Math.round(sourceHeight*scale));
  const context=output.getContext("2d");
  if(!context){bitmap.close();return file}
  context.imageSmoothingEnabled=true;
  context.imageSmoothingQuality="high";
  context.drawImage(bitmap,sourceX,sourceY,sourceWidth,sourceHeight,0,0,output.width,output.height);
  bitmap.close();
  return await new Promise<Blob>(resolve=>output.toBlob(blob=>resolve(blob||file),"image/png",1));
};

async function withTimeout<T>(promise:Promise<T>,milliseconds:number,message:string){
  let timer:number|undefined;
  try{
    return await Promise.race([
      promise,
      new Promise<T>((_,reject)=>{timer=window.setTimeout(()=>reject(new Error(message)),milliseconds)}),
    ]);
  }finally{
    if(timer!==undefined)window.clearTimeout(timer);
  }
}

const recognizeResumeImage=async(file:File,onProgress:(progress:number)=>void)=>{
  const {createWorker,PSM}=await import("tesseract.js");
  const worker=await withTimeout(
    createWorker(["chi_sim","eng"],1,{
      langPath:"/tessdata",
      gzip:true,
      logger:message=>{
        if(message.status==="loading language traineddata")onProgress(Math.round((message.progress||0)*12));
        if(message.status==="recognizing text")onProgress(12+Math.round((message.progress||0)*43));
      },
    }),
    20000,
    "本地识别引擎加载超时，请重试",
  );
  try{
    const nameWorker=await withTimeout(
      createWorker("chi_sim",1,{langPath:"/tessdata",gzip:true}),
      15000,
      "中文姓名识别引擎加载超时",
    );
    let nameLine;
    try{
      await nameWorker.setParameters({preserve_interword_spaces:"1",tessedit_pageseg_mode:PSM.SINGLE_LINE});
      nameLine=await withTimeout(nameWorker.recognize(await preprocessResumeNameImage(file)),12000,"简历姓名识别超时");
    }finally{
      await nameWorker.terminate();
    }
    onProgress(28);
    await worker.setParameters({preserve_interword_spaces:"1",tessedit_pageseg_mode:PSM.SPARSE_TEXT});
    const header=await withTimeout(worker.recognize(await preprocessResumeHeaderImage(file)),18000,"简历页眉识别超时");
    onProgress(56);
    await worker.setParameters({preserve_interword_spaces:"1",tessedit_pageseg_mode:PSM.AUTO});
    const full=await withTimeout(worker.recognize(await preprocessResumeImage(file)),35000,"简历正文识别超时");
    const nameText=compactCjkResumeText(nameLine.data.text||"");
    const headerText=compactCjkResumeText(header.data.text||"");
    const fullText=compactCjkResumeText(full.data.text||"");
    onProgress(100);
    return compactCjkResumeText([nameText,headerText,fullText].filter(Boolean).join("\n"));
  }finally{
    await worker.terminate();
  }
};

type ResumeParseApiResult={
  text:string;
  parser?:string;
  pageCount?:number;
  ocrApplied?:boolean;
  ocrPages?:number[];
  layout?:string;
  pages?:Array<{page:number;source:"native_text"|"ocr";characters:number;confidence:number;layout:string}>;
  quality?:{status?:"ok"|"needs_review"|"failed";score?:number;warnings?:string[]};
};

type ResumeExtractionApiResult=ReturnType<typeof inferResumeFieldsClient>&{
  fieldEvidence?:ResumeFieldEvidence[];
  evidenceCoverage?:ResumeEvidenceAudit["coverage"];
};

const parseResumeUpload=async(file:File,onProgress:(progress:number)=>void):Promise<ResumeParseApiResult>=>{
  const isImage=file.type.startsWith("image/")||/\.(png|jpe?g|webp|bmp|tiff?)$/i.test(file.name);
  onProgress(8);
  try{
    const form=new FormData();form.append("resume",file);
    const response=await authFetch("/api/resumes/parse",{method:"POST",body:form});
    const data=await response.json();
    if(!response.ok)throw new Error(data.error||"简历解析失败");
    onProgress(100);
    return data as ResumeParseApiResult;
  }catch(error){
    if(!isImage)throw error;
    const text=await recognizeResumeImage(file,onProgress);
    if(!text)throw new Error("未能从图片中识别到文字，请上传更清晰的文件");
    return {text,parser:"browser_tesseract_fallback",ocrApplied:true,ocrPages:[1],layout:"unknown",quality:{status:"needs_review",warnings:["server_ocr_fallback"]}};
  }
};

const inferResumeFieldsClient=(text:string)=>{
  const compact=compactCjkResumeText(text);
  const lines=compact.split(/\r?\n/).map(line=>line.trim()).filter(Boolean);
  const surnames="李王张刘陈杨赵黄周吴徐孙马胡朱郭何罗高林郑梁谢唐许冯宋韩邓彭曹曾田萧潘袁蔡蒋余于杜叶程魏苏吕丁任卢姚钟姜崔谭陆范汪廖石金韦贾夏付方白邹孟熊秦邱江尹薛闫段雷侯龙史陶黎贺顾毛郝龚邵万钱严覃武戴莫孔沈董傅康乔文聂柳申向温樊安殷邢欧颜庄岳齐辛翟鲁褚阮童";
  const nameBlacklist=/简历|个人|电话|手机|邮箱|学校|大学|公司|岗位|职位|专业|学历|工程师|经理|主管|总监|专员|开发|前端|后端|算法|测试|运维|产品|设计|运营|技术|项目|经验|教育|工作/;
  const name=lines.map(line=>line.replace(/[^\u4e00-\u9fff]/g,"")).find(line=>/^[一-鿿]{2,4}$/.test(line)&&surnames.includes(line[0])&&!nameBlacklist.test(line))||"";
  const intentTitle=(compact.match(new RegExp(`${JOB_INTENT_LABEL_PATTERN.source}[：:\\s]*([^\\n]{2,40})`,"i"))||[])[1]||"";
  const desiredJobTitle=normalizeJobTitle((intentTitle.replace(/[，,。；;|｜].*$/,"").trim()||(compact.match(JOB_TITLE_CAPTURE_PATTERN)||[])[1]||""));
  const skillKeywords=["Java","Python","Go","Golang","JavaScript","TypeScript","React","Vue","Angular","Node.js","Spring Boot","Spring","FastAPI","Kubernetes","Docker","MySQL","PostgreSQL","Redis","Kafka","Elasticsearch","微服务","分布式","机器学习","深度学习","NLP","LLM","RAG","PyTorch","TensorFlow","SQL","Linux","Git","HTML","CSS","性能优化"];
  const skills=skillKeywords.filter(skill=>compact.toLowerCase().includes(skill.toLowerCase())).slice(0,8);
  const yearsMatch=compact.match(/([一二三四五六七八九十\d]+)\s*年(?:以上|左右)?\s*(?:前端|后端|开发|工作|项目|经验)/);
  const chineseYears:Record<string,string>={一:"1",二:"2",两:"2",三:"3",四:"4",五:"5",六:"6",七:"7",八:"8",九:"9",十:"10"};
  const normalizedYears=yearsMatch?.[1]?chineseYears[yearsMatch[1]]||yearsMatch[1]:"0";
  const education=/博士/.test(compact)?"博士":/硕士|研究生/.test(compact)?"硕士":/专科|大专/.test(compact)?"专科":/高中|中专/.test(compact)?"高中及以下":"本科";
  const experience=(compact.match(/(?:项目经历|工作经历|项目经验)[：:\s]*([\s\S]{0,400}?)(?:\n\s*(?:教育背景|教育经历|自我评价|技能|$))/)||[])[1]?.trim()||"";
  return {name,skills,years:normalizedYears,education,experience,desiredJobTitle,matchedJobs:[],source:"browser-fallback"};
};

const matchJobOption=(title:string, options:Job[])=>{
  const normalized=normalizeJobTitle(title);
  if(!normalized)return undefined;
  const resolvedId=resolveRoleTemplateId("", normalized);
  return options.find(option=>option.id===resolvedId)
    || options.find(option=>normalizeJobTitle(option.name)===normalized)
    || options.find(option=>normalizeJobTitle(option.name).includes(normalized)||normalized.includes(normalizeJobTitle(option.name)));
};

const resolveEvaluateJob=(resumeText:string, cardJobTitle:string, options:Job[], fallback:Job)=>{
  const matched=options.find(item=>item.name===cardJobTitle)||fallback;
  const requestedScore=evaluateRequiredSkillCoverage(roleRequirementsFor(matched.id, matched.name), resumeText).score;
  const inferredTitle=normalizeJobTitle(inferResumeFieldsClient(resumeText).desiredJobTitle||"");
  const inferred=inferredTitle?matchJobOption(inferredTitle, options):undefined;
  if(!inferred||inferred.id===matched.id){
    return {job:matched, rematched:false, requestedScore, inferredScore:requestedScore, inferredTitle};
  }
  const inferredScore=evaluateRequiredSkillCoverage(roleRequirementsFor(inferred.id, inferred.name), resumeText).score;
  if((requestedScore===0 || String(matched.id).startsWith("custom-")) && inferredScore>requestedScore){
    return {job:inferred, rematched:true, requestedScore, inferredScore, inferredTitle};
  }
  return {job:matched, rematched:false, requestedScore, inferredScore, inferredTitle};
};

const jobs:Job[]=[
  {id:"backend",name:"高级后端工程师"},{id:"java",name:"Java 开发工程师"},{id:"golang",name:"Go 后端工程师"},{id:"devops",name:"DevOps / SRE 工程师"},
  {id:"ai",name:"AI 算法工程师"},{id:"data-engineer",name:"数据工程师"},{id:"data-analyst",name:"数据分析师"},{id:"nlp",name:"NLP 算法工程师"},{id:"cv",name:"计算机视觉工程师"},
  {id:"frontend",name:"资深前端工程师"},{id:"fe-junior",name:"前端开发工程师"},{id:"mobile",name:"移动端开发工程师"},
  {id:"product",name:"高级产品经理"},{id:"pm-junior",name:"初级产品经理"},{id:"designer",name:"UI/UX 设计师"},
  {id:"qa",name:"测试工程师"},{id:"security",name:"信息安全工程师"},
  {id:"tech-manager",name:"技术经理 / 技术总监"},{id:"presales",name:"售前解决方案架构师"},{id:"intern",name:"技术实习生"},
];
const nav:Array<{label:string;key:PageKey|"matching"}>=[
  {label:"主页",key:"overview"},{label:"岗位管理",key:"jobs"},{label:"人岗匹配",key:"matching"},
  {label:"岗位能力图谱",key:"capability"},{label:"评估结果",key:"unified"},{label:"面试管理",key:"interviews"},{label:"特别关注",key:"favorites"},{label:"招聘趋势",key:"evolution"},
  {label:"人才培养",key:"development"},
];
export default function App(){
  const [jobOptions,setJobOptions]=useState(jobs);
  const getInitialPage=():PageKey|"matching"=>{const stored=sessionStorage.getItem("talentmatch-activePage");if(stored==="competition"){sessionStorage.setItem("talentmatch-activePage","jobs");return"jobs"}if(stored==="graph"){sessionStorage.setItem("talentmatch-activePage","matching");sessionStorage.setItem("talentmatch-matchingTab","graph");return"matching"}const valid=["overview","jobs","matching","capability","unified","interviews","favorites","evolution","development"];if(stored&&valid.includes(stored)){const isProtected=stored!=="overview"&&stored!=="evolution";if(isProtected&&!isLoggedIn()){sessionStorage.removeItem("talentmatch-activePage");return"overview"}return stored as PageKey|"matching"}return "overview";};
  const [activePage,setActivePage]=useState<PageKey|"matching">(getInitialPage);
  const [matchingTab,setMatchingTab]=useState<"match"|"graph">(()=>{const stored=sessionStorage.getItem("talentmatch-matchingTab");return stored==="graph"?"graph":"match";});
  /* ── Job management sub-section ── */
  type JobSection="jobs"|"discovery"|"evolution";
  const [activeJobSection,setActiveJobSection]=useState<JobSection>(()=>{const s=sessionStorage.getItem("talentmatch-job-section");if(s==="evidence"){sessionStorage.setItem("talentmatch-job-section","evolution");return"evolution"}return s==="discovery"||s==="evolution"?s:"jobs"});
  const [jobsMenuOpen,setJobsMenuOpen]=useState(false);
  const jobsMenuRef=useRef<HTMLDivElement>(null);
  const jobsMenuBtnRef=useRef<HTMLButtonElement>(null);
  const jobsMenuCloseTimer=useRef<ReturnType<typeof setTimeout>|null>(null);
  const openJobsMenu=()=>{if(jobsMenuCloseTimer.current){clearTimeout(jobsMenuCloseTimer.current);jobsMenuCloseTimer.current=null}setJobsMenuOpen(true)};
  const scheduleCloseJobsMenu=()=>{if(jobsMenuCloseTimer.current)clearTimeout(jobsMenuCloseTimer.current);jobsMenuCloseTimer.current=setTimeout(()=>setJobsMenuOpen(false),180)};
  const closeJobsMenuNow=()=>{if(jobsMenuCloseTimer.current){clearTimeout(jobsMenuCloseTimer.current);jobsMenuCloseTimer.current=null}setJobsMenuOpen(false)};
  const navigateJobSection=(section:JobSection)=>{setActiveJobSection(section);setActivePage("jobs");sessionStorage.setItem("talentmatch-activePage","jobs");sessionStorage.setItem("talentmatch-job-section",section);closeJobsMenuNow()};
  /* ── Position fixed dropdown menu near the trigger button ── */
  useEffect(()=>{if(!jobsMenuOpen)return;const update=()=>{const btn=jobsMenuBtnRef.current;if(!btn)return;const menu=jobsMenuRef.current?.querySelector('.nav-dropdown__menu') as HTMLElement|null;if(!menu)return;const r=btn.getBoundingClientRect();menu.style.setProperty('--drop-top',`${r.bottom+4}px`);menu.style.setProperty('--drop-left',`${r.left+r.width/2}px`)};update();const nav=jobsMenuRef.current?.closest('nav');window.addEventListener('resize',update);window.addEventListener('scroll',update,{passive:true});nav?.addEventListener('scroll',update,{passive:true});return()=>{window.removeEventListener('resize',update);window.removeEventListener('scroll',update);nav?.removeEventListener('scroll',update)}},[jobsMenuOpen]);
  const handleNavigate=(page:PageKey|"matching")=>{
    if(page==="graph"){setActivePage("matching");setMatchingTab("graph");sessionStorage.setItem("talentmatch-activePage","matching");sessionStorage.setItem("talentmatch-matchingTab","graph")}else{setActivePage(page);sessionStorage.setItem("talentmatch-activePage",page)}};
  /* ── Matching sub-menu — dropdown like jobs ── */
  type MatchingTab="match"|"graph";
  const matchingSections:{key:MatchingTab;label:string}[]=[{key:"match",label:"人岗评估"},{key:"graph",label:"人才能力图谱"}];
  const [matchingMenuOpen,setMatchingMenuOpen]=useState(false);
  const matchingMenuRef=useRef<HTMLDivElement>(null);
  const matchingMenuBtnRef=useRef<HTMLButtonElement>(null);
  const matchingMenuCloseTimer=useRef<ReturnType<typeof setTimeout>|null>(null);
  const openMatchingMenu=()=>{if(matchingMenuCloseTimer.current){clearTimeout(matchingMenuCloseTimer.current);matchingMenuCloseTimer.current=null}setMatchingMenuOpen(true)};
  const scheduleCloseMatchingMenu=()=>{if(matchingMenuCloseTimer.current)clearTimeout(matchingMenuCloseTimer.current);matchingMenuCloseTimer.current=setTimeout(()=>setMatchingMenuOpen(false),180)};
  const closeMatchingMenuNow=()=>{if(matchingMenuCloseTimer.current){clearTimeout(matchingMenuCloseTimer.current);matchingMenuCloseTimer.current=null}setMatchingMenuOpen(false)};
  const navigateMatchingTab=(tab:MatchingTab)=>{setMatchingTab(tab);setActivePage("matching");sessionStorage.setItem("talentmatch-activePage","matching");sessionStorage.setItem("talentmatch-matchingTab",tab);closeMatchingMenuNow()};
  useEffect(()=>{if(!matchingMenuOpen)return;const update=()=>{const btn=matchingMenuBtnRef.current;if(!btn)return;const menu=matchingMenuRef.current?.querySelector('.nav-dropdown__menu') as HTMLElement|null;if(!menu)return;const r=btn.getBoundingClientRect();menu.style.setProperty('--drop-top',`${r.bottom+4}px`);menu.style.setProperty('--drop-left',`${r.left+r.width/2}px`)};update();const navEl=matchingMenuRef.current?.closest('nav');window.addEventListener('resize',update);window.addEventListener('scroll',update,{passive:true});navEl?.addEventListener('scroll',update,{passive:true});return()=>{window.removeEventListener('resize',update);window.removeEventListener('scroll',update);navEl?.removeEventListener('scroll',update)}},[matchingMenuOpen]);
  const isMatchingActive=activePage==="matching";
  /* ── Interview management sub-menu — same dropdown pattern ── */
  type InterviewBranch="workspace"|"schedule"|"pipeline"|"records"|"settings";
  const interviewSections:{key:InterviewBranch;label:string}[]=[
    {key:"workspace",label:"工作台"},
    {key:"schedule",label:"排期中心"},
    {key:"pipeline",label:"流程看板"},
    {key:"records",label:"面试记录"},
    {key:"settings",label:"面试设置"},
  ];
  const [interviewBranch,setInterviewBranch]=useState<InterviewBranch>(()=>{
    const saved=sessionStorage.getItem("talentmatch-interview-branch");
    return ["workspace","schedule","pipeline","records","settings"].includes(saved||"")?saved as InterviewBranch:"workspace";
  });
  const [interviewMenuOpen,setInterviewMenuOpen]=useState(false);
  const interviewMenuRef=useRef<HTMLDivElement>(null);
  const interviewMenuBtnRef=useRef<HTMLButtonElement>(null);
  const interviewMenuCloseTimer=useRef<ReturnType<typeof setTimeout>|null>(null);
  const openInterviewMenu=()=>{if(interviewMenuCloseTimer.current){clearTimeout(interviewMenuCloseTimer.current);interviewMenuCloseTimer.current=null}setInterviewMenuOpen(true)};
  const scheduleCloseInterviewMenu=()=>{if(interviewMenuCloseTimer.current)clearTimeout(interviewMenuCloseTimer.current);interviewMenuCloseTimer.current=setTimeout(()=>setInterviewMenuOpen(false),180)};
  const closeInterviewMenuNow=()=>{if(interviewMenuCloseTimer.current){clearTimeout(interviewMenuCloseTimer.current);interviewMenuCloseTimer.current=null}setInterviewMenuOpen(false)};
  const navigateInterviewBranch=(branch:InterviewBranch)=>{
    setInterviewBranch(branch);
    setActivePage("interviews");
    sessionStorage.setItem("talentmatch-activePage","interviews");
    sessionStorage.setItem("talentmatch-interview-branch",branch);
    closeInterviewMenuNow();
  };
  const isInterviewActive=activePage==="interviews";
  useEffect(()=>{if(!interviewMenuOpen)return;const update=()=>{const btn=interviewMenuBtnRef.current;if(!btn)return;const menu=interviewMenuRef.current?.querySelector('.nav-dropdown__menu') as HTMLElement|null;if(!menu)return;const r=btn.getBoundingClientRect();menu.style.setProperty('--drop-top',`${r.bottom+4}px`);menu.style.setProperty('--drop-left',`${r.left+r.width/2}px`)};update();const navEl=interviewMenuRef.current?.closest('nav');window.addEventListener('resize',update);window.addEventListener('scroll',update,{passive:true});navEl?.addEventListener('scroll',update,{passive:true});return()=>{window.removeEventListener('resize',update);window.removeEventListener('scroll',update);navEl?.removeEventListener('scroll',update)}},[interviewMenuOpen]);
  useEffect(()=>{const onKey=(e:KeyboardEvent)=>{if(e.key==="Escape"){closeMatchingMenuNow();closeJobsMenuNow();closeInterviewMenuNow()}};const onClick=(e:MouseEvent)=>{if(matchingMenuRef.current&&!matchingMenuRef.current.contains(e.target as Node))closeMatchingMenuNow();if(jobsMenuRef.current&&!jobsMenuRef.current.contains(e.target as Node))closeJobsMenuNow();if(interviewMenuRef.current&&!interviewMenuRef.current.contains(e.target as Node))closeInterviewMenuNow()};document.addEventListener("keydown",onKey);document.addEventListener("mousedown",onClick);return ()=>{document.removeEventListener("keydown",onKey);document.removeEventListener("mousedown",onClick)}},[]);
  const [job,setJob]=useState(jobs[0]); const [jobText,setJobText]=useState(jobs[0].name);const [open,setOpen]=useState(false); const [resume,setResume]=useState(""); const [fileName,setFileName]=useState("");
  const [resumeParseAudit,setResumeParseAudit]=useState<CardData["parseAudit"]>(undefined);
  const [loading,setLoading]=useState(false); const [parsing,setParsing]=useState(false); const [ocrProgress,setOcrProgress]=useState(0); const [toast,setToast]=useState(""); const [graphCandidateName,setGraphCandidateName]=useState("");
  const [assessment,setAssessment]=useState<Assessment|null>(null); const [candidate,setCandidate]=useState<Candidate>({name:"",phone:"",email:""}); const [candidateOpen,setCandidateOpen]=useState(false);
  const [profile,setProfile]=useState({skills:"",years:"",education:"本科",fresh:"否",experience:""});
  /* ── Auth state ── */
  const [authUser, setAuthUser] = useState<AuthUser | null>(getSavedUser);
  const [loginModalOpen, setLoginModalOpen] = useState(false);
  const [loginRedirectTarget, setLoginRedirectTarget] = useState<PageKey|"matching"|null>(null);
  const loginRedirectTargetRef=useRef<PageKey|"matching"|null>(null);
  const workspaceScope=authUser?.id?`u${authUser.id}`:"guest";
  const whiteboardKey=`talentmatch-whiteboard:${workspaceScope}`;
  const STORAGE_KEY_CARDS=`talentmatch-candidate-cards:${workspaceScope}`;
  const STORAGE_KEY_COUNTER=`talentmatch-card-counter:${workspaceScope}`;
  const STORAGE_KEY_PANEL=`talentmatch-result-panel:${workspaceScope}`;
  const migrateLegacyWorkspaceKey=(legacyKey:string,scopedKey:string)=>{
    try{
      if(localStorage.getItem(scopedKey)!==null)return;
      const legacyValue=localStorage.getItem(legacyKey);
      if(legacyValue===null)return;
      localStorage.setItem(scopedKey,legacyValue);
      localStorage.removeItem(legacyKey);
    }catch{}
  };
  const prepareWorkspaceStorage=()=>{
    migrateLegacyWorkspaceKey("talentmatch-whiteboard",whiteboardKey);
    migrateLegacyWorkspaceKey("talentmatch-candidate-cards",STORAGE_KEY_CARDS);
    migrateLegacyWorkspaceKey("talentmatch-card-counter",STORAGE_KEY_COUNTER);
    migrateLegacyWorkspaceKey("talentmatch-result-panel",STORAGE_KEY_PANEL);
  };
  const [notices,setNotices]=useState<Notice[]>([]);const [noticeOpen,setNoticeOpen]=useState(false);const [unread,setUnread]=useState(0);
  const [userMenuOpen,setUserMenuOpen]=useState(false);
  const [headerHidden,setHeaderHidden]=useState(false);
  const lastScrollYRef=useRef(0);
  const headerPinned=noticeOpen||jobsMenuOpen||matchingMenuOpen||interviewMenuOpen||userMenuOpen||loginModalOpen;
  useEffect(()=>{
    if(headerPinned){
      setHeaderHidden(false);
      return;
    }
    let ticking=false;
    const sync=()=>{
      const y=window.scrollY||document.documentElement.scrollTop||0;
      const delta=y-lastScrollYRef.current;
      lastScrollYRef.current=y;
      if(y<80){
        setHeaderHidden(false);
        return;
      }
      if(delta>6)setHeaderHidden(true);
      else if(delta<-6)setHeaderHidden(false);
    };
    const onScroll=()=>{
      if(ticking)return;
      ticking=true;
      window.requestAnimationFrame(()=>{
        sync();
        ticking=false;
      });
    };
    lastScrollYRef.current=window.scrollY||document.documentElement.scrollTop||0;
    window.addEventListener("scroll",onScroll,{passive:true});
    return()=>window.removeEventListener("scroll",onScroll);
  },[headerPinned]);
  const userMenuRef=useRef<HTMLDivElement>(null);
  /* ── Workspace zoom (match canvas) ── */
  const [workspaceZoom,setWorkspaceZoom]=useState(1);
  const workspaceRef=useRef<HTMLDivElement>(null);
  const [workspaceSize,setWorkspaceSize]=useState({width:800,height:600});
  /* ── Whiteboard state ── */
  const [whiteboardData,setWhiteboardData]=useState<{drawing:string;texts:any[]}|null>(()=>{
    prepareWorkspaceStorage();
    try { const raw=localStorage.getItem(whiteboardKey); return raw?JSON.parse(raw):{drawing:"",texts:[]}; }
    catch { return {drawing:"",texts:[]}; }
  });
  const saveWhiteboard=useCallback((data:{drawing:string;texts:any[]})=>{
    setWhiteboardData(data);
    try { localStorage.setItem(whiteboardKey,JSON.stringify(data)); } catch {}
  },[whiteboardKey]);
  /* ── Whiteboard drawing controls ── */
  const [boardMode,setBoardMode]=useState<BoardMode>("select");
  const [penColor,setPenColor]=useState("#075ecc");
  const [penSize,setPenSize]=useState(4);
  const [editingId,setEditingId]=useState<string|null>(null);
  const [editText,setEditText]=useState("");
  const [clearMenuOpen,setClearMenuOpen]=useState(false);
  const clearMenuRef=useRef<HTMLDivElement>(null);
  const handleAddText=useCallback((x:number,y:number,color:string)=>{
    const id=crypto.randomUUID();
    const newText:WhiteboardText={id,x,y,text:"",color,fontSize:16};
    const next={drawing:whiteboardData?.drawing||"",texts:[...(whiteboardData?.texts||[]),newText]};
    saveWhiteboard(next);
    setEditingId(id);
    setEditText("");
  },[whiteboardData,saveWhiteboard]);
  const handleCommitText=useCallback((id:string)=>{
    const value=editText.trim();
    const currentTexts=whiteboardData?.texts||[];
    const nextTexts=value
      ? currentTexts.map(t=>t.id===id?{...t,text:value}:t)
      : currentTexts.filter(t=>t.id!==id);
    saveWhiteboard({drawing:whiteboardData?.drawing||"",texts:nextTexts});
    setEditingId(null);
    setEditText("");
    setBoardMode("select");
  },[editText,whiteboardData,saveWhiteboard]);
  const handleRequestEdit=useCallback((id:string,currentText:string)=>{
    setEditingId(id);
    setEditText(currentText);
  },[]);
  const handleClearAll=useCallback(()=>{
    saveWhiteboard({drawing:"",texts:[]});
    setEditingId(null);
    setEditText("");
    setBoardMode("select");
  },[saveWhiteboard]);
  /* ── Clear actions (floating button bottom-right) ── */
  const handleClearDrawing=useCallback(()=>{
    saveWhiteboard({drawing:"",texts:whiteboardData?.texts||[]});
    setBoardMode("select");
  },[saveWhiteboard,whiteboardData?.texts]);
  const handleClearEverything=useCallback(()=>{
    saveWhiteboard({drawing:"",texts:[]});
    setCandidateCards([]);
    setLinkedCardId(null);
    setEditingId(null);
    setEditText("");
    setBoardMode("select");
  },[saveWhiteboard]);
  /* ── Per-candidate result panels + link focus ── */
  const [linkedCardId,setLinkedCardId]=useState<string|null>(null);
  const [linkGeometry,setLinkGeometry]=useState<{d:string;start:{x:number;y:number};end:{x:number;y:number}}|null>(null);
  const [jobPickerOpen,setJobPickerOpen]=useState(false);
  const [optimalJobId,setOptimalJobId]=useState<string|null>(null);
  const [libraryOpen,setLibraryOpen]=useState(false);
  const jobPickerRef=useRef<HTMLDivElement>(null);
  /* ── Canvas multi-candidate state ── */
  const loadCardsFromStorage = (): CardData[] => {
    try {
      const raw = localStorage.getItem(STORAGE_KEY_CARDS);
      const parsed=raw?JSON.parse(raw):[];
      if(!Array.isArray(parsed))return [];
      const base=parsed as CardData[];
      return base.map((card)=>hydrateCard(card,base));
    } catch { return []; }
  };
  const [candidateCards, setCandidateCardsRaw] = useState<CardData[]>(loadCardsFromStorage);
  const setCandidateCards = (cardsOrUpdater: CardData[] | ((prev: CardData[]) => CardData[])) => {
    setCandidateCardsRaw(prev => {
      const next = typeof cardsOrUpdater === "function" ? (cardsOrUpdater as (prev: CardData[]) => CardData[])(prev) : cardsOrUpdater;
      try { localStorage.setItem(STORAGE_KEY_CARDS, JSON.stringify(next)); } catch {}
      return next;
    });
  };
  const [cardCounter,setCardCounterRaw]=useState<number>(()=>{
    try { const v = localStorage.getItem(STORAGE_KEY_COUNTER); return v ? parseInt(v)||0 : 0; } catch { return 0; }
  });
  const setCardCounter = (v: number | ((p: number) => number)) => {
    setCardCounterRaw(prev => {
      const next = typeof v === "function" ? (v as (p: number) => number)(prev) : v;
      try { localStorage.setItem(STORAGE_KEY_COUNTER, String(next)); } catch {}
      return next;
    });
  };
  const activateResultLink = useCallback((id: string) => {
    const target=candidateCards.find(item=>item.id===id);
    if(!target)return;
    // Allow selecting optimal talent even before 智能评估 (no result panel yet).
    setLinkedCardId(id);
  }, [candidateCards]);
  const updateResultPanel = useCallback((id: string, patch: Partial<ResultPanelState>) => {
    setCandidateCards(prev => prev.map(card => {
      if(card.id!==id||!card.resultPanel)return card;
      return { ...card, resultPanel: { ...card.resultPanel, ...patch } };
    }));
  }, []);
  useEffect(()=>{
    prepareWorkspaceStorage();
    try{
      const raw=localStorage.getItem(whiteboardKey);
      setWhiteboardData(raw?JSON.parse(raw):{drawing:"",texts:[]});
    }catch{
      setWhiteboardData({drawing:"",texts:[]});
    }
    const cards=loadCardsFromStorage();
    setCandidateCardsRaw(cards);
    try{
      const raw=localStorage.getItem(STORAGE_KEY_COUNTER);
      setCardCounterRaw(raw?parseInt(raw)||0:0);
    }catch{
      setCardCounterRaw(0);
    }
    const linked=cards.find(card=>card.result&&card.resultPanel)?.id||null;
    setLinkedCardId(linked);
    setEditingId(null);
    setEditText("");
    setClearMenuOpen(false);
    setJobPickerOpen(false);
    setLibraryOpen(false);
    // Workspace keys are derived entirely from this scope.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  },[workspaceScope]);
  useEffect(()=>{
    if(!clearMenuOpen)return;
    const close=()=>setClearMenuOpen(false);
    const onKey=(event:KeyboardEvent)=>{if(event.key==="Escape")close()};
    const onClick=(event:MouseEvent)=>{
      if(clearMenuRef.current&&!clearMenuRef.current.contains(event.target as Node))close();
    };
    document.addEventListener("keydown",onKey);
    document.addEventListener("mousedown",onClick);
    return()=>{
      document.removeEventListener("keydown",onKey);
      document.removeEventListener("mousedown",onClick);
    };
  },[clearMenuOpen]);
  useEffect(()=>{
    if(!jobPickerOpen)return;
    const onKey=(event:KeyboardEvent)=>{if(event.key==="Escape")setJobPickerOpen(false)};
    const onClick=(event:MouseEvent)=>{
      if(jobPickerRef.current&&!jobPickerRef.current.contains(event.target as Node))setJobPickerOpen(false);
    };
    document.addEventListener("keydown",onKey);
    document.addEventListener("mousedown",onClick);
    return()=>{
      document.removeEventListener("keydown",onKey);
      document.removeEventListener("mousedown",onClick);
    };
  },[jobPickerOpen]);
  const fileRef=useRef<HTMLInputElement>(null);
  const dropzoneRef=useRef<HTMLButtonElement>(null);
  const fabFileRef=useRef<HTMLInputElement>(null);
  const [fabUploading,setFabUploading]=useState(false);
  const [fabProgress,setFabProgress]=useState(0);
  const fabLiveRef=useRef(false);
  const fabDoneRef=useRef(false);
  const fabStartedAtRef=useRef(0);
  const fabDisplayRef=useRef(0);
  const fabRafRef=useRef(0);
  const fabHoldAtRef=useRef(0);
  useEffect(()=>()=>{
    fabLiveRef.current=false;
    if(fabRafRef.current) cancelAnimationFrame(fabRafRef.current);
  },[]);
  const [existingCandidates,setExistingCandidates]=useState<ExistingCandidate[]>([]);
  const [existingCandidateId,setExistingCandidateId]=useState("");
  const [libraryAvatarUploading,setLibraryAvatarUploading]=useState(false);
  const libraryCandidates=useMemo(
    ()=>existingCandidates.filter(item=>Boolean(item.id)),
    [existingCandidates]
  );
  const selectedExistingCandidate=libraryCandidates.find(item=>item.id===existingCandidateId)||existingCandidates.find(item=>item.id===existingCandidateId);
  const uploadLibraryAvatar=async(dataUrl:string)=>{
    if(!selectedExistingCandidate)return;
    setLibraryAvatarUploading(true);
    try{
      const response=await authFetch(`/api/hr/candidates/${selectedExistingCandidate.id}`,{
        method:"PATCH",
        headers:{"Content-Type":"application/json"},
        body:JSON.stringify({avatar:dataUrl}),
      });
      const updated=await response.json();
      if(!response.ok)throw new Error(updated.error||"头像保存失败");
      const avatar=updated.avatar||dataUrl;
      setExistingCandidates(rows=>rows.map(item=>item.id===selectedExistingCandidate.id?{...item,avatar}:item));
      setCandidateCards(rows=>rows.map(card=>card.sourceCandidateId===selectedExistingCandidate.id?{...card,avatar}:card));
      notify("候选人照片已同步到人才库与面试系统");
    }catch(error){
      notify(error instanceof Error?error.message:"头像上传失败");
      throw error;
    }finally{
      setLibraryAvatarUploading(false);
    }
  };
  const loadNotices=(markRead=false)=>authFetch("/api/notifications").then(r=>r.json()).then(data=>{setNotices(data.items||[]);setUnread(markRead?0:Number(data.unread||0))}).catch(()=>{setUnread(0)});
  useEffect(()=>{
    authFetch("/api/jobs").then(r=>r.json()).then(data=>{
      if(!Array.isArray(data.items))return;
      const nextOptions:Job[]=data.items
        .map((item:{id?:string;name?:string;title?:string;description?:string})=>({
          id:String(item.id||"").trim(),
          name:normalizeJobTitle(item.name||item.title),
          description:item.description,
        }))
        .filter((item:Job)=>Boolean(item.id&&item.name));
      if(!nextOptions.length)return;
      setJobOptions(nextOptions);
      setJob(current=>{
        const synced=nextOptions.find(item=>item.id===current.id);
        if(!synced)return current;
        return synced;
      });
    },()=>{});
    loadNotices();
  },[]);
  // Refresh existing candidates list every time user navigates to matching tab
  useEffect(()=>{
    setExistingCandidates([]);
    setExistingCandidateId("");
    if(!authUser||activePage!=="matching"||matchingTab!=="match")return;
    authFetch("/api/hr/state")
      .then(r=>r.json())
      .then(data=>{
        const rows=Array.isArray(data.candidates)?data.candidates:[];
        // #region agent log
        const archived=rows.filter((item:ExistingCandidate)=>String(item.stage||"").includes("归档"));
        fetch("http://127.0.0.1:7548/ingest/0f81154d-2635-4ba1-9239-2cb0d67fe146",{method:"POST",headers:{"Content-Type":"application/json","X-Debug-Session-Id":"ac4de3"},body:JSON.stringify({sessionId:"ac4de3",runId:"post-fix",hypothesisId:"H1",location:"App.tsx:loadExisting",message:"library candidates filter",data:{total:rows.length,archived:archived.length,visible:rows.filter((item:ExistingCandidate)=>Boolean(item.id)).length,stages:rows.map((item:ExistingCandidate)=>({name:item.name,stage:item.stage||""}))},timestamp:Date.now()})}).catch(()=>{});
        // #endregion
        setExistingCandidates(rows);
        const requestedId=sessionStorage.getItem("talentmatch-matching-candidate-id")||"";
        if(requestedId&&rows.some((item:ExistingCandidate)=>item.id===requestedId)){
          setExistingCandidateId(requestedId);
        }
        sessionStorage.removeItem("talentmatch-matching-candidate-id");
      })
      .catch(()=>setExistingCandidates([]));
  },[activePage,authUser?.id,matchingTab]);

  useEffect(()=>{
    if(activePage!=="matching"||matchingTab!=="match"||!jobOptions.length)return;
    const requestedId=sessionStorage.getItem("talentmatch-matching-job-id")||"";
    const requestedTitle=sessionStorage.getItem("talentmatch-matching-job-title")||"";
    const target=jobOptions.find(item=>item.id===requestedId)
      ||jobOptions.find(item=>normalizeJobTitle(item.name)===normalizeJobTitle(requestedTitle));
    if(target){
      setJob(target);
      setJobText(target.name);
      setAssessment(null);
    }
    sessionStorage.removeItem("talentmatch-matching-job-id");
    sessionStorage.removeItem("talentmatch-matching-job-title");
  },[activePage,jobOptions,matchingTab]);

  /* Mouse tracking removed — enterprise theme does not use glow effects */
  /* ── Auth: listen for session-expired events (kicked out by another login) ── */
  useEffect(() => {
    const onExpired = () => {
      const storedTarget=sessionStorage.getItem("talentmatch-activePage") as PageKey|"matching"|null;
      const protectedTarget=storedTarget&&storedTarget!=="overview"
        ?storedTarget
        :activePage==="overview"?loginRedirectTargetRef.current:activePage;
      setAuthUser(null);
      // Clear all protected state
      setNotices([]); setUnread(0);
      setExistingCandidates([]); setExistingCandidateId("");
      setCandidateCardsRaw([]); setWhiteboardData({drawing:"",texts:[]}); setLinkedCardId(null);
      // Hide protected content, but remember exactly where the user was so a
      // successful re-login returns them to the interrupted workflow.
      if(protectedTarget){
        loginRedirectTargetRef.current=protectedTarget;
        setLoginRedirectTarget(protectedTarget);
      }
      setLoginModalOpen(true);
      setActivePage("overview");
      sessionStorage.removeItem("talentmatch-activePage");
      notify("登录状态已失效，重新登录后将返回当前页面");
    };
    const onOpenLogin = () => setLoginModalOpen(true);
    window.addEventListener("auth:session-expired", onExpired);
    window.addEventListener("auth:open-login", onOpenLogin);
    return () => {
      window.removeEventListener("auth:session-expired", onExpired);
      window.removeEventListener("auth:open-login", onOpenLogin);
    };
  }, [activePage]);
  /* ── User menu: click outside / Escape to close ── */
  useEffect(()=>{
    if(!userMenuOpen)return;
    const close=()=>setUserMenuOpen(false);
    const onKey=(e:KeyboardEvent)=>{if(e.key==="Escape")close()};
    const onClick=(e:MouseEvent)=>{
      if(userMenuRef.current&&!userMenuRef.current.contains(e.target as Node))close();
    };
    document.addEventListener("keydown",onKey);
    document.addEventListener("mousedown",onClick);
    return ()=>{document.removeEventListener("keydown",onKey);document.removeEventListener("mousedown",onClick)};
  },[userMenuOpen]);
  /* ── Workspace zoom: Ctrl+/-/0 + Ctrl+wheel on matching page ── */
  useEffect(()=>{
    const onKey=(e:KeyboardEvent)=>{
      if(activePage!=="matching"||matchingTab!=="match")return;
      if(!e.ctrlKey&&!e.metaKey)return;
      if(e.key==="="||e.key==="+"||e.code==="NumpadAdd"||(e.code==="Equal"&&e.ctrlKey)){
        e.preventDefault();
        setWorkspaceZoom(z=>Math.min(3,Math.round((z+0.1)*10)/10));
      }else if(e.key==="-"||e.code==="NumpadSubtract"||e.code==="Minus"){
        e.preventDefault();
        setWorkspaceZoom(z=>Math.max(0.3,Math.round((z-0.1)*10)/10));
      }else if(e.key==="0"||e.code==="Numpad0"||e.code==="Digit0"){
        e.preventDefault();
        setWorkspaceZoom(1);
      }
    };
    const onWheel=(e:WheelEvent)=>{
      if(activePage!=="matching"||matchingTab!=="match")return;
      if(!e.ctrlKey&&!e.metaKey)return;
      e.preventDefault();
      const delta=-Math.sign(e.deltaY)*0.05;
      setWorkspaceZoom(z=>Math.max(0.3,Math.min(3,Math.round((z+delta)*100)/100)));
    };
    document.addEventListener("keydown",onKey);
    document.addEventListener("wheel",onWheel,{passive:false});
    return ()=>{
      document.removeEventListener("keydown",onKey);
      document.removeEventListener("wheel",onWheel);
    };
  },[activePage,matchingTab]);
  /* ── Keep the logical drawing board fitted to the full visible workspace ── */
  useEffect(()=>{
    const workspace=workspaceRef.current;
    if(!workspace)return;
    const update=()=>{
      const rect=workspace.getBoundingClientRect();
      setWorkspaceSize({width:Math.max(1,rect.width),height:Math.max(1,rect.height)});
    };
    update();
    const observer=new ResizeObserver(update);
    observer.observe(workspace);
    return()=>observer.disconnect();
  },[activePage,matchingTab]);
  const notify=(message:string)=>{setToast(message);window.setTimeout(()=>setToast(""),3000)};
  const selectJob=(next:Job)=>{setJob(next);setJobText(next.name);setAssessment(null);setOpen(false)};
  const chooseFile=async(file?:File)=>{if(!file)return;setFileName(file.name);setParsing(true);setOcrProgress(0);try{
    const parsed=await parseResumeUpload(file,setOcrProgress);const text=parsed.text;
    setResumeParseAudit({parser:parsed.parser||"unknown",pageCount:parsed.pageCount||parsed.pages?.length||1,ocrApplied:Boolean(parsed.ocrApplied),ocrPages:parsed.ocrPages||[],layout:parsed.layout||"unknown",qualityStatus:parsed.quality?.status||"needs_review",qualityScore:parsed.quality?.score,warnings:parsed.quality?.warnings||[]});
    setResume(text);setAssessment(null);notify(parsed.quality?.status==="needs_review"?`已识别 ${file.name}，共 ${text.length} 字；部分内容建议人工复核`:`已识别 ${file.name}，共 ${text.length} 字`);
  }catch(error){setFileName("");setResumeParseAudit(undefined);notify(error instanceof Error?error.message:"简历识别失败")}finally{setParsing(false);setOcrProgress(0)}};
  const evaluate=async()=>{if(resume.trim().length<30){notify("请先上传简历、选择模板或输入完整候选人经历");return}setLoading(true);try{
    if(!jobText.trim()){notify("请选择或输入目标岗位");setLoading(false);return}const response=await authFetch("/api/evaluate",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({jobId:job.id,jobTitle:jobText.trim(),resumeText:resume,candidateName:candidate.name.trim()||"匿名候选人",resumeParse:fileName?resumeParseAudit:undefined})});const data=await response.json();if(!response.ok)throw new Error(data.error||"智能评估失败");
    setAssessment({score:data.score,level:data.matchLevel,industry:data.experienceMatch.relevance,title:data.experienceMatch.alignment,gaps:data.skillGaps,strengths:data.highlights,radar:[data.radar.technical,data.radar.experience,data.radar.collaboration,data.radar.education,data.radar.softSkills],recommendation:data.recommendation,scoreSource:data.scoreSource,scoreLocked:data.scoreLocked,matching:data.matching});notify("规则评估已完成，结果已保存");
  }catch(error){notify(error instanceof Error?error.message:"智能评估失败")}finally{setLoading(false)}};
  const hasCandidateInput=Boolean(candidate.name||candidate.phone||candidate.email||resume||fileName||profile.skills||profile.years||profile.experience);
  const clearCandidateInput=()=>{setCandidate({name:"",phone:"",email:""});setProfile({skills:"",years:"",education:"本科",fresh:"否",experience:""});setResume("");setFileName("");setResumeParseAudit(undefined);setAssessment(null);notify("已清空候选人信息")};
  /* ── Canvas helpers ── */
  const addCandidateCard=useCallback(()=>{
    setCardCounter(c=>c+1);
    setCandidateCards(prev=>{
      const pos=findFreeCardPosition(prev,workspaceSize.width/workspaceZoom,workspaceSize.height/workspaceZoom);
      const newCard:CardData={
        id:crypto.randomUUID(),
        name:"",skills:"",years:"",education:"本科",experience:"",resumeText:"",
        targetJobId:job.id,targetJobTitle:job.name,
        x:pos.x,y:pos.y,
        result:null,evaluating:false,
      };
      return [...prev,newCard];
    });
  },[job,workspaceSize.height,workspaceSize.width,workspaceZoom]);
  const addExistingCandidateCard=useCallback((candidateId?:string)=>{
    const targetId=candidateId||existingCandidateId;
    const existing=existingCandidates.find(item=>item.id===targetId);
    if(!existing){notify("请先选择已有候选人");return}
    if(candidateCards.some(card=>card.sourceCandidateId===existing.id)){
      const rawResume=existing.profileText||"";
      const inferred=inferResumeFieldsClient(rawResume||"");
      const inferredJobTitle=normalizeJobTitle(inferred.desiredJobTitle||"");
      const inferredJobOption=inferredJobTitle?matchJobOption(inferredJobTitle, jobOptions):undefined;
      const cardJob=inferredJobOption||job;
      setCandidateCards(prev=>prev.map(card=>card.sourceCandidateId===existing.id
        ?{...card,targetJobId:cardJob.id,targetJobTitle:cardJob.name}
        :card));
      // #region agent log
      fetch("http://127.0.0.1:7548/ingest/0f81154d-2635-4ba1-9239-2cb0d67fe146",{method:"POST",headers:{"Content-Type":"application/json","X-Debug-Session-Id":"ac4de3"},body:JSON.stringify({sessionId:"ac4de3",runId:"post-fix",hypothesisId:"O6",location:"App.tsx:addExistingCandidateCard",message:"duplicate card job refreshed",data:{name:existing.name||"",inferredJobTitle,chosenJobId:cardJob.id,chosenJobTitle:cardJob.name},timestamp:Date.now()})}).catch(()=>{});
      // #endregion
      notify(`${existing.name||"该候选人"}已在画布中，已按简历意向更新目标岗位`);
      return;
    }
    const stored=existing.latestAssessment;
    const skills=(existing.skills||[]).join("，");
    const years=existing.experienceYears?String(existing.experienceYears):"";
    const rawResume=existing.profileText||"";
    const inferred=inferResumeFieldsClient(rawResume||"");
    const inferredJobTitle=normalizeJobTitle(stored?.jobTitle||inferred.desiredJobTitle||"");
    const inferredJobOption=inferredJobTitle?matchJobOption(inferredJobTitle, jobOptions):undefined;
    const cardJob=stored?.jobId
      ? (jobOptions.find(option=>option.id===stored.jobId)||inferredJobOption||{id:stored.jobId,name:stored.jobTitle||job.name})
      : (inferredJobOption||job);
    const storedResult=stored&&Number.isFinite(Number(stored.score))?libraryAssessmentToResult(stored):null;
    const cardId=crypto.randomUUID();
    setCardCounter(c=>c+1);
    setCandidateCards(prev=>{
      const pos=findFreeCardPosition(prev,workspaceSize.width/workspaceZoom,workspaceSize.height/workspaceZoom);
      const card:CardData={
        id:cardId,
        sourceCandidateId:existing.id,
        name:existing.name||"",
        avatar:existing.avatar,
        skills,
        years,
        education:existing.education||"本科",
        experience:"",
        rawResumeText:rawResume,
        resumeText:organizeResumeText({name:existing.name,skills,years,education:existing.education,experience:""},rawResume),
        targetJobId:cardJob.id,
        targetJobTitle:cardJob.name,
        x:pos.x,y:pos.y,
        result:storedResult,
        evaluating:false,
      };
      if(storedResult){
        card.resultPanel=defaultResultPanelNearCard(card, prev, workspaceSize.width/Math.max(workspaceZoom,0.1), workspaceSize.height/Math.max(workspaceZoom,0.1));
      }
      return [...prev,card];
    });
    setExistingCandidateId("");
    setLibraryOpen(false);
    if(storedResult) setLinkedCardId(cardId);
    notify(storedResult
      ?`已添加「${existing.name||"匿名候选人"}」，并带出「${stored?.jobTitle||cardJob.name}」${storedResult.score} 分评估结果`
      :`已添加已有候选人：${existing.name||"匿名候选人"}`);
  },[candidateCards,existingCandidateId,existingCandidates,job,jobOptions,workspaceSize.height,workspaceSize.width,workspaceZoom]);
  const updateCard=useCallback((id:string,patch:Partial<CardData>)=>{
    setCandidateCards(prev=>prev.map(c=>c.id===id?{...c,...patch}:c));
  },[]);
  const deleteCard=useCallback((id:string)=>{
    setCandidateCards(prev=>prev.filter(c=>c.id!==id));
    setLinkedCardId(prev=>prev===id?null:prev);
  },[]);
  const clearCardResult=useCallback((id:string)=>{
    setCandidateCards(prev=>prev.map(c=>c.id===id?{...c,result:null,resultPanel:undefined,evaluating:false}:c));
    setLinkedCardId(prev=>prev===id?null:prev);
  },[]);
  const archiveCard=useCallback(async(id:string)=>{
    const card=candidateCards.find(item=>item.id===id);
    if(!card)return;
    // #region agent log
    fetch("http://127.0.0.1:7548/ingest/0f81154d-2635-4ba1-9239-2cb0d67fe146",{method:"POST",headers:{"Content-Type":"application/json","X-Debug-Session-Id":"ac4de3"},body:JSON.stringify({sessionId:"ac4de3",runId:"post-fix",hypothesisId:"H2",location:"App.tsx:archiveCard",message:"archive start",data:{name:card.name,sourceCandidateId:card.sourceCandidateId||"",hasResult:Boolean(card.result),score:card.result?.score??null},timestamp:Date.now()})}).catch(()=>{});
    // #endregion
    try{
      const cardJobTitle=card.targetJobTitle?.trim()||job.name;
      const matchedPreset=jobOptions.find(item=>item.name===cardJobTitle)||jobOptions.find(item=>item.id===card.targetJobId);
      const jobId=matchedPreset?.id||card.targetJobId||"custom";
      const jobTitle=matchedPreset?.name||cardJobTitle;
      let candidateId=card.sourceCandidateId||"";
      let assessmentPayload:Record<string,unknown>|undefined;
      if(card.result){
        assessmentPayload={
          score:card.result.score,
          matchLevel:card.result.level,
          radar:{
            technical:card.result.radar?.[0],
            experience:card.result.radar?.[1],
            collaboration:card.result.radar?.[2],
            education:card.result.radar?.[3],
            softSkills:card.result.radar?.[4],
          },
          experienceMatch:{relevance:card.result.industry,alignment:card.result.title},
          skillGaps:card.result.gaps,
          highlights:card.result.strengths,
          recommendation:card.result.recommendation,
          matching:card.result.matching,
          scoreSource:card.result.scoreSource,
          scoreLocked:card.result.scoreLocked,
        };
      }
      // #region agent log
      fetch("http://127.0.0.1:7548/ingest/0f81154d-2635-4ba1-9239-2cb0d67fe146",{method:"POST",headers:{"Content-Type":"application/json","X-Debug-Session-Id":"ac4de3"},body:JSON.stringify({sessionId:"ac4de3",runId:"post-fix",hypothesisId:"H6",location:"App.tsx:archiveCard",message:"archive skip evaluate",data:{name:card.name,candidateId,hasResult:Boolean(card.result),skipEvaluate:true},timestamp:Date.now()})}).catch(()=>{});
      // #endregion
      const response=await authFetch("/api/hr/candidates/archive",{
        method:"POST",
        headers:{"Content-Type":"application/json"},
        body:JSON.stringify({
          candidateId:candidateId||undefined,
          name:card.name||"匿名候选人",
          education:card.education||"未填写",
          experienceYears:Number(card.years)||0,
          skills:card.skills,
          profileText:card.resumeText||card.rawResumeText||"",
          avatar:card.avatar||"",
          jobId,
          jobTitle,
          assessment:assessmentPayload,
        }),
      });
      const data=await response.json().catch(()=>({}));
      // #region agent log
      fetch("http://127.0.0.1:7548/ingest/0f81154d-2635-4ba1-9239-2cb0d67fe146",{method:"POST",headers:{"Content-Type":"application/json","X-Debug-Session-Id":"ac4de3"},body:JSON.stringify({sessionId:"ac4de3",runId:"post-fix",hypothesisId:"H7",location:"App.tsx:archiveCard",message:"archive response",data:{ok:response.ok,status:response.status,error:data.error||"",candidateId:data.id||"",assessmentId:data.assessment?.id||""},timestamp:Date.now()})}).catch(()=>{});
      // #endregion
      if(!response.ok)throw new Error(data.error||"归档失败");
      // #region agent log
      fetch("http://127.0.0.1:7548/ingest/0f81154d-2635-4ba1-9239-2cb0d67fe146",{method:"POST",headers:{"Content-Type":"application/json","X-Debug-Session-Id":"ac4de3"},body:JSON.stringify({sessionId:"ac4de3",runId:"post-fix",hypothesisId:"H2",location:"App.tsx:archiveCard",message:"archive done",data:{candidateId:data.id||"",assessmentId:data.assessment?.id||"",name:data.name||card.name},timestamp:Date.now()})}).catch(()=>{});
      // #endregion
      setExistingCandidates(rows=>[{...data,stage:"已归档"},...rows.filter(item=>item.id!==data.id)]);
      notify(`「${card.name||"匿名候选人"}」已归档到人才库`);
      setCandidateCards(prev=>prev.filter(c=>c.id!==id));
      setLinkedCardId(prev=>prev===id?null:prev);
      setLibraryOpen(true);
    }catch(error){
      // #region agent log
      fetch("http://127.0.0.1:7548/ingest/0f81154d-2635-4ba1-9239-2cb0d67fe146",{method:"POST",headers:{"Content-Type":"application/json","X-Debug-Session-Id":"ac4de3"},body:JSON.stringify({sessionId:"ac4de3",runId:"post-fix",hypothesisId:"H7",location:"App.tsx:archiveCard",message:"archive catch",data:{error:error instanceof Error?error.message:String(error)},timestamp:Date.now()})}).catch(()=>{});
      // #endregion
      notify(error instanceof Error?error.message:"归档失败");
    }
  },[candidateCards,job,jobOptions]);
  const autoFillJob=useCallback(async(title:string)=>{
    try {
      const resp = await fetch("/api/jobs/auto-fill", {
        method: "POST", headers: {"Content-Type":"application/json"},
        body: JSON.stringify({title}),
      });
      if (!resp.ok) return null;
      const data = await resp.json();
      if (data.jobId && !jobOptions.some(j=>j.id===data.jobId)) {
        setJobOptions(prev => [...prev, {id: data.jobId, name: data.title}]);
      }
      return { id: data.jobId || "_custom", name: data.title };
    } catch { return null; }
  },[jobOptions]);
  const organizeCard=useCallback(async(id:string)=>{
    const card=candidateCards.find(item=>item.id===id);
    if(!card)return;
    const source=(card.rawResumeText||card.resumeText||"").trim();
    if(source.length<20){notify("请先填写简历内容（至少20字）");return}
    // #region agent log
    fetch("http://127.0.0.1:7548/ingest/0f81154d-2635-4ba1-9239-2cb0d67fe146",{method:"POST",headers:{"Content-Type":"application/json","X-Debug-Session-Id":"ac4de3"},body:JSON.stringify({sessionId:"ac4de3",runId:"eval-debug",hypothesisId:"O1",location:"App.tsx:organizeCard",message:"organize start",data:{name:card.name,sourceLen:source.length},timestamp:Date.now()})}).catch(()=>{});
    // #endregion
    try{
      const response=await authFetch("/api/resumes/extract",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({resumeText:source})});
      const data=await response.json().catch(()=>({}));
      // #region agent log
      fetch("http://127.0.0.1:7548/ingest/0f81154d-2635-4ba1-9239-2cb0d67fe146",{method:"POST",headers:{"Content-Type":"application/json","X-Debug-Session-Id":"ac4de3"},body:JSON.stringify({sessionId:"ac4de3",runId:"eval-debug",hypothesisId:"O1",location:"App.tsx:organizeCard",message:"organize response",data:{ok:response.ok,status:response.status,source:data.source||"",name:data.name||"",error:data.error||data.detail||""},timestamp:Date.now()})}).catch(()=>{});
      // #endregion
      if(!response.ok)throw new Error(data.error||data.detail||"整理失败");
      const skills=Array.isArray(data.skills)?data.skills.join("，"):String(data.skills||card.skills||"");
      const years=String(data.years||card.years||"");
      const education=String(data.education||card.education||"");
      const experience=String(data.experience||card.experience||"");
      const name=String(data.name||card.name||"");
      const organized=organizeResumeText({name,skills,years,education,experience},source);
      updateCard(id,{
        name,
        skills,
        years,
        education,
        experience,
        resumeText:organized,
        rawResumeText:source,
        fieldEvidence:data.fieldEvidence,
        evidenceCoverage:data.coverage,
      });
      notify(`「${name||"候选人"}」评估内容已整理`);
    }catch(error){
      notify(error instanceof Error?error.message:"整理失败");
    }
  },[candidateCards,notify,updateCard]);
  const evaluateCard=useCallback(async(id:string)=>{
    const card=candidateCards.find(c=>c.id===id);
    if(!card||card.resumeText.length<30){notify("请先填写候选人简历内容（至少30字）");return}
    const cardJobTitle = card.targetJobTitle?.trim();
    if(!cardJobTitle){notify("请先在卡片中选择或输入目标岗位");return}
    const resolved=resolveEvaluateJob(card.resumeText||card.rawResumeText||"", cardJobTitle, jobOptions, job);
    const jobId = resolved.job.id || "custom";
    const jobTitle = resolved.job.name || cardJobTitle;
    updateCard(id,{evaluating:true,targetJobId:jobId,targetJobTitle:jobTitle});
    // #region agent log
    fetch("http://127.0.0.1:7548/ingest/0f81154d-2635-4ba1-9239-2cb0d67fe146",{method:"POST",headers:{"Content-Type":"application/json","X-Debug-Session-Id":"ac4de3"},body:JSON.stringify({sessionId:"ac4de3",runId:"post-fix",hypothesisId:"O2",location:"App.tsx:evaluateCard",message:"evaluate start",data:{name:card.name,resumeLen:card.resumeText.length,requestedJobTitle:cardJobTitle,jobId,jobTitle,rematched:resolved.rematched,requestedScore:resolved.requestedScore,inferredScore:resolved.inferredScore,inferredTitle:resolved.inferredTitle,candidateId:card.sourceCandidateId||""},timestamp:Date.now()})}).catch(()=>{});
    // #endregion
    try{
      const response=await authFetch("/api/evaluate",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({jobId,jobTitle,resumeText:card.resumeText,candidateName:card.name.trim()||"匿名候选人",resumeParse:card.parseAudit,candidateId:card.sourceCandidateId||undefined})});
      const data=await response.json().catch(()=>({}));
      // #region agent log
      fetch("http://127.0.0.1:7548/ingest/0f81154d-2635-4ba1-9239-2cb0d67fe146",{method:"POST",headers:{"Content-Type":"application/json","X-Debug-Session-Id":"ac4de3"},body:JSON.stringify({sessionId:"ac4de3",runId:"eval-debug",hypothesisId:"O3",location:"App.tsx:evaluateCard",message:"evaluate response",data:{ok:response.ok,status:response.status,error:data.error||"",score:data.score??null,hasExperienceMatch:Boolean(data.experienceMatch),name:card.name},timestamp:Date.now()})}).catch(()=>{});
      // #endregion
      if(!response.ok)throw new Error(data.error||"智能评估失败");
      // #region agent log
      fetch("http://127.0.0.1:7548/ingest/0f81154d-2635-4ba1-9239-2cb0d67fe146",{method:"POST",headers:{"Content-Type":"application/json","X-Debug-Session-Id":"ac4de3"},body:JSON.stringify({sessionId:"ac4de3",runId:"post-fix",hypothesisId:"H3",location:"App.tsx:evaluateCard",message:"evaluate response ids",data:{sentCandidateId:card.sourceCandidateId||"",returnedCandidateId:data.candidateId||"",assessmentId:data.id||"",name:card.name},timestamp:Date.now()})}).catch(()=>{});
      // #endregion
      const result:Assessment={
        score:data.score,
        level:data.matchLevel,
        industry:data.experienceMatch.relevance,
        title:data.experienceMatch.alignment,
        gaps:data.skillGaps,
        strengths:data.highlights,
        radar:[data.radar.technical,data.radar.experience,data.radar.collaboration,data.radar.education,data.radar.softSkills],
        recommendation:data.recommendation,
        scoreSource:data.scoreSource,
        scoreLocked:data.scoreLocked,
        matching:data.matching,
      };
      setCandidateCards(prev=>{
        const current=prev.find(item=>item.id===id);
        if(!current)return prev;
        const panel=current.resultPanel
          ?{...current.resultPanel,minimized:false}
          :defaultResultPanelNearCard(
            current,
            prev.filter(item=>item.id!==id),
            workspaceSize.width/Math.max(workspaceZoom,0.1),
            workspaceSize.height/Math.max(workspaceZoom,0.1),
          );
        return prev.map(item=>item.id===id?{...item,evaluating:false,result,resultPanel:panel,sourceCandidateId:data.candidateId||item.sourceCandidateId,targetJobId:data.jobId||item.targetJobId,targetJobTitle:data.jobTitle||item.targetJobTitle}:item);
      });
      setLinkedCardId(id);
      notify(`${card.name||"匿名候选人"} 评估完成`);
      // When the graph page is already open, force it to re-fetch metrics.
      try{
        window.dispatchEvent(new CustomEvent("talentmatch:graph-update",{
          detail:{candidateId:data.candidateId||card.sourceCandidateId||"",candidateName:card.name||""}
        }));
        // #region agent log
        fetch("http://127.0.0.1:7548/ingest/0f81154d-2635-4ba1-9239-2cb0d67fe146",{method:"POST",headers:{"Content-Type":"application/json","X-Debug-Session-Id":"ac4de3"},body:JSON.stringify({sessionId:"ac4de3",runId:"post-fix",hypothesisId:"G0",location:"App.tsx:evaluateCard graph-update dispatch",message:"dispatch talentmatch:graph-update",data:{candidateId:data.candidateId||card.sourceCandidateId||"",candidateName:card.name||""},timestamp:Date.now()})}).catch(()=>{});
        // #endregion
      }catch{}
    }catch(error){
      // #region agent log
      fetch("http://127.0.0.1:7548/ingest/0f81154d-2635-4ba1-9239-2cb0d67fe146",{method:"POST",headers:{"Content-Type":"application/json","X-Debug-Session-Id":"ac4de3"},body:JSON.stringify({sessionId:"ac4de3",runId:"eval-debug",hypothesisId:"O5",location:"App.tsx:evaluateCard",message:"evaluate catch",data:{error:error instanceof Error?error.message:String(error),name:card.name},timestamp:Date.now()})}).catch(()=>{});
      // #endregion
      updateCard(id,{evaluating:false});
      notify(error instanceof Error?error.message:"智能评估失败");
    }
  },[candidateCards,job,jobOptions,updateCard,notify,workspaceSize.height,workspaceSize.width,workspaceZoom]);
  /* ── FAB: one-click resume upload → auto-extract → pre-fill card ── */
  const handleFabUpload=async(file?:File)=>{
    if(!file||fabUploading)return;
    if(fabRafRef.current) cancelAnimationFrame(fabRafRef.current);
    setFabUploading(true);setFabProgress(1);
    fabLiveRef.current=true;
    fabDoneRef.current=false;
    fabDisplayRef.current=1;
    fabHoldAtRef.current=0;
    fabStartedAtRef.current=performance.now();
    const tickFab=(now:number)=>{
      if(fabDoneRef.current){
        const next=Math.min(100,fabDisplayRef.current+Math.max(3,(100-fabDisplayRef.current)*0.32));
        fabDisplayRef.current=next;
        const rounded=Math.round(next);
        setFabProgress(rounded);
        if(next<100){
          fabRafRef.current=requestAnimationFrame(tickFab);
        }else{
          if(!fabHoldAtRef.current) fabHoldAtRef.current=now;
          setFabProgress(100);
          if(now-fabHoldAtRef.current<360){
            fabRafRef.current=requestAnimationFrame(tickFab);
            return;
          }
          fabLiveRef.current=false;
          setFabUploading(false);
          setFabProgress(0);
        }
        return;
      }
      if(!fabLiveRef.current)return;
      const elapsed=(now-fabStartedAtRef.current)/1000;
      const value=Math.max(1,99*(1-Math.exp(-elapsed/2.8)));
      fabDisplayRef.current=value;
      setFabProgress(Math.round(value));
      fabRafRef.current=requestAnimationFrame(tickFab);
    };
    fabRafRef.current=requestAnimationFrame(tickFab);
    try{
      const parsed=await parseResumeUpload(file,()=>{});
      const text=parsed.text;
      if(parsed.quality?.status==="needs_review")notify("简历已识别，但部分 OCR 内容建议人工复核");
      if(text.length<20)throw new Error("解析出的文本内容过短，请确认简历文件内容完整");
      // Extract structured fields via AI
      let extracted:ResumeExtractionApiResult;
      try{
        const extractResponse=await authFetch("/api/resumes/extract",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({resumeText:text}),signal:AbortSignal.timeout(15000)});
        const data=await extractResponse.json();
        if(!extractResponse.ok)throw new Error(data.error||"简历信息提取失败");
        const deterministic=inferResumeFieldsClient(text);
        extracted={
          ...data,
          name:deterministic.name||data.name||"",
          desiredJobTitle:deterministic.desiredJobTitle||data.desiredJobTitle||"",
          years:deterministic.years!=="0"?deterministic.years:data.years||"0",
        };
      }catch{
        extracted=inferResumeFieldsClient(text);
      }
      // Auto-create candidate card
      const skillsText=Array.isArray(extracted.skills)?extracted.skills.join("，"):String(extracted.skills||"");
      const matchedJobs:Array<{jobId:string;jobTitle?:string;score:number}> = extracted.matchedJobs||[];
      let autoJobId = "_custom";
      let autoJobTitle = "";
      const desiredJobTitle=normalizeJobTitle(String(extracted.desiredJobTitle||""));
      const desiredJobOption=desiredJobTitle?matchJobOption(desiredJobTitle, jobOptions):undefined;
      if(desiredJobOption){
        autoJobId=desiredJobOption.id;
        autoJobTitle=desiredJobOption.name;
      }else if(desiredJobTitle){
        autoJobId=`custom-${desiredJobTitle}`;
        autoJobTitle=desiredJobTitle;
      }else if (matchedJobs.length>0) {
        const bestMatch = matchedJobs[0];
        const matchedJobOption = jobOptions.find(o=>o.id===bestMatch.jobId);
        if (matchedJobOption) {
          autoJobId = matchedJobOption.id;
          autoJobTitle = matchedJobOption.name;
        } else if (bestMatch.jobTitle) {
          autoJobId=bestMatch.jobId||`custom-${bestMatch.jobTitle}`;
          autoJobTitle = bestMatch.jobTitle;
        }
      }
      autoJobTitle=normalizeJobTitle(autoJobTitle);
      if(autoJobTitle){
        const selectedOption=jobOptions.find(option=>option.id===autoJobId)||{id:autoJobId,name:autoJobTitle};
        setJob(selectedOption);
        setJobText(selectedOption.name);
        if(!jobOptions.some(option=>option.id===selectedOption.id||option.name===selectedOption.name)){
          setJobOptions(prev=>[...prev,selectedOption]);
        }
      }

      const extractedName=extracted.name||"";
      const extractedSkills=skillsText;
      const extractedYears=String(extracted.years||"");
      const extractedEdu=extracted.education||"";
      const extractedExp=extracted.experience||"";
      const organizedText=organizeResumeText({
        name:extractedName,
        skills:extractedSkills,
        years:extractedYears,
        education:extractedEdu,
        experience:extractedExp,
      },text);

      setCandidateCards(prev=>{
        const pos=findFreeCardPosition(prev,workspaceSize.width/workspaceZoom,workspaceSize.height/workspaceZoom);
        const newCard:CardData={
          id:crypto.randomUUID(),
          name:extractedName,
          skills:extractedSkills,
          years:extractedYears,
          education:extractedEdu,
          experience:extractedExp,
          rawResumeText:text,
          resumeText:organizedText,
          fieldEvidence:extracted.fieldEvidence,
          evidenceCoverage:extracted.evidenceCoverage,
          parseAudit:{
            parser:parsed.parser||"unknown",
            pageCount:parsed.pageCount||parsed.pages?.length||1,
            ocrApplied:Boolean(parsed.ocrApplied),
            ocrPages:parsed.ocrPages||[],
            layout:parsed.layout||"unknown",
            qualityStatus:parsed.quality?.status||"needs_review",
            qualityScore:parsed.quality?.score,
            warnings:parsed.quality?.warnings||[],
          },
          targetJobId:autoJobId,
          targetJobTitle:autoJobTitle,
          x:pos.x,y:pos.y,
          result:null,evaluating:false,
        };
        return [...prev,newCard];
      });
      setCardCounter(c=>c+1);
      fabDoneRef.current=true;
      const nameSuffix=extractedName?`「${extractedName}」`:"";
      const skillsCount=Array.isArray(extracted.skills)?extracted.skills.length:0;
      if (autoJobTitle) {
        notify(`已识别${nameSuffix}的简历，提取${skillsCount}项技能，自动匹配「${autoJobTitle}」岗位`);
      } else {
        notify(`已识别${nameSuffix}的简历${skillsCount?`，提取 ${skillsCount} 项技能`:"并自动填充"}，请手动选择岗位`);
      }
    }catch(error){
      fabLiveRef.current=false;
      fabDoneRef.current=false;
      if(fabRafRef.current) cancelAnimationFrame(fabRafRef.current);
      setFabUploading(false);
      setFabProgress(0);
      notify(error instanceof Error?error.message:"简历上传处理失败，请重试");
    }
  };
  const linkedCard=candidateCards.find(c=>c.id===linkedCardId);
  const resultCards=useMemo(
    ()=>candidateCards.filter(card=>Boolean(card.result&&card.resultPanel)),
    [candidateCards],
  );
  /* ── Best-match: canvas cards with resume, re-scored for selected job (any target job) ── */
  const bestMatchCardId=useMemo(()=>{
    if(!optimalJobId)return null;
    const selected=jobOptions.find(option=>option.id===optimalJobId);
    if(!selected)return null;
    const ranked=rankEvaluatedCardsForJob(candidateCards,optimalJobId,selected.name);
    return ranked[0]?.card.id ?? null;
  },[candidateCards,jobOptions,optimalJobId]);
  useEffect(()=>{
    if(!linkedCardId||!linkedCard?.result||!linkedCard.resultPanel){
      setLinkGeometry(null);
      return;
    }
    let raf=0;
    let alive=true;
    const measure=()=>{
      if(!alive)return;
      const workspace=workspaceRef.current;
      if(!workspace)return;
      const wsRect=workspace.getBoundingClientRect();
      const cardEl=workspace.querySelector(`[data-card-id="${linkedCardId}"]`) as HTMLElement|null;
      const panelEl=workspace.querySelector(`[data-result-panel-id="${linkedCardId}"]`) as HTMLElement|null;
      if(!cardEl||!panelEl){
        setLinkGeometry(null);
        return;
      }
      const cardRect=cardEl.getBoundingClientRect();
      const panelRect=panelEl.getBoundingClientRect();
      const from:LinkAnchor={
        x:cardRect.left-wsRect.left,
        y:cardRect.top-wsRect.top,
        w:cardRect.width,
        h:cardRect.height,
      };
      const to:LinkAnchor={
        x:panelRect.left-wsRect.left,
        y:panelRect.top-wsRect.top,
        w:panelRect.width,
        h:panelRect.height,
      };
      const next=buildLinkPath(from,to);
      setLinkGeometry(prev=>{
        if(prev&&prev.d===next.d)return prev;
        return next;
      });
    };
    const tick=()=>{
      measure();
      raf=window.requestAnimationFrame(tick);
    };
    raf=window.requestAnimationFrame(tick);
    window.addEventListener("resize",measure);
    return()=>{
      alive=false;
      window.cancelAnimationFrame(raf);
      window.removeEventListener("resize",measure);
    };
  },[linkedCard?.result,linkedCard?.resultPanel,linkedCardId]);
  const isJobActive=activePage==="jobs";
  const jobSections:{key:JobSection;label:string}[]=[{key:"jobs",label:"在招岗位"},{key:"discovery",label:"新岗位发现"},{key:"evolution",label:"岗位能力管理"}];
  const appHeader=createPortal(
    <header className="app-header" onFocusCapture={()=>setHeaderHidden(false)}>
      <div className="brand"><div className="brand-logo"><div className="brand-logo__icon"><svg viewBox="0 0 100 100" fill="none" xmlns="http://www.w3.org/2000/svg"><circle cx="50" cy="30" r="15" fill="#1E3A8A"/><path d="M20 80C20 80 35 60 50 60C65 60 80 80 80 80" stroke="#1E3A8A" strokeWidth="12" strokeLinecap="round"/><path d="M50 60V90" stroke="#1E3A8A" strokeWidth="12" strokeLinecap="round"/></svg></div><div className="brand-logo__text"><strong>TalentMatch</strong><span>智能人才评估系统</span></div></div></div>
      <div className={`app-header__chrome${headerHidden?" is-hidden":""}`}>
      <nav>{nav.map(item=>{if(item.key==="jobs")return <div key="jobs" className="nav-dropdown" ref={jobsMenuRef} onMouseEnter={openJobsMenu} onMouseLeave={scheduleCloseJobsMenu} onFocusCapture={openJobsMenu}><button ref={jobsMenuBtnRef} className={isJobActive?"active":""} aria-haspopup="menu" aria-expanded={jobsMenuOpen} onClick={openJobsMenu}>{item.label}<ChevronDown size={13} className="nav-dropdown__chevron"/></button>{jobsMenuOpen&&<div className="nav-dropdown__menu" role="menu" onMouseEnter={openJobsMenu} onMouseLeave={scheduleCloseJobsMenu}>{jobSections.map(s=><button key={s.key} role="menuitem" className={activeJobSection===s.key?"nav-dropdown__menuitem--active":""} onClick={()=>navigateJobSection(s.key)} aria-label={s.label}>{s.label}{activeJobSection===s.key&&<Check size={13} className="nav-dropdown__check"/>}</button>)}</div>}</div>;if(item.key==="matching")return <div key="matching" className="nav-dropdown" ref={matchingMenuRef} onMouseEnter={openMatchingMenu} onMouseLeave={scheduleCloseMatchingMenu} onFocusCapture={openMatchingMenu}><button ref={matchingMenuBtnRef} className={isMatchingActive?"active":""} aria-haspopup="menu" aria-expanded={matchingMenuOpen} onClick={openMatchingMenu}>{item.label}<ChevronDown size={13} className="nav-dropdown__chevron"/></button>{matchingMenuOpen&&<div className="nav-dropdown__menu" role="menu" onMouseEnter={openMatchingMenu} onMouseLeave={scheduleCloseMatchingMenu}>{matchingSections.map(s=><button key={s.key} role="menuitem" className={matchingTab===s.key?"nav-dropdown__menuitem--active":""} onClick={()=>navigateMatchingTab(s.key)} aria-label={s.label}>{s.label}{matchingTab===s.key&&<Check size={13} className="nav-dropdown__check"/>}</button>)}</div>}</div>;if(item.key==="interviews")return <div key="interviews" className="nav-dropdown" ref={interviewMenuRef} onMouseEnter={openInterviewMenu} onMouseLeave={scheduleCloseInterviewMenu} onFocusCapture={openInterviewMenu}><button ref={interviewMenuBtnRef} className={isInterviewActive?"active":""} aria-haspopup="menu" aria-expanded={interviewMenuOpen} onClick={openInterviewMenu}>{item.label}<ChevronDown size={13} className="nav-dropdown__chevron"/></button>{interviewMenuOpen&&<div className="nav-dropdown__menu" role="menu" onMouseEnter={openInterviewMenu} onMouseLeave={scheduleCloseInterviewMenu}>{interviewSections.map(s=><button key={s.key} role="menuitem" className={interviewBranch===s.key?"nav-dropdown__menuitem--active":""} onClick={()=>{if(!authUser){loginRedirectTargetRef.current="interviews";setLoginRedirectTarget("interviews");setLoginModalOpen(true);notify("请先登录后查看");closeInterviewMenuNow();return}navigateInterviewBranch(s.key)}} aria-label={s.label}>{s.label}{interviewBranch===s.key&&isInterviewActive&&<Check size={13} className="nav-dropdown__check"/>}</button>)}</div>}</div>;return <button className={activePage===item.key?"active":""} key={item.key} onClick={()=>{if(!authUser&&item.key!=="overview"&&item.key!=="evolution"){loginRedirectTargetRef.current=item.key;setLoginRedirectTarget(item.key);setLoginModalOpen(true);notify("请先登录后查看")}else{handleNavigate(item.key)}}}>{item.label}</button>})}</nav>
      <div className="header-actions"><div className="notification-wrap"><button className="notification-button" aria-label="通知" onClick={()=>{setNoticeOpen(x=>!x);loadNotices(true)}}><Bell/>{unread>0&&<i>{Math.min(unread,99)}</i>}</button>{noticeOpen&&<div className="notification-panel" role="dialog" aria-label="通知面板"><div className="notification-head"><span><b>招聘通知</b><small>面试安排与新简历</small></span><button onClick={()=>setNoticeOpen(false)} aria-label="关闭通知面板"><X/></button></div><div className="notification-list">{notices.length?notices.map(item=>{const target=(item as any).target;return <button key={item.id} onClick={()=>{if(target?.page==="interviews"){if(target.interviewId)sessionStorage.setItem("talentmatch-focus-interview",target.interviewId);setActivePage("interviews");sessionStorage.setItem("talentmatch-activePage","interviews")}else if(item.type==="interview"){if(target?.interviewId)sessionStorage.setItem("talentmatch-focus-interview",target.interviewId);else if((item as any).entityId)sessionStorage.setItem("talentmatch-focus-interview",(item as any).entityId);setActivePage("interviews");sessionStorage.setItem("talentmatch-activePage","interviews")}else{sessionStorage.setItem("talentmatch-open-hr-panel","candidates");if((item as any).entityId)sessionStorage.setItem("talentmatch-focus-entity",(item as any).entityId);setActivePage("jobs");sessionStorage.setItem("talentmatch-activePage","jobs")}setNoticeOpen(false);authFetch(`/api/notifications/${item.id}/read`,{method:"PATCH"}).catch(()=>undefined);loadNotices()}}>{item.type==="interview"?<CalendarDays/>:<FileText/>}<span><b>{item.title}</b><small>{item.detail}</small><time>{new Intl.DateTimeFormat("zh-CN",{month:"2-digit",day:"2-digit",hour:"2-digit",minute:"2-digit",hour12:false}).format(new Date(item.time))}</time></span></button>}):<p>暂时没有新通知</p>}</div></div>}</div>{authUser?<div className="user-menu-wrap" ref={userMenuRef}><button className="user-menu-avatar" aria-label={`用户菜单, ${authUser.name}`} aria-expanded={userMenuOpen} aria-haspopup="true" onClick={()=>setUserMenuOpen(x=>!x)}>{authUser.name[0]}</button>{userMenuOpen&&<div className="user-menu-dropdown"><div className="user-menu-dropdown__info"><span className="user-menu-dropdown__avatar">{authUser.name[0]}</span><div><b>{authUser.name}</b><small>{authUser.email||""}</small></div></div><div className="user-menu-dropdown__divider"/><button className="user-menu-dropdown__logout" onClick={async()=>{setUserMenuOpen(false);await logout();setAuthUser(null);setNotices([]);setUnread(0);setExistingCandidates([]);setExistingCandidateId("");setCandidateCardsRaw([]);setWhiteboardData({drawing:"",texts:[]});setLinkedCardId(null);setActivePage("overview");sessionStorage.removeItem("talentmatch-activePage");notify("已退出登录")}}><LogOut size={15}/>退出登录</button></div>}</div>:<button className="header-login-btn spring-hover" onClick={()=>setLoginModalOpen(true)}>登录</button>}</div>
      </div>
    </header>,
    document.body,
  );
  return <div className="app-shell">
    {appHeader}
    {activePage==="overview"?<PlatformPage key="overview" page="overview" onNavigate={handleNavigate} isLoggedIn={!!authUser} activeJobSection={activeJobSection} onJobSectionChange={navigateJobSection} onOpenGraph={name=>{setGraphCandidateName(name);setActivePage("matching");setMatchingTab("graph");sessionStorage.setItem("talentmatch-activePage","matching");sessionStorage.setItem("talentmatch-matchingTab","graph")}}/>:activePage==="interviews"?<AuthGuard required="user" onLoginRequired={()=>{loginRedirectTargetRef.current="interviews";setLoginRedirectTarget("interviews");setLoginModalOpen(true)}}><Suspense fallback={<div className="iv-empty-state" aria-busy="true"><RefreshCw className="spin" /><p>加载中…</p></div>}><InterviewManagement isLoggedIn={!!authUser} currentUserName={authUser?.name} onNavigate={handleNavigate} activeBranch={interviewBranch} onBranchChange={navigateInterviewBranch} onFocusInterviewId={()=>sessionStorage.getItem("talentmatch-focus-interview")||undefined}/></Suspense></AuthGuard>:activePage==="development"?<AuthGuard required="user" onLoginRequired={()=>{loginRedirectTargetRef.current="development";setLoginRedirectTarget("development");setLoginModalOpen(true)}}><Suspense fallback={<div className="development-empty" aria-busy="true"><RefreshCw className="spin"/><h2>加载人才培养模块…</h2></div>}><DevelopmentPlans/></Suspense></AuthGuard>:activePage==="matching"?<AuthGuard required="user" onLoginRequired={()=>{loginRedirectTargetRef.current="matching";setLoginRedirectTarget("matching");setLoginModalOpen(true)}}><>
      {matchingTab==="match"?<>
      <main className="match-canvas-layout">
      {/* ════════ Left sidebar — job selector + controls ════════ */}
      <aside className="match-sidebar">
        <div className="match-sidebar__actions">
          <div className={`match-sidebar__library${libraryOpen?" is-open":""}`}>
            <button
              type="button"
              className="match-sidebar__add-existing"
              aria-expanded={libraryOpen}
              onClick={()=>setLibraryOpen(open=>!open)}
            >
              <UserRound/> 添加已有
              {libraryOpen?<X size={14}/>:<ChevronDown size={14}/>}
            </button>
            {libraryOpen&&(
              <div className="match-sidebar__library-panel">
                <p className="match-sidebar__library-hint">从人才库选用候选人，可直接带出已保存的人岗评估结果</p>
                {libraryCandidates.length?(
                  <div className="match-sidebar__library-list" role="listbox" aria-label="人才库候选人">
                    {libraryCandidates.map(item=>(
                      <button
                        key={item.id}
                        type="button"
                        role="option"
                        aria-selected={existingCandidateId===item.id}
                        className={`match-sidebar__library-item${existingCandidateId===item.id?" is-active":""}`}
                        onClick={()=>{
                          setExistingCandidateId(item.id);
                          addExistingCandidateCard(item.id);
                        }}
                      >
                        <CandidateAvatar
                          className="match-sidebar__library-avatar"
                          name={item.name}
                          avatar={item.avatar}
                        />
                        <span>
                          <b>{item.name||"匿名候选人"}</b>
                          <small>
                            {item.stage||"人才库"} · {item.education||"学历待补充"} · {item.experienceYears||0} 年经验
                            {typeof item.latestAssessment?.score==="number"?` · ${item.latestAssessment.jobTitle||"已评估"} ${item.latestAssessment.score}分`:""}
                          </small>
                        </span>
                      </button>
                    ))}
                  </div>
                ):(
                  <p className="match-sidebar__library-empty">人才库暂无候选人。</p>
                )}
                {selectedExistingCandidate&&(
                  <div className="match-sidebar__candidate-preview">
                    <CandidateAvatar
                      className="match-sidebar__candidate-avatar"
                      name={selectedExistingCandidate.name}
                      avatar={selectedExistingCandidate.avatar}
                      editable
                      uploading={libraryAvatarUploading}
                      onUpload={uploadLibraryAvatar}
                    />
                    <span>
                      <b>{selectedExistingCandidate.name||"匿名候选人"}</b>
                      <small>{selectedExistingCandidate.education||"学历待补充"} · {selectedExistingCandidate.experienceYears||0} 年经验</small>
                      <em>点击头像上传或更换照片</em>
                    </span>
                  </div>
                )}
              </div>
            )}
          </div>
          <button className="match-sidebar__add spring-hover" onClick={addCandidateCard}>
            <Plus/> 新建空白
          </button>
        </div>
        <div className="match-sidebar__stats">
          <span>{candidateCards.length} 位候选人</span>
          <span>{candidateCards.filter(c=>c.result).length} 已评估</span>
          {linkedCard?.name&&<span className="candidate-chip"><UserRound/>{linkedCard.name}</span>}
        </div>
      </aside>

      {/* ════════ Center canvas — draggable cards ════════ */}
      <div className="match-workspace" ref={workspaceRef}>
        {/* ── Top-left optimal talent picker ── */}
        <div className={`match-workspace__talent-picker${jobPickerOpen?" is-open":""}`} ref={jobPickerRef}>
          <button
            type="button"
            className="match-workspace__talent-label-btn"
            aria-expanded={jobPickerOpen}
            aria-haspopup="listbox"
            onClick={()=>setJobPickerOpen(open=>!open)}
          >
            <span className="match-workspace__talent-label">最优人才选择</span>
            <ChevronDown size={14} className={`match-workspace__talent-chevron${jobPickerOpen?" is-open":""}`}/>
          </button>
          {optimalJobId&&(
            <span className="match-workspace__talent-current">{jobOptions.find(option=>option.id===optimalJobId)?.name||"已选岗位"}</span>
          )}
          {optimalJobId&&(
            <button
              type="button"
              className="match-workspace__talent-clear"
              aria-label="清除最优人才选择"
              title="清除选择"
              onClick={()=>{
                setOptimalJobId(null);
                setJobPickerOpen(false);
              }}
            >
              <X size={14}/>
            </button>
          )}
          {jobPickerOpen&&(
            <div className="match-workspace__talent-menu" role="listbox" aria-label="选择职位以标出最优人选">
              {jobOptions.length?jobOptions.map(opt=>(
                <button
                  key={opt.id}
                  type="button"
                  role="option"
                  aria-selected={optimalJobId===opt.id}
                  className={`match-workspace__talent-item${optimalJobId===opt.id?" is-active":""}`}
                  onClick={()=>{
                    setOptimalJobId(opt.id);
                    selectJob(opt);
                    setJobPickerOpen(false);
                    const ranked=rankEvaluatedCardsForJob(candidateCards,opt.id,opt.name);
                    const best=ranked[0]||null;
                    if(!ranked.length){
                      notify("画布上暂无可比对人选，请先添加带简历的候选人卡片");
                    }else if(best){
                      const crossHint=best.sameJob?"":`（原目标：${best.card.targetJobTitle||"其他岗位"}）`;
                      notify(`已标出最优人选：${best.card.name||"匿名候选人"}（对该岗 ${best.score} 分）${crossHint}`);
                      activateResultLink(best.card.id);
                    }
                  }}
                >
                  <span>{opt.name}</span>
                  {optimalJobId===opt.id&&<Check size={13}/>}
                </button>
              )):(
                <p className="match-workspace__talent-empty">暂无岗位可选。请先在侧栏选择或同步岗位。</p>
              )}
            </div>
          )}
          {optimalJobId&&bestMatchCardId&&(
            <span className="match-workspace__job-best-badge" title="当前岗位最优人选">
              <Sparkles size={12} />
              最优: {candidateCards.find(c => c.id === bestMatchCardId)?.name || "—"}
            </span>
          )}
          {optimalJobId&&!bestMatchCardId&&(
            <span className="match-workspace__talent-hint">画布上暂无可比对人选</span>
          )}
        </div>
        <div
          className="match-workspace__canvas"
          style={{
            width:`${workspaceSize.width/workspaceZoom}px`,
            height:`${workspaceSize.height/workspaceZoom}px`,
            transform:`scale(${workspaceZoom})`,
            transformOrigin:"top left",
          }}
        >
        <MatchWhiteboard
          data={whiteboardData}
          onSave={saveWhiteboard}
          zoom={workspaceZoom}
          mode={boardMode}
          penColor={penColor}
          penSize={penSize}
          editingId={editingId}
          editText={editText}
          onEditTextChange={setEditText}
          onCommitText={handleCommitText}
          onAddText={handleAddText}
          onRequestEdit={handleRequestEdit}
        />
        {candidateCards.map(card=>(
            <CandidateCard
              key={card.id}
              card={card}
              jobOptions={jobOptions}
              onUpdate={updateCard}
              onDelete={deleteCard}
              onArchive={archiveCard}
              onOrganize={organizeCard}
              onEvaluate={evaluateCard}
              onSelect={activateResultLink}
              isSelected={linkedCardId===card.id}
              isLinked={linkedCardId===card.id}
              highlighted={bestMatchCardId===card.id}
              onAutoFillJob={autoFillJob}
              zoom={workspaceZoom}
            />
          ))}
        </div>
        {linkedCardId&&linkGeometry&&linkedCard?.result&&(
          <svg className="match-link-layer" aria-hidden="true">
            <defs>
              <linearGradient id="match-link-gradient" x1="0%" y1="0%" x2="100%" y2="0%">
                <stop offset="0%" stopColor="rgba(7,94,204,0.15)"/>
                <stop offset="50%" stopColor="rgba(7,94,204,0.85)"/>
                <stop offset="100%" stopColor="rgba(7,94,204,0.15)"/>
              </linearGradient>
            </defs>
            <path className="match-link-layer__glow" d={linkGeometry.d}/>
            <path className="match-link-layer__line" d={linkGeometry.d}/>
            <circle className="match-link-layer__node" cx={linkGeometry.start.x} cy={linkGeometry.start.y} r="4.5"/>
            <circle className="match-link-layer__node" cx={linkGeometry.end.x} cy={linkGeometry.end.y} r="4.5"/>
          </svg>
        )}
        {resultCards.map(card=>card.resultPanel?(
          <MatchResultPanel
            key={`result-${card.id}`}
            card={card}
            panel={card.resultPanel}
            linked={linkedCardId===card.id}
            workspaceRef={workspaceRef}
            onActivate={()=>activateResultLink(card.id)}
            onUpdatePanel={(patch)=>updateResultPanel(card.id,patch)}
            onClose={()=>clearCardResult(card.id)}
            onOpenGraph={(graphCandidate)=>{
              setGraphCandidateName(graphCandidate);
              sessionStorage.setItem("talentmatch-graph-candidate",graphCandidate);
              localStorage.setItem("talentmatch-graph-candidate",graphCandidate);
              setMatchingTab("graph");
              sessionStorage.setItem("talentmatch-matchingTab","graph");
            }}
            jobId={job.id}
            jobTitle={jobText.trim()||card.targetJobTitle||job.name}
          />
        ):null)}
        {/* ── Zoom indicator ── */}
        <div className="match-workspace__zoom-badge">
          {Math.round(workspaceZoom * 100)}%
        </div>

        {/* ── Floating clear button ── */}
        <div ref={clearMenuRef} className={`match-workspace__clear-float${clearMenuOpen?" is-open":""}`}>
          <div className="match-workspace__clear-menu">
            <button
              type="button"
              className="match-workspace__clear-item"
              onClick={() => { handleClearDrawing(); setClearMenuOpen(false); }}
            >
              <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M3 6h18"/><path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"/></svg>
              <span>清除草稿（不包括文字）</span>
            </button>
            <button
              type="button"
              className="match-workspace__clear-item"
              onClick={() => { handleClearAll(); setClearMenuOpen(false); }}
            >
              <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M3 6h18"/><path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"/><path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"/><line x1="10" y1="11" x2="10" y2="17"/><line x1="14" y1="11" x2="14" y2="17"/></svg>
              <span>清除草稿</span>
            </button>
            <button
              type="button"
              className="match-workspace__clear-item match-workspace__clear-item--danger"
              onClick={() => { handleClearEverything(); setClearMenuOpen(false); }}
            >
              <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M3 6h18"/><path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"/><path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"/><line x1="10" y1="11" x2="10" y2="17"/><line x1="14" y1="11" x2="14" y2="17"/></svg>
              <span>清除全部</span>
            </button>
          </div>
          <button
            type="button"
            className="match-workspace__clear-trigger"
            aria-label="清除选项"
            title="清除选项"
            aria-expanded={clearMenuOpen}
            onClick={()=>setClearMenuOpen(open=>!open)}
          >
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M3 6h18"/><path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"/><path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"/></svg>
          </button>
        </div>

      </div>
      {/* ════════ Right panel — draft / whiteboard tools ════════ */}
      <DraftPanel
        mode={boardMode}
        onModeChange={setBoardMode}
        penColor={penColor}
        onPenColorChange={setPenColor}
        penSize={penSize}
        onPenSizeChange={setPenSize}
        texts={whiteboardData?.texts||[]}
        editingId={editingId}
        editText={editText}
        onEditTextChange={setEditText}
        onCommitText={handleCommitText}
        onStartEdit={handleRequestEdit}
        onAddTextBox={()=>{
          const x=Math.max(40,(workspaceSize.width/workspaceZoom)/2-90);
          const y=Math.max(70,(workspaceSize.height/workspaceZoom)/2);
          setBoardMode("text");
          handleAddText(x,y,penColor);
        }}
      />
    </main>
    {/* ════════ FAB: 一键添加简历 ──────── */}
    <input ref={fabFileRef} type="file" hidden accept=".pdf,.doc,.docx,.txt,.md,.png,.jpg,.jpeg,.webp,.bmp" onChange={e=>{handleFabUpload(e.target.files?.[0]);e.target.value=""}}/>
    <div className={`fab-container${fabUploading?" fab-container--uploading":""}`}>
      {fabUploading?(
        <div className="fab-progress">
          <div className="fab-progress__ring" style={{"--progress":fabProgress} as CSSProperties}>
            <div className="fab-progress__inner">
              <span className="fab-progress__text">{fabProgress>=100?"完成":fabProgress>=99?"即将完成":fabProgress<30?"识别中…":"提取中…"}</span>
              <span className="fab-progress__pct">{fabProgress}%</span>
            </div>
          </div>
        </div>
      ):(
        <button
          className="fab-button spring-hover"
          onClick={()=>fabFileRef.current?.click()}
          onDragOver={e=>{e.preventDefault();e.currentTarget.classList.add("fab-button--drag-over")}}
          onDragLeave={e=>{e.currentTarget.classList.remove("fab-button--drag-over")}}
          onDrop={e=>{e.preventDefault();e.currentTarget.classList.remove("fab-button--drag-over");handleFabUpload(e.dataTransfer.files[0])}}
          title="一键上传简历 — 支持 PDF / DOCX / TXT / PNG / JPG"
          aria-label="一键上传简历"
        >
          <FileUp/>
          <span>一键添加简历</span>
        </button>
      )}
    </div>
  </>:<TalentGraphPage onCompare={()=>setActivePage("compare")} preferredCandidateName={graphCandidateName} onBackToMatching={()=>{setMatchingTab("match");sessionStorage.setItem("talentmatch-matchingTab","match")}}/>}
    </></AuthGuard>:activePage==="evolution"?<PlatformPage key="evolution" page="evolution" onNavigate={handleNavigate} isLoggedIn={!!authUser} activeJobSection={activeJobSection} onJobSectionChange={navigateJobSection} onOpenGraph={name=>{setGraphCandidateName(name);setActivePage("matching");setMatchingTab("graph");sessionStorage.setItem("talentmatch-activePage","matching");sessionStorage.setItem("talentmatch-matchingTab","graph")}}/>:<AuthGuard required="user" onLoginRequired={()=>{loginRedirectTargetRef.current=activePage as PageKey|"matching";setLoginRedirectTarget(activePage as PageKey|"matching");setLoginModalOpen(true)}}><PlatformPage key={`${activePage}-${activeJobSection}`} page={activePage} onNavigate={handleNavigate} isLoggedIn={!!authUser} preferredCandidateName={graphCandidateName} activeJobSection={activeJobSection} onJobSectionChange={navigateJobSection} onOpenGraph={name=>{setGraphCandidateName(name);setActivePage("matching");setMatchingTab("graph");sessionStorage.setItem("talentmatch-activePage","matching");sessionStorage.setItem("talentmatch-matchingTab","graph")}}/></AuthGuard>}
    {candidateOpen&&<div className="modal-backdrop" onMouseDown={e=>{if(e.target===e.currentTarget)setCandidateOpen(false)}}><div className="dialog"><div className="dialog-head"><div><span>CANDIDATE PROFILE</span><h3>候选人档案</h3></div><button onClick={()=>setCandidateOpen(false)}><X/></button></div><label className="field"><span>姓名</span><input value={candidate.name} onChange={e=>setCandidate({...candidate,name:e.target.value})} placeholder="未填写将显示匿名候选人"/></label><label className="field"><span>手机</span><input value={candidate.phone} onChange={e=>setCandidate({...candidate,phone:e.target.value})} placeholder="选填"/></label><label className="field"><span>邮箱</span><input value={candidate.email} onChange={e=>setCandidate({...candidate,email:e.target.value})} placeholder="选填"/></label><label className="field"><span>核心技能</span><input value={profile.skills} onChange={e=>setProfile({...profile,skills:e.target.value})} placeholder="如 Java、Python、产品设计" /></label><label className="field"><span>工作年限</span><input value={profile.years} onChange={e=>setProfile({...profile,years:e.target.value})} placeholder="相关工作年限" /></label><label className="field"><span>学历</span><select value={profile.education} onChange={e=>setProfile({...profile,education:e.target.value})}><option>高中及以下</option><option>专科</option><option>本科</option><option>硕士</option><option>博士</option></select></label><label className="field"><span>项目/工作经历</span><textarea value={profile.experience} onChange={e=>setProfile({...profile,experience:e.target.value})} placeholder="项目、实习或工作经历摘要" /></label><button className="primary" disabled={loading} onClick={async()=>{try{const saved=await authFetch("/api/hr/candidates",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({...candidate,skills:profile.skills,experienceYears:Number(profile.years||0),education:profile.education,profileText:resume})}).then(r=>r.json());setCandidateOpen(false);notify(saved?.vectorCapture?.status==="stored"?"候选人已保存并写入人才向量库":candidate.name?`已保存候选人：${candidate.name}`:"已保存为匿名候选人")}catch{setCandidateOpen(false);notify("保存候选人失败，请检查网络后重试")}}}>保存候选人</button></div></div>}
    {toast&&<div className="toast"><span>{toast}</span><button onClick={()=>setToast("")}><X/></button></div>}

    {/* ---- 简历拖拽粒子溶解动画 ---- */}

    {/* ---- Auth: Login modal ---- */}
    <LoginModal
      open={loginModalOpen}
      onClose={() => setLoginModalOpen(false)}
      onLoginSuccess={(user) => { const target=loginRedirectTargetRef.current||loginRedirectTarget;setAuthUser(user);notify(`欢迎回来，${user.name}`);if(target)handleNavigate(target);loginRedirectTargetRef.current=null;setLoginRedirectTarget(null) }}
    />
  </div>;
}
