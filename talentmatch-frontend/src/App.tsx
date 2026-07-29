import { lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { CSSProperties, PointerEvent as ReactPointerEvent } from "react";
import PlatformPage, { type PageKey, type JobSectionKey, TalentGraphPage } from "./PlatformPages";

const InterviewManagement = lazy(() => import("./pages/InterviewManagement"));
const DevelopmentPlans = lazy(() => import("./pages/DevelopmentPlans"));
import { BriefcaseBusiness, LogOut, AlertTriangle, ArrowUpRight, Bell, CalendarDays, Check, ChevronDown, FileImage, FileText, FileUp, Handshake, Minimize2, Plus, RefreshCw, Sparkles, UserRound, X } from "lucide-react";
import TalentMatchCard, { ScoreDisplay, MatchMetricBar, AIRecommendation } from "./components/matching/TalentMatchCard";
import CandidateCard, { type CardData } from "./components/matching/CandidateCard";
import MatchWhiteboard, { type WhiteboardData, type BoardMode, type WhiteboardText } from "./components/matching/MatchWhiteboard";
import DraftPanel from "./components/matching/DraftPanel";
import LoginModal from "./components/auth/LoginModal";
import CompanyAgentPanel from "./components/matching/CompanyAgentPanel";
import type { AssessmentViewModel } from "./types";
import { isLoggedIn, getSavedUser, logout, authFetch, type AuthUser } from "./auth";
import AuthGuard from "./components/auth/AuthGuard";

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

const inferResumeFieldsClient=(text:string)=>{
  const compact=compactCjkResumeText(text);
  const lines=compact.split(/\r?\n/).map(line=>line.trim()).filter(Boolean);
  const surnames="李王张刘陈杨赵黄周吴徐孙马胡朱郭何罗高林郑梁谢唐许冯宋韩邓彭曹曾田萧潘袁蔡蒋余于杜叶程魏苏吕丁任卢姚钟姜崔谭陆范汪廖石金韦贾夏付方白邹孟熊秦邱江尹薛闫段雷侯龙史陶黎贺顾毛郝龚邵万钱严覃武戴莫孔沈董傅康乔文聂柳申向温樊安殷邢欧颜庄岳齐辛翟鲁褚阮童";
  const nameBlacklist=/简历|个人|电话|手机|邮箱|学校|大学|公司|岗位|职位|专业|学历|工程师|经理|主管|总监|专员|开发|前端|后端|算法|测试|运维|产品|设计|运营|技术|项目|经验|教育|工作/;
  const name=lines.map(line=>line.replace(/[^\u4e00-\u9fff]/g,"")).find(line=>/^[一-鿿]{2,4}$/.test(line)&&surnames.includes(line[0])&&!nameBlacklist.test(line))||"";
  const desiredJobTitle=normalizeJobTitle((compact.match(/((?:资深|高级|中级|初级)?(?:前端|后端|全栈|Java|Go|Golang|Python|移动端|算法|数据|测试|运维|DevOps|产品|UI\/UX|设计|安全)(?:开发)?(?:工程师|经理|设计师|分析师|科学家|架构师))/i)||[])[1]||"");
  const skillKeywords=["Java","Python","Go","Golang","JavaScript","TypeScript","React","Vue","Angular","Node.js","Spring Boot","Spring","FastAPI","Kubernetes","Docker","MySQL","PostgreSQL","Redis","Kafka","Elasticsearch","微服务","分布式","机器学习","深度学习","NLP","LLM","RAG","PyTorch","TensorFlow","SQL","Linux","Git","HTML","CSS","性能优化"];
  const skills=skillKeywords.filter(skill=>compact.toLowerCase().includes(skill.toLowerCase())).slice(0,8);
  const yearsMatch=compact.match(/([一二三四五六七八九十\d]+)\s*年(?:以上|左右)?\s*(?:前端|后端|开发|工作|项目|经验)/);
  const chineseYears:Record<string,string>={一:"1",二:"2",两:"2",三:"3",四:"4",五:"5",六:"6",七:"7",八:"8",九:"9",十:"10"};
  const normalizedYears=yearsMatch?.[1]?chineseYears[yearsMatch[1]]||yearsMatch[1]:"0";
  const education=/博士/.test(compact)?"博士":/硕士|研究生/.test(compact)?"硕士":/专科|大专/.test(compact)?"专科":/高中|中专/.test(compact)?"高中及以下":"本科";
  const experience=(compact.match(/(?:项目经历|工作经历|项目经验)[：:\s]*([\s\S]{0,400}?)(?:\n\s*(?:教育背景|教育经历|自我评价|技能|$))/)||[])[1]?.trim()||"";
  return {name,skills,years:normalizedYears,education,experience,desiredJobTitle,matchedJobs:[],source:"browser-fallback"};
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
const radarLabels=["技术能力","项目经验","团队协作","教育背景","软技能"];

function Radar({values}:{values:number[]}){
  const point=(i:number,scale:number)=>{const a=-Math.PI/2+i*Math.PI*2/5;return `${150+Math.cos(a)*112*scale},${145+Math.sin(a)*112*scale}`};
  return <div className="radar-wrap"><svg viewBox="0 0 300 290" role="img" aria-label="候选人能力雷达图">
    {[1,.66,.33].map(s=><polygon key={s} points={values.map((_,i)=>point(i,s)).join(" ")} className="radar-grid"/>)}
    {values.map((_,i)=><line key={i} x1="150" y1="145" x2={point(i,1).split(",")[0]} y2={point(i,1).split(",")[1]} className="radar-line"/>)}
    <polygon points={values.map((v,i)=>point(i,v/100)).join(" ")} className="radar-value"/>
    {radarLabels.map((label,i)=>{const [x,y]=point(i,1.22).split(",").map(Number);return <text key={label} x={x} y={y} textAnchor="middle" dominantBaseline="middle">{label}</text>})}
  </svg></div>;
}

export default function App(){
  const [jobOptions,setJobOptions]=useState(jobs);
  const getInitialPage=():PageKey|"matching"=>{const stored=sessionStorage.getItem("talentmatch-activePage");if(stored==="competition"){sessionStorage.setItem("talentmatch-activePage","jobs");return"jobs"}if(stored==="graph"){sessionStorage.setItem("talentmatch-activePage","matching");sessionStorage.setItem("talentmatch-matchingTab","graph");return"matching"}const valid=["overview","jobs","matching","capability","unified","interviews","favorites","evolution","development"];if(stored&&valid.includes(stored)){const isProtected=stored!=="overview";if(isProtected&&!isLoggedIn()){sessionStorage.removeItem("talentmatch-activePage");return"overview"}return stored as PageKey|"matching"}return "overview";};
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
  const handleNavigate=(page:PageKey|"matching")=>{if(page==="graph"){setActivePage("matching");setMatchingTab("graph");sessionStorage.setItem("talentmatch-activePage","matching");sessionStorage.setItem("talentmatch-matchingTab","graph")}else{setActivePage(page);sessionStorage.setItem("talentmatch-activePage",page)}};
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
  useEffect(()=>{const onKey=(e:KeyboardEvent)=>{if(e.key==="Escape"){closeMatchingMenuNow();closeJobsMenuNow()}};const onClick=(e:MouseEvent)=>{if(matchingMenuRef.current&&!matchingMenuRef.current.contains(e.target as Node))closeMatchingMenuNow();if(jobsMenuRef.current&&!jobsMenuRef.current.contains(e.target as Node))closeJobsMenuNow()};document.addEventListener("keydown",onKey);document.addEventListener("mousedown",onClick);return ()=>{document.removeEventListener("keydown",onKey);document.removeEventListener("mousedown",onClick)}},[]);
  useEffect(()=>{if(!matchingMenuOpen)return;const update=()=>{const btn=matchingMenuBtnRef.current;if(!btn)return;const menu=matchingMenuRef.current?.querySelector('.nav-dropdown__menu') as HTMLElement|null;if(!menu)return;const r=btn.getBoundingClientRect();menu.style.setProperty('--drop-top',`${r.bottom+4}px`);menu.style.setProperty('--drop-left',`${r.left+r.width/2}px`)};update();const navEl=matchingMenuRef.current?.closest('nav');window.addEventListener('resize',update);window.addEventListener('scroll',update,{passive:true});navEl?.addEventListener('scroll',update,{passive:true});return()=>{window.removeEventListener('resize',update);window.removeEventListener('scroll',update);navEl?.removeEventListener('scroll',update)}},[matchingMenuOpen]);
  const isMatchingActive=activePage==="matching";
  const [job,setJob]=useState(jobs[0]); const [jobText,setJobText]=useState(jobs[0].name);const [open,setOpen]=useState(false); const [resume,setResume]=useState(""); const [fileName,setFileName]=useState("");
  const [loading,setLoading]=useState(false); const [parsing,setParsing]=useState(false); const [ocrProgress,setOcrProgress]=useState(0); const [toast,setToast]=useState(""); const [graphCandidateName,setGraphCandidateName]=useState("");
  const [assessment,setAssessment]=useState<Assessment|null>(null); const [candidate,setCandidate]=useState<Candidate>({name:"",phone:"",email:""}); const [candidateOpen,setCandidateOpen]=useState(false);
  const [profile,setProfile]=useState({skills:"",years:"",education:"本科",fresh:"否",experience:""});
  /* ── Auth state ── */
  const [authUser, setAuthUser] = useState<AuthUser | null>(getSavedUser);
  const [loginModalOpen, setLoginModalOpen] = useState(false);
  const [loginRedirectTarget, setLoginRedirectTarget] = useState<PageKey|"matching"|null>(null);
  const loginRedirectTargetRef=useRef<PageKey|"matching"|null>(null);
  const [notices,setNotices]=useState<Notice[]>([]);const [noticeOpen,setNoticeOpen]=useState(false);const [unread,setUnread]=useState(0);
  const [userMenuOpen,setUserMenuOpen]=useState(false);
  const userMenuRef=useRef<HTMLDivElement>(null);
  /* ── Workspace zoom (match canvas) ── */
  const [workspaceZoom,setWorkspaceZoom]=useState(1);
  const workspaceRef=useRef<HTMLDivElement>(null);
  const [workspaceSize,setWorkspaceSize]=useState({width:800,height:600});
  /* ── Whiteboard state ── */
  const [whiteboardData,setWhiteboardData]=useState<{drawing:string;texts:any[]}|null>(()=>{
    try { const raw=localStorage.getItem("talentmatch-whiteboard"); return raw?JSON.parse(raw):{drawing:"",texts:[]}; }
    catch { return {drawing:"",texts:[]}; }
  });
  const saveWhiteboard=useCallback((data:{drawing:string;texts:any[]})=>{
    setWhiteboardData(data);
    try { localStorage.setItem("talentmatch-whiteboard",JSON.stringify(data)); } catch {}
  },[]);
  /* ── Whiteboard drawing controls ── */
  const [boardMode,setBoardMode]=useState<BoardMode>("select");
  const [penColor,setPenColor]=useState("#075ecc");
  const [penSize,setPenSize]=useState(4);
  const [editingId,setEditingId]=useState<string|null>(null);
  const [editText,setEditText]=useState("");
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
    setActiveResultId(null);
    setEditingId(null);
    setEditText("");
    setBoardMode("select");
  },[saveWhiteboard]);
  /* ── Floating result panel position ── */
  const [panelPos,setPanelPos]=useState({x:24,y:24});
  const [panelSize,setPanelSize]=useState({width:460,height:620});
  const [panelMinimized,setPanelMinimized]=useState(false);
  const panelRef=useRef<HTMLDivElement>(null);
  /* ── Canvas multi-candidate state ── */
  const STORAGE_KEY_CARDS = "talentmatch-candidate-cards";
  const STORAGE_KEY_COUNTER = "talentmatch-card-counter";
  const loadCardsFromStorage = (): CardData[] => {
    try {
      const raw = localStorage.getItem(STORAGE_KEY_CARDS);
      const parsed=raw?JSON.parse(raw):[];
      return Array.isArray(parsed)?parsed.map((card:CardData)=>({
        ...card,
        x:Math.max(72,Number(card.x)||72),
        y:Math.max(84,Number(card.y)||84),
      })):[];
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
  const [activeResultId,setActiveResultId]=useState<string|null>(null);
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
  const fileRef=useRef<HTMLInputElement>(null);
  const dropzoneRef=useRef<HTMLButtonElement>(null);
  const fabFileRef=useRef<HTMLInputElement>(null);
  const [fabUploading,setFabUploading]=useState(false);
  const [fabProgress,setFabProgress]=useState(0);
  const [existingCandidates,setExistingCandidates]=useState<ExistingCandidate[]>([]);
  const [existingCandidateId,setExistingCandidateId]=useState("");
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
    if(!authUser||activePage!=="matching"||matchingTab!=="match")return;
    authFetch("/api/hr/state")
      .then(r=>r.json())
      .then(data=>{
        const rows=Array.isArray(data.candidates)?data.candidates:[];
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
    let text="";
    if(file.type.startsWith("image/")||/\.(png|jpe?g|webp|bmp)$/i.test(file.name)){
      text=await recognizeResumeImage(file,setOcrProgress);
      if(!text)throw new Error("未能从图片中识别到文字，请上传清晰的简历图片");
    }else{
      const form=new FormData();form.append("resume",file);const response=await authFetch("/api/resumes/parse",{method:"POST",body:form});const data=await response.json();if(!response.ok)throw new Error(data.error||"简历解析失败");text=data.text;
    }
    setResume(text);setAssessment(null);notify(`已识别 ${file.name}，共 ${text.length} 字`);
  }catch(error){setFileName("");notify(error instanceof Error?error.message:"简历识别失败")}finally{setParsing(false);setOcrProgress(0)}};
  const evaluate=async()=>{if(resume.trim().length<30){notify("请先上传简历、选择模板或输入完整候选人经历");return}setLoading(true);try{
    if(!jobText.trim()){notify("请选择或输入目标岗位");setLoading(false);return}const response=await authFetch("/api/evaluate",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({jobId:job.id,jobTitle:jobText.trim(),resumeText:resume,candidateName:candidate.name.trim()||"匿名候选人"})});const data=await response.json();if(!response.ok)throw new Error(data.error||"智能评估失败");
    setAssessment({score:data.score,level:data.matchLevel,industry:data.experienceMatch.relevance,title:data.experienceMatch.alignment,gaps:data.skillGaps,strengths:data.highlights,radar:[data.radar.technical,data.radar.experience,data.radar.collaboration,data.radar.education,data.radar.softSkills]});notify("智能评估已完成，结果已保存");
  }catch(error){notify(error instanceof Error?error.message:"智能评估失败")}finally{setLoading(false)}};
  const hasCandidateInput=Boolean(candidate.name||candidate.phone||candidate.email||resume||fileName||profile.skills||profile.years||profile.experience);
  const clearCandidateInput=()=>{setCandidate({name:"",phone:"",email:""});setProfile({skills:"",years:"",education:"本科",fresh:"否",experience:""});setResume("");setFileName("");setAssessment(null);notify("已清空候选人信息")};
  /* ── Canvas helpers ── */
  const addCandidateCard=useCallback(()=>{
    const idx=cardCounter;
    setCardCounter(c=>c+1);
    const newCard:CardData={
      id:crypto.randomUUID(),
      name:"",skills:"",years:"",education:"本科",experience:"",resumeText:"",
      targetJobId:job.id,targetJobTitle:job.name,
      x:80+(idx%3)*40,y:84+(idx%4)*35,
      result:null,evaluating:false,
    };
    setCandidateCards(prev=>[...prev,newCard]);
  },[cardCounter,job]);
  const addExistingCandidateCard=useCallback(()=>{
    const existing=existingCandidates.find(item=>item.id===existingCandidateId);
    if(!existing){notify("请先选择已有候选人");return}
    if(candidateCards.some(card=>card.sourceCandidateId===existing.id)){
      notify(`${existing.name||"该候选人"}已在画布中`);
      return;
    }
    const idx=cardCounter;
    const skills=(existing.skills||[]).join("，");
    const years=existing.experienceYears?String(existing.experienceYears):"";
    const rawResume=existing.profileText||"";
    setCardCounter(c=>c+1);
    setCandidateCards(prev=>[...prev,{
      id:crypto.randomUUID(),
      sourceCandidateId:existing.id,
      name:existing.name||"",
      skills,
      years,
      education:existing.education||"本科",
      experience:"",
      rawResumeText:rawResume,
      resumeText:organizeResumeText({name:existing.name,skills,years,education:existing.education,experience:""},rawResume),
      targetJobId:job.id,
      targetJobTitle:job.name,
      x:80+(idx%3)*40,y:84+(idx%4)*35,
      result:null,evaluating:false,
    }]);
    setExistingCandidateId("");
    notify(`已添加已有候选人：${existing.name||"匿名候选人"}`);
  },[cardCounter,candidateCards,existingCandidateId,existingCandidates,job]);
  const updateCard=useCallback((id:string,patch:Partial<CardData>)=>{
    setCandidateCards(prev=>prev.map(c=>c.id===id?{...c,...patch}:c));
  },[]);
  const deleteCard=useCallback((id:string)=>{
    setCandidateCards(prev=>prev.filter(c=>c.id!==id));
    setActiveResultId(prev=>prev===id?null:prev);
  },[]);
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
  const evaluateCard=useCallback(async(id:string)=>{
    const card=candidateCards.find(c=>c.id===id);
    if(!card||card.resumeText.length<30){notify("请先填写候选人简历内容（至少30字）");return}
    const cardJobTitle = card.targetJobTitle?.trim();
    if(!cardJobTitle){notify("请先在卡片中选择或输入目标岗位");return}
    const matchedPreset = jobOptions.find(j => j.name === cardJobTitle);
    const jobId = matchedPreset?.id || "custom";
    const jobTitle = matchedPreset?.name || cardJobTitle;
    updateCard(id,{evaluating:true});
    try{
      const response=await authFetch("/api/evaluate",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({jobId,jobTitle,resumeText:card.resumeText,candidateName:card.name.trim()||"匿名候选人"})});
      const data=await response.json();
      if(!response.ok)throw new Error(data.error||"智能评估失败");
      const result:Assessment={
        score:data.score,
        level:data.matchLevel,
        industry:data.experienceMatch.relevance,
        title:data.experienceMatch.alignment,
        gaps:data.skillGaps,
        strengths:data.highlights,
        radar:[data.radar.technical,data.radar.experience,data.radar.collaboration,data.radar.education,data.radar.softSkills],
      };
      updateCard(id,{evaluating:false,result});
      setActiveResultId(id);
      notify(`${card.name||"匿名候选人"} 评估完成`);
    }catch(error){
      updateCard(id,{evaluating:false});
      notify(error instanceof Error?error.message:"智能评估失败");
    }
  },[candidateCards,job,jobText,updateCard,notify]);
  /* ── FAB: one-click resume upload → auto-extract → pre-fill card ── */
  const handleFabUpload=async(file?:File)=>{
    if(!file||fabUploading)return;
    setFabUploading(true);setFabProgress(0);
    try{
      let text="";
      if(file.type.startsWith("image/")||/\.(png|jpe?g|webp|bmp)$/i.test(file.name)){
        text=await recognizeResumeImage(file,progress=>setFabProgress(Math.round(progress*.55)));
        if(!text)throw new Error("未能从图片识别文字，请上传清晰简历图片或PDF/DOCX文件");
      }else{
        setFabProgress(10);
        const form=new FormData();form.append("resume",file);
        const response=await authFetch("/api/resumes/parse",{method:"POST",body:form});
        const data=await response.json();
        if(!response.ok)throw new Error(data.error||"简历解析失败");
        text=data.text;
        setFabProgress(50);
      }
      if(text.length<20)throw new Error("解析出的文本内容过短，请确认简历文件内容完整");
      setFabProgress(60);
      // Extract structured fields via AI
      let extracted:ReturnType<typeof inferResumeFieldsClient>;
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
      setFabProgress(90);
      // Auto-create candidate card
      const idx=cardCounter;
      setCardCounter(c=>c+1);
      const skillsText=Array.isArray(extracted.skills)?extracted.skills.join("，"):String(extracted.skills||"");
      const matchedJobs:Array<{jobId:string;jobTitle?:string;score:number}> = extracted.matchedJobs||[];
      let autoJobId = "_custom";
      let autoJobTitle = "";
      const desiredJobTitle=normalizeJobTitle(String(extracted.desiredJobTitle||""));
      const desiredJobOption=desiredJobTitle
        ? jobOptions.find(option=>normalizeJobTitle(option.name)===desiredJobTitle)
          || jobOptions.find(option=>normalizeJobTitle(option.name).includes(desiredJobTitle)||desiredJobTitle.includes(normalizeJobTitle(option.name)))
        : undefined;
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
      const extractedEdu=extracted.education||"本科";
      const extractedExp=extracted.experience||"";
      const organizedText=organizeResumeText({
        name:extractedName,
        skills:extractedSkills,
        years:extractedYears,
        education:extractedEdu,
        experience:extractedExp,
      },text);

      const newCard:CardData={
        id:crypto.randomUUID(),
        name:extractedName,
        skills:extractedSkills,
        years:extractedYears,
        education:extractedEdu,
        experience:extractedExp,
        rawResumeText:text,
        resumeText:organizedText,
        targetJobId:autoJobId,
        targetJobTitle:autoJobTitle,
        x:80+(idx%3)*40,y:40+(idx%4)*35,
        result:null,evaluating:false,
      };
      setCandidateCards(prev=>[...prev,newCard]);
      setFabProgress(100);
      const nameSuffix=extractedName?`「${extractedName}」`:"";
      const skillsCount=Array.isArray(extracted.skills)?extracted.skills.length:0;
      if (autoJobTitle) {
        notify(`已识别${nameSuffix}的简历，提取${skillsCount}项技能，自动匹配「${autoJobTitle}」岗位`);
      } else {
        notify(`已识别${nameSuffix}的简历${skillsCount?`，提取 ${skillsCount} 项技能`:"并自动填充"}，请手动选择岗位`);
      }
    }catch(error){
      notify(error instanceof Error?error.message:"简历上传处理失败，请重试");
    }finally{
      setFabUploading(false);
      window.setTimeout(()=>setFabProgress(0),600);
    }
  };
  const activeCard=candidateCards.find(c=>c.id===activeResultId);
  /* ── Best-match highlighting: auto-mark the top-scored evaluated card ── */
  const bestMatchCardId=useMemo(()=>{
    const evaluated=candidateCards.filter(c=>c.result);
    if(!evaluated.length)return null;
    return evaluated.reduce((a,b)=>(a.result!.score>b.result!.score)?a:b).id;
  },[candidateCards]);
  useEffect(()=>{
    if(!activeResultId)return;
    const width=Math.max(300,Math.min(480,workspaceSize.width-32));
    const height=Math.max(340,Math.min(660,workspaceSize.height-40));
    setPanelSize({width,height});
    setPanelPos({x:Math.max(16,workspaceSize.width-width-24),y:20});
    setPanelMinimized(false);
  },[activeResultId]);
  useEffect(()=>{
    if(!activeResultId)return;
    setPanelSize(size=>{
      const next={
        width:Math.min(size.width,Math.max(300,workspaceSize.width-16)),
        height:Math.min(size.height,Math.max(340,workspaceSize.height-16)),
      };
      return next.width===size.width&&next.height===size.height?size:next;
    });
    setPanelPos(position=>({
      x:Math.max(8,Math.min(position.x,workspaceSize.width-panelSize.width-8)),
      y:Math.max(8,Math.min(position.y,workspaceSize.height-panelSize.height-8)),
    }));
  },[activeResultId,panelSize.height,panelSize.width,workspaceSize.height,workspaceSize.width]);
  const startPanelDrag=useCallback((event:ReactPointerEvent<HTMLDivElement>)=>{
    if((event.target as HTMLElement).closest("button"))return;
    const workspace=workspaceRef.current;
    if(!workspace)return;
    event.preventDefault();
    const start={x:event.clientX,y:event.clientY,left:panelPos.x,top:panelPos.y};
    const onMove=(next:PointerEvent)=>{
      const maxX=Math.max(8,workspace.clientWidth-panelSize.width-8);
      const maxY=Math.max(8,workspace.clientHeight-panelSize.height-8);
      setPanelPos({
        x:Math.max(8,Math.min(maxX,start.left+next.clientX-start.x)),
        y:Math.max(8,Math.min(maxY,start.top+next.clientY-start.y)),
      });
    };
    const onUp=()=>{
      document.removeEventListener("pointermove",onMove);
      document.removeEventListener("pointerup",onUp);
    };
    document.addEventListener("pointermove",onMove);
    document.addEventListener("pointerup",onUp);
  },[panelPos.x,panelPos.y,panelSize.height,panelSize.width]);
  const startPanelResize=useCallback((event:ReactPointerEvent<HTMLButtonElement>)=>{
    const workspace=workspaceRef.current;
    if(!workspace)return;
    event.preventDefault();
    event.stopPropagation();
    const start={x:event.clientX,y:event.clientY,width:panelSize.width,height:panelSize.height};
    const onMove=(next:PointerEvent)=>{
      const availableWidth=Math.max(300,workspace.clientWidth-panelPos.x-8);
      const availableHeight=Math.max(340,workspace.clientHeight-panelPos.y-8);
      setPanelSize({
        width:Math.max(300,Math.min(availableWidth,start.width+next.clientX-start.x)),
        height:Math.max(340,Math.min(availableHeight,start.height+next.clientY-start.y)),
      });
    };
    const onUp=()=>{
      document.removeEventListener("pointermove",onMove);
      document.removeEventListener("pointerup",onUp);
    };
    document.addEventListener("pointermove",onMove);
    document.addEventListener("pointerup",onUp);
  },[panelPos.x,panelPos.y,panelSize.height,panelSize.width]);
  const isJobActive=activePage==="jobs";
  const jobSections:{key:JobSection;label:string}[]=[{key:"jobs",label:"在招岗位"},{key:"discovery",label:"新岗位发现"},{key:"evolution",label:"岗位能力管理"}];
  return <div className="app-shell">
    <header>
      <div className="brand"><div className="brand-logo"><div className="brand-logo__icon"><svg viewBox="0 0 100 100" fill="none" xmlns="http://www.w3.org/2000/svg"><circle cx="50" cy="30" r="15" fill="#1E3A8A"/><path d="M20 80C20 80 35 60 50 60C65 60 80 80 80 80" stroke="#1E3A8A" strokeWidth="12" strokeLinecap="round"/><path d="M50 60V90" stroke="#1E3A8A" strokeWidth="12" strokeLinecap="round"/></svg></div><div className="brand-logo__text"><strong>TalentMatch</strong><span>智能人才评估系统</span></div></div></div>
      <nav>{nav.map(item=>{if(item.key==="jobs")return <div key="jobs" className="nav-dropdown" ref={jobsMenuRef} onMouseEnter={openJobsMenu} onMouseLeave={scheduleCloseJobsMenu} onFocusCapture={openJobsMenu}><button ref={jobsMenuBtnRef} className={isJobActive?"active":""} aria-haspopup="menu" aria-expanded={jobsMenuOpen} onClick={openJobsMenu}>{item.label}<ChevronDown size={13} className="nav-dropdown__chevron"/></button>{jobsMenuOpen&&<div className="nav-dropdown__menu" role="menu" onMouseEnter={openJobsMenu} onMouseLeave={scheduleCloseJobsMenu}>{jobSections.map(s=><button key={s.key} role="menuitem" className={activeJobSection===s.key?"nav-dropdown__menuitem--active":""} onClick={()=>navigateJobSection(s.key)} aria-label={s.label}>{s.label}{activeJobSection===s.key&&<Check size={13} className="nav-dropdown__check"/>}</button>)}</div>}</div>;if(item.key==="matching")return <div key="matching" className="nav-dropdown" ref={matchingMenuRef} onMouseEnter={openMatchingMenu} onMouseLeave={scheduleCloseMatchingMenu} onFocusCapture={openMatchingMenu}><button ref={matchingMenuBtnRef} className={isMatchingActive?"active":""} aria-haspopup="menu" aria-expanded={matchingMenuOpen} onClick={openMatchingMenu}>{item.label}<ChevronDown size={13} className="nav-dropdown__chevron"/></button>{matchingMenuOpen&&<div className="nav-dropdown__menu" role="menu" onMouseEnter={openMatchingMenu} onMouseLeave={scheduleCloseMatchingMenu}>{matchingSections.map(s=><button key={s.key} role="menuitem" className={matchingTab===s.key?"nav-dropdown__menuitem--active":""} onClick={()=>navigateMatchingTab(s.key)} aria-label={s.label}>{s.label}{matchingTab===s.key&&<Check size={13} className="nav-dropdown__check"/>}</button>)}</div>}</div>;return <button className={activePage===item.key?"active":""} key={item.key} onClick={()=>{if(!authUser&&item.key!=="overview"){loginRedirectTargetRef.current=item.key;setLoginRedirectTarget(item.key);setLoginModalOpen(true);notify("请先登录后查看")}else{handleNavigate(item.key)}}}>{item.label}</button>})}</nav>
      <div className="header-actions"><div className="notification-wrap"><button className="notification-button" aria-label="通知" onClick={()=>{setNoticeOpen(x=>!x);loadNotices(true)}}><Bell/>{unread>0&&<i>{Math.min(unread,99)}</i>}</button>{noticeOpen&&<div className="notification-panel" role="dialog" aria-label="通知面板"><div className="notification-head"><span><b>招聘通知</b><small>面试安排与新简历</small></span><button onClick={()=>setNoticeOpen(false)} aria-label="关闭通知面板"><X/></button></div><div className="notification-list">{notices.length?notices.map(item=>{const target=(item as any).target;return <button key={item.id} onClick={()=>{if(target?.page==="interviews"){if(target.interviewId)sessionStorage.setItem("talentmatch-focus-interview",target.interviewId);setActivePage("interviews");sessionStorage.setItem("talentmatch-activePage","interviews")}else if(item.type==="interview"){if(target?.interviewId)sessionStorage.setItem("talentmatch-focus-interview",target.interviewId);else if((item as any).entityId)sessionStorage.setItem("talentmatch-focus-interview",(item as any).entityId);setActivePage("interviews");sessionStorage.setItem("talentmatch-activePage","interviews")}else{sessionStorage.setItem("talentmatch-open-hr-panel","candidates");if((item as any).entityId)sessionStorage.setItem("talentmatch-focus-entity",(item as any).entityId);setActivePage("jobs");sessionStorage.setItem("talentmatch-activePage","jobs")}setNoticeOpen(false);authFetch(`/api/notifications/${item.id}/read`,{method:"PATCH"}).catch(()=>undefined);loadNotices()}}>{item.type==="interview"?<CalendarDays/>:<FileText/>}<span><b>{item.title}</b><small>{item.detail}</small><time>{new Intl.DateTimeFormat("zh-CN",{month:"2-digit",day:"2-digit",hour:"2-digit",minute:"2-digit",hour12:false}).format(new Date(item.time))}</time></span></button>}):<p>暂时没有新通知</p>}</div></div>}</div>{authUser?<div className="user-menu-wrap" ref={userMenuRef}><button className="user-menu-avatar" aria-label={`用户菜单, ${authUser.name}`} aria-expanded={userMenuOpen} aria-haspopup="true" onClick={()=>setUserMenuOpen(x=>!x)}>{authUser.name[0]}</button>{userMenuOpen&&<div className="user-menu-dropdown"><div className="user-menu-dropdown__info"><span className="user-menu-dropdown__avatar">{authUser.name[0]}</span><div><b>{authUser.name}</b><small>{authUser.email||""}</small></div></div><div className="user-menu-dropdown__divider"/><button className="user-menu-dropdown__logout" onClick={async()=>{setUserMenuOpen(false);await logout();setAuthUser(null);setNotices([]);setUnread(0);setActivePage("overview");sessionStorage.removeItem("talentmatch-activePage");notify("已退出登录")}}><LogOut size={15}/>退出登录</button></div>}</div>:<button className="header-login-btn spring-hover" onClick={()=>setLoginModalOpen(true)}>登录</button>}</div>
    </header>
    {activePage==="overview"?<PlatformPage key="overview" page="overview" onNavigate={handleNavigate} isLoggedIn={!!authUser} activeJobSection={activeJobSection} onJobSectionChange={navigateJobSection} onOpenGraph={name=>{setGraphCandidateName(name);setActivePage("matching");setMatchingTab("graph");sessionStorage.setItem("talentmatch-activePage","matching");sessionStorage.setItem("talentmatch-matchingTab","graph")}}/>:activePage==="interviews"?<AuthGuard required="user" onLoginRequired={()=>{loginRedirectTargetRef.current="interviews";setLoginRedirectTarget("interviews");setLoginModalOpen(true)}}><Suspense fallback={<div className="iv-empty-state" aria-busy="true"><RefreshCw className="spin" /><p>加载中…</p></div>}><InterviewManagement isLoggedIn={!!authUser} currentUserName={authUser?.name} onNavigate={handleNavigate} onFocusInterviewId={()=>sessionStorage.getItem("talentmatch-focus-interview")||undefined}/></Suspense></AuthGuard>:activePage==="development"?<AuthGuard required="user" onLoginRequired={()=>{loginRedirectTargetRef.current="development";setLoginRedirectTarget("development");setLoginModalOpen(true)}}><Suspense fallback={<div className="development-empty" aria-busy="true"><RefreshCw className="spin"/><h2>加载人才培养模块…</h2></div>}><DevelopmentPlans/></Suspense></AuthGuard>:activePage==="matching"?<AuthGuard required="user" onLoginRequired={()=>{loginRedirectTargetRef.current="matching";setLoginRedirectTarget("matching");setLoginModalOpen(true)}}><>
      {matchingTab==="match"?<>
      <main className="match-canvas-layout">
      {/* ════════ Left sidebar — job selector + controls ════════ */}
      <aside className="match-sidebar">
        <div className="match-sidebar__head">
          <h2>候选人画布</h2>
          <span className="match-sidebar__hint">每个卡片可独立选择目标岗位</span>
        </div>
        <div className="match-sidebar__actions">
          <select
            className="match-sidebar__candidate-select"
            value={existingCandidateId}
            onChange={event=>setExistingCandidateId(event.target.value)}
            aria-label="选择已有候选人"
          >
            <option value="">选择已有候选人…</option>
            {existingCandidates.map(item=><option key={item.id} value={item.id}>{item.name||"匿名候选人"}</option>)}
          </select>
          <button className="match-sidebar__add-existing" onClick={addExistingCandidateCard} disabled={!existingCandidateId}>
            <UserRound/> 添加已有
          </button>
          <button className="match-sidebar__add spring-hover" onClick={addCandidateCard}>
            <Plus/> 新建空白
          </button>
        </div>
        <div className="match-sidebar__stats">
          <span>{candidateCards.length} 位候选人</span>
          <span>{candidateCards.filter(c=>c.result).length} 已评估</span>
          {activeCard?.name&&<span className="candidate-chip"><UserRound/>{activeCard.name}</span>}
        </div>
      </aside>

      {/* ════════ Center canvas — draggable cards ════════ */}
      <div className="match-workspace" ref={workspaceRef}>
        {/* ── Top-left job selector ── */}
        <div className="match-workspace__job-selector">
          <BriefcaseBusiness size={14} />
          <span className="match-workspace__job-label">岗位</span>
          <select
            className="match-workspace__job-select"
            value={job.id}
            onChange={event=>{
              const next=jobOptions.find(option=>option.id===event.target.value);
              if(next)selectJob(next);
            }}
            aria-label="画布目标岗位"
          >
            {jobOptions.map(opt=><option key={opt.id} value={opt.id}>{opt.name}</option>)}
          </select>
          {bestMatchCardId && (
            <span className="match-workspace__job-best-badge" title="已自动标出最佳匹配候选人">
              <Sparkles size={12} />
              最佳: {candidateCards.find(c => c.id === bestMatchCardId)?.name || "—"}
            </span>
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
              onEvaluate={evaluateCard}
              onSelect={setActiveResultId}
              isSelected={activeResultId===card.id}
              highlighted={bestMatchCardId===card.id}
              onAutoFillJob={autoFillJob}
              zoom={workspaceZoom}
            />
          ))}
        </div>
        {/* ── Zoom indicator ── */}
        <div className="match-workspace__zoom-badge">
          {Math.round(workspaceZoom * 100)}%
        </div>

        {/* ── Floating clear button (hover to expand upward) ── */}
        <div className="match-workspace__clear-float">
          <div className="match-workspace__clear-menu">
            <button
              type="button"
              className="match-workspace__clear-item"
              onClick={() => { handleClearDrawing(); }}
            >
              <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M3 6h18"/><path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"/></svg>
              <span>清除草稿（不包括文字）</span>
            </button>
            <button
              type="button"
              className="match-workspace__clear-item"
              onClick={() => { handleClearAll(); }}
            >
              <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M3 6h18"/><path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"/><path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"/><line x1="10" y1="11" x2="10" y2="17"/><line x1="14" y1="11" x2="14" y2="17"/></svg>
              <span>清除草稿</span>
            </button>
            <button
              type="button"
              className="match-workspace__clear-item match-workspace__clear-item--danger"
              onClick={() => { handleClearEverything(); }}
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
          >
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M3 6h18"/><path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"/><path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"/></svg>
          </button>
        </div>

      {activeCard?.result&&(panelMinimized?(
          <button className="match-result-panel__minimized" onClick={()=>setPanelMinimized(false)}>
            <span>{activeCard.result.score}</span>
            <strong>{activeCard.name||"匿名候选人"}</strong>
            <small>展开匹配分析</small>
          </button>
        ):(
        <div
          ref={panelRef}
          className="match-result-panel match-result-panel--floating"
          style={{left:panelPos.x,top:panelPos.y,width:panelSize.width,height:panelSize.height}}
        >
          <div className="match-result-panel__header"
            onPointerDown={startPanelDrag}
          >
            <div className="match-result-panel__title">
              <span className="match-result-panel__drag-dots" aria-hidden="true">••••••</span>
              <h2>{activeCard.name||"匿名候选人"}</h2>
              <small>前端匹配分析 · {activeCard.result.score} 分</small>
            </div>
            <div className="match-result-panel__window-actions">
              <button className="match-result-panel__min-btn" onClick={()=>setPanelMinimized(true)} aria-label="缩小结果框" title="缩小结果框"><Minimize2/></button>
              <button className="match-result-panel__close" onClick={()=>setActiveResultId(null)} aria-label="关闭结果面板"><X/></button>
            </div>
          </div>
          <div className="match-result-panel__body">
          <div className="match-result-panel__score">
            <TalentMatchCard
              candidateName={activeCard.name||"匿名候选人"}
              subtitle="匹配分析"
              overallScore={activeCard.result.score}
              matchLevel={activeCard.result.level}
              expandable defaultExpanded={false}
              expandedContent={<div style={{display:"flex",flexDirection:"column",gap:16}}>
                <AIRecommendation text={activeCard.result.level==="卓越匹配"?"候选人的核心技术栈、项目经验与行业背景与目标岗位高度契合，综合能力模型在各项维度上均表现突出。建议优先安排面试。":activeCard.result.level==="优秀匹配"?"候选人在关键技术领域具备扎实基础，多个维度得分均衡。核心技能覆盖岗位要求的绝大部分能力项，建议尽快推进面试流程。":activeCard.result.level==="良好匹配"?"候选人具备岗位所需的基础能力框架，部分关键技能尚有提升空间。建议重点考察候选人的学习能力和成长潜力。":activeCard.result.level==="待观察"?"候选人与目标岗位存在一定差距，核心技能覆盖不足。建议同时关注其他匹配度更高的候选人。":"候选人当前的能力模型与岗位要求存在明显差距。建议暂缓推进或与用人部门沟通调整岗位要求。"}/>
              </div>}
            >
              <div style={{background:"transparent",border:"none",boxShadow:"none",padding:0,backdropFilter:"none",WebkitBackdropFilter:"none"}}>
                <h3 style={{fontFamily:`"SF Pro Display","PingFang SC","Noto Sans SC",sans-serif`,fontWeight:600,fontSize:15,color:"#111827",margin:"0 0 18px"}}>综合匹配得分</h3>
                <div className="score-ring" style={{"--score":`${activeCard.result.score*3.6}deg`} as CSSProperties}>
                  <div>
                    <span style={{fontFamily:`"SF Pro Rounded","JetBrains Mono",monospace`,fontSize:48,fontWeight:800,lineHeight:1,color:"#111827",fontVariantNumeric:"tabular-nums"}}>{activeCard.result.score}</span>
                    <span style={{marginTop:10,color:"#667085",fontSize:14,fontWeight:500}}>{activeCard.result.level}</span>
                  </div>
                </div>
              </div>
            </TalentMatchCard>
            <div className="match-result-panel__radar">
              <h3>能力项匹配度</h3>
              <Radar values={activeCard.result.radar}/>
            </div>
          </div>
          <div className="match-result-panel__details">
            <section>
              <h3>经验匹配</h3>
              <MatchMetricBar label="行业相关性" value={activeCard.result.industry} tone={activeCard.result.industry>=85?"mint":activeCard.result.industry>=70?"cyan":"purple"}/>
              <MatchMetricBar label="职级对标" value={activeCard.result.title} tone={activeCard.result.title>=85?"mint":activeCard.result.title>=70?"cyan":"purple"}/>
            </section>
            <section>
              <h3>技能缺口</h3>
              <div className="match-result-panel__tags">{activeCard.result.gaps.map(g=><span key={g} className="match-result-panel__tag gap">{g}</span>)}</div>
            </section>
            <section>
              <h3>匹配亮点</h3>
              {activeCard.result.strengths.map(s=><p key={s} className="match-result-panel__highlight"><Check/><span>{s}</span></p>)}
            </section>
          </div>
          {/* ── Company Agent Enhanced Scoring ── */}
          <CompanyAgentPanel
            candidateName={activeCard.name || "匿名候选人"}
            resumeText={activeCard.resumeText || ""}
            jobId={job.id}
            jobTitle={jobText.trim()}
            localScore={activeCard.result.score}
            localDimensions={{
              "技术能力": activeCard.result.radar[0],
              "项目经验": activeCard.result.radar[1],
              "团队协作": activeCard.result.radar[2],
              "教育背景": activeCard.result.radar[3],
              "软技能": activeCard.result.radar[4],
            }}
          />
          <button className="match-result-panel__graph" onClick={()=>{const graphCandidate=activeCard.name.trim()||"匿名候选人";setGraphCandidateName(graphCandidate);sessionStorage.setItem("talentmatch-graph-candidate",graphCandidate);localStorage.setItem("talentmatch-graph-candidate",graphCandidate);setMatchingTab("graph");sessionStorage.setItem("talentmatch-matchingTab","graph")}}><UserRound/> 查看人才能力图谱 <ArrowUpRight/></button>
          </div>
          <button
            type="button"
            className="match-result-panel__resize-handle"
            onPointerDown={startPanelResize}
            aria-label="拖动调整结果框大小"
            title="拖动调整结果框大小"
          />
        </div>
      ))}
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
              <span className="fab-progress__text">{fabProgress<40?"识别中…":fabProgress<60?"解析中…":fabProgress<90?"AI提取中…":"完成"}</span>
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
    </></AuthGuard>:<AuthGuard required="user" onLoginRequired={()=>{loginRedirectTargetRef.current=activePage as PageKey|"matching";setLoginRedirectTarget(activePage as PageKey|"matching");setLoginModalOpen(true)}}><PlatformPage key={`${activePage}-${activeJobSection}`} page={activePage} onNavigate={handleNavigate} isLoggedIn={!!authUser} preferredCandidateName={graphCandidateName} activeJobSection={activeJobSection} onJobSectionChange={navigateJobSection} onOpenGraph={name=>{setGraphCandidateName(name);setActivePage("matching");setMatchingTab("graph");sessionStorage.setItem("talentmatch-activePage","matching");sessionStorage.setItem("talentmatch-matchingTab","graph")}}/></AuthGuard>}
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

function Metric({label,value}:{label:string;value:number}){
  return <MatchMetricBar label={label} value={value} tone={value>=85?"mint":value>=70?"cyan":"purple"}/>;
}
