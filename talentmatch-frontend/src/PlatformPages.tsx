import { Fragment, lazy, Suspense, useCallback, useEffect, useRef, useState, type CSSProperties, type RefObject } from "react";
import { useHomeHeroMotion } from "./hooks/useHomeHeroMotion";
import TalentMatchSplash, { isHomeSplashPending, signalHomeReady } from "./components/home/TalentMatchSplash";
import type { PointerEvent as ReactPointerEvent } from "react";
import { Activity, AlertTriangle, ArrowLeft, ArrowUpRight, BriefcaseBusiness, CalendarDays, CalendarPlus, CheckCircle2, ChevronLeft, ChevronRight, CircleAlert, CircleDot, Clock3, Code2, Database, Download, FileText, Flame, GitCompareArrows, GraduationCap, Heart, Info, Layers, Lock, Mail, MapPin, Megaphone, Palette, Phone, Plus, RefreshCw, Route, Search, Settings2, ShieldCheck, ShieldAlert, SlidersHorizontal, Sparkles, Star, Trash2, TrendingUp, UserRound, X } from "lucide-react";
import { authJson, publicJson, getToken, isLoggedIn as checkLoggedIn } from "./auth";
import SplitText from "./components/ui/SplitText";
import JobSectionHeader from "./components/job/JobSectionHeader";
import CompetitionErrorBoundary from "./components/competition/CompetitionErrorBoundary";
import AddJobButton from "./components/job/AddJobButton";
import { CandidateAvatar } from "./components/common/CandidateAvatar";
import { lockAssessmentToCoverage, UNIFIED_RADAR_LABELS, unifiedRadarValues } from "../match-engine";
import { RECOMMEND_MIN_SCORE, assessmentToJobFit, coverageToJobFit, graphGapLabels, padGraphJobFits, type GraphJobFit } from "../graph-job-fit";

const CompetitionDiscovery = lazy(() => import("./components/competition/CompetitionDiscovery"));
const RoleCapabilityGraph = lazy(() => import("./components/job/RoleCapabilityGraph"));
const CompetitionRoleWorkspace = lazy(() => import("./components/competition/CompetitionRoleWorkspace"));

export type PageKey="overview"|"unified"|"graph"|"compare"|"evolution"|"jobs"|"favorites"|"about"|"capability"|"interviews"|"development";
type Json=Record<string,any>;
type JobRow={id:string;name:string;company?:string;city?:string;description?:string;summary?:string;requirement?:string;sourceUrl?:string;type?:string;skills?:string[];salary?:string;score?:number;updatedAt?:string;source?:string};
type AssessmentRow={id:string;candidateId?:string;candidateName?:string;jobId?:string;jobTitle?:string;score:number;matchLevel:string;createdAt:string;skillGaps?:string[];highlights?:string[];radar?:{technical?:number;experience?:number;collaboration?:number;education?:number;softSkills?:number};experienceMatch?:{relevance?:number;alignment?:number};matching?:{score?:number;scoreLocked?:boolean;matchedSkills?:Array<{skill:string;kind?:string;dimension?:string}>;dimensionCoverage?:Array<{dimension:string;score:number}>};scoreLocked?:boolean};
type CandidateRow={id:string;name:string;email?:string;phone?:string;stage:string;createdAt:string;skills?:string[];experienceYears?:number;education?:string;projectScore?:number;collaborationScore?:number;profileText?:string;avatar?:string;latestAssessment?:AssessmentRow;jobFits?:GraphJobFit[];recommendedJobs?:Array<{jobId:string;jobTitle:string;score:number}>;assessments?:AssessmentRow[]};
type InterviewRow={id:string;candidateId:string;candidateName:string;jobTitle:string;scheduledAt:string;interviewer:string;location?:string;tags?:string[];notes?:string;status:string};
type HomeShowcase={
  overview:{jobs:number;sources:number;roles:number;locations:number;averageQuality:number;highQualityRate:number;graphNodes:number;graphEdges:number;updatedAt:string};
  topSkills:{name:string;count:number}[];
  sources:{name:string;count:number}[];
};

const meta:Record<PageKey,{eyebrow:string;title:string;desc:string}>={
  overview:{eyebrow:"HOME",title:"主页",desc:"集中查看在招岗位、候选人评估与近期招聘进展。"},
  jobs:{eyebrow:"JOB MANAGEMENT",title:"岗位管理",desc:"管理当前招聘岗位、核心要求和候选人匹配进度。"},
  graph:{eyebrow:"TALENT CAPABILITY GRAPH",title:"人才能力图谱",desc:"人岗匹配模块：拖动和点击能力节点，查看候选人的能力、缺口与岗位适配关系。"},
  compare:{eyebrow:"CANDIDATE COMPARISON",title:"候选人横向对比",desc:"从技能、经验、学历、项目与协作能力比较两位候选人的优势和短板。"},
  unified:{eyebrow:"ASSESSMENT RESULTS",title:"候选人评估结果",desc:"查看真实评估记录，辅助候选人筛选和面试决策。"},
  favorites:{eyebrow:"FAVORITE TALENTS",title:"特别关注",desc:"集中跟进重点候选人的档案、匹配结果与人才能力图谱。"},
  evolution:{eyebrow:"RECRUITMENT INSIGHTS",title:"招聘趋势洞察",desc:"按时间区间查看岗位热度及关键技能的演变。"},
  interviews:{eyebrow:"INTERVIEW MANAGEMENT",title:"面试管理",desc:"集中管理面试安排、候选人跟进、面试状态与标签，支持日历、列表和看板视图。"},
  development:{eyebrow:"TALENT DEVELOPMENT",title:"人才培养",desc:"把人岗评估与面试差距转化为可跟踪、可复评的人才培养方案。"},
  about:{eyebrow:"ABOUT TALENTMATCH",title:"关于本项目",desc:"了解系统如何连接岗位采集、人才评估、能力图谱、向量检索与招聘趋势。"},
  capability:{eyebrow:"JOB CAPABILITY GRAPH",title:"岗位能力图谱",desc:"展示岗位—技能点—能力维度的全景关系图谱，支持技术栈、级别与版本筛选。"},
};
const fallbackJobs:JobRow[]=[
  {id:"backend",name:"高级后端工程师",company:"核心技术部",city:"上海",type:"社会招聘",salary:"30K-45K",skills:["Java","Go","分布式架构"],description:"负责高并发核心服务的架构设计、研发和稳定性建设。",score:92},
  {id:"ai",name:"AI 算法工程师",company:"人工智能中心",city:"深圳",type:"社会招聘",salary:"35K-55K",skills:["Python","LLM","RAG"],description:"负责大模型应用、智能评估算法和知识检索能力建设。",score:89},
  {id:"frontend",name:"资深前端工程师",company:"产品研发部",city:"北京",type:"社会招聘",salary:"28K-42K",skills:["React","TypeScript","可视化"],description:"负责企业级招聘产品前端架构与数据可视化体验。",score:86},
  {id:"product",name:"高级产品经理",company:"招聘产品部",city:"杭州",type:"社会招聘",salary:"25K-38K",skills:["产品规划","数据分析","AI产品"],description:"负责智能招聘产品规划、需求分析和跨团队交付。",score:83},
];
const timeText=(date=new Date())=>new Intl.DateTimeFormat("zh-CN",{month:"2-digit",day:"2-digit",hour:"2-digit",minute:"2-digit",hour12:false}).format(date).replace("/","-");

/**
 * Unified authenticated JSON request.
 *
 * All /api/* calls (local Express or proxy to FastAPI/Java) go through
 * authJson() which automatically injects the Bearer token from localStorage.
 * On 401 the token is cleared and an auth:session-expired event is dispatched.
 *
 * Public endpoints (demo, preview) should use publicJson() directly.
 */
async function json(url:string,options?:RequestInit):Promise<any>{
  // Market trend series is public demo data — do not attach a stale JWT
  // (a 401 would clear the whole session and hide this page).
  if(url.startsWith("/api/trends")) return publicJson(url, options);
  return authJson(url, options);
}
function postDebugSession(hypothesisId:string,location:string,message:string,data:Record<string,unknown>){
  const payload={sessionId:"21fbcb",runId:"post-fix",hypothesisId,location,message,data,timestamp:Date.now()};
  fetch("/api/_debug-session",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload)}).catch(()=>{});
}
function alignedAssessment(assessment?:AssessmentRow|null):AssessmentRow|undefined{
  if(!assessment)return undefined;
  const coverage=assessment.matching;
  if(!coverage||typeof coverage.score!=="number")return assessment;
  const radarOff=Number(assessment.radar?.technical)!==Number(coverage.score);
  const matchOff=Number(assessment.experienceMatch?.relevance)!==Number(coverage.score);
  if(!radarOff&&!matchOff)return assessment;
  return lockAssessmentToCoverage(assessment, coverage as any) as AssessmentRow;
}
function normalizeJobs(data:any):JobRow[]{const rows=Array.isArray(data)?data:data?.jobs||data?.items||data?.data||[];return rows.map((x:any,i:number)=>{const salary=x.salary||x.salary_text||(x.salary_min||x.salary_max?[x.salary_min?`${x.salary_min}`:"",x.salary_max?`${x.salary_max}`:""].filter(Boolean).join("-"):"面议");return {id:String(x.id||x.postId||i),name:x.name||x.title||`招聘岗位 ${i+1}`,company:x.company||x.company_name||x.department||"招聘团队",city:x.city||"不限",type:x.type||x.industry||x.source||"社会招聘",salary,skills:x.skills||x.requirements||[],summary:x.summary||"",description:x.description||x.responsibility||x.summary||"暂无岗位说明",requirement:typeof x.requirement==="string"?x.requirement:"",sourceUrl:x.sourceUrl||x.source_url||"",updatedAt:x.updatedAt||x.published_at||x.collected_at,score:Number(x.score||x.matchRate||Math.max(70,92-i%8*3))}})}
function HomeDataShowcaseSection({data}:{data:HomeShowcase|null}){
  if(!data)return null;
  return <section className="home-section home-data-showcase" aria-labelledby="home-data-showcase-title">
    <div className="home-section__head">
      <div><p className="home-section__head-label">Verified Data Assets</p><h2 className="home-section__head-title" id="home-data-showcase-title">真实数据能力</h2></div>
      <span className="home-data-showcase__updated"><CheckCircle2 size={13}/>聚合统计 · 不包含候选人隐私</span>
    </div>
    <div className="home-data-showcase__metrics">
      <article><BriefcaseBusiness/><span>真实岗位数据</span><strong>{data.overview.jobs.toLocaleString()}</strong><small>来自公开招聘渠道的结构化岗位</small></article>
      <article><Route/><span>标准岗位族</span><strong>{data.overview.roles.toLocaleString()}</strong><small>支持跨来源聚合与趋势分析</small></article>
      <article><CircleDot/><span>知识图谱关系</span><strong>{data.overview.graphEdges.toLocaleString()}</strong><small>{data.overview.graphNodes.toLocaleString()} 个岗位与技能节点</small></article>
      <article><ShieldAlert/><span>高质量数据</span><strong>{data.overview.highQualityRate.toLocaleString()}%</strong><small>质量等级 A/B 的岗位记录占比</small></article>
    </div>
    <div className="home-data-showcase__detail-grid">
      <article className="home-data-showcase__panel">
        <header><div><span>技能需求画像</span><h3>招聘市场热门技能</h3></div><Sparkles/></header>
        <div className="home-data-showcase__skills">
          {data.topSkills.slice(0,6).map((item,index)=>{
            const maxCount=data.topSkills[0]?.count||1;
            return <div className="home-data-showcase__skill" key={item.name}>
              <div><b>{String(index+1).padStart(2,"0")}</b><span>{item.name}</span><strong>{item.count.toLocaleString()}</strong></div>
              <i><span style={{width:`${Math.max(8,Math.round(item.count/maxCount*100))}%`}}/></i>
            </div>
          })}
        </div>
      </article>
      <article className="home-data-showcase__panel home-data-showcase__panel--sources">
        <header><div><span>可信数据来源</span><h3>{data.overview.sources} 个官方招聘渠道</h3></div><CheckCircle2/></header>
        <p>数据经过采集、清洗、岗位归一、技能抽取和质量评分后进入检索与知识图谱链路。</p>
        <div className="home-data-showcase__source-list">
          {data.sources.map(item=><div key={item.name}><span>{item.name}</span><strong>{item.count.toLocaleString()} 条</strong></div>)}
        </div>
        <footer><span>平均质量分 <b>{data.overview.averageQuality}</b></span><span>地点覆盖 <b>{data.overview.locations}</b></span></footer>
      </article>
    </div>
  </section>;
}

function HomeChapterMarker({index,label}:{index:string;label:string}){
  return <div className="home-cinematic-chapter" data-home-chapter aria-hidden="true">
    <i/>
    <span>{index}</span>
    <b>{label}</b>
  </div>;
}

function HomeEditorialIntro({
  heroRef,
  jobCount,
  liveCount,
}:{
  heroRef:RefObject<HTMLElement|null>;
  jobCount?:number;
  liveCount?:number;
}){
  const displayJobs=jobCount?.toLocaleString()||"546";
  return <section className="home-editorial-hero home-cinematic-hero" ref={heroRef} aria-labelledby="home-editorial-title">
    <div className="home-cinematic-hero__copy">
      <p className="home-editorial-hero__kicker" data-home-reveal>TALENT INTELLIGENCE PLATFORM</p>
      <h1 className="home-editorial-hero__title" id="home-editorial-title" aria-label="找到更合适的人，做出更清晰的判断">
        <span data-hero-line>找到更合适的人，</span>
        <span data-hero-line>做出更清晰的判断</span>
      </h1>
      <div className="home-editorial-hero__copy" data-home-reveal>
        <p>连接岗位、技能与候选人，<br/>让招聘决策更快、更准、更可解释。</p>
      </div>
      <span className="home-editorial-hero__index" aria-hidden="true"><i/>01 / 05</span>
    </div>

    <HomeChapterMarker index="01" label="OPENING"/>

    <div className="home-cinematic-hero__mosaic" data-hero-photo aria-label="TalentMatch 招聘洞察、岗位能力图谱与候选人评估界面">
      <figure className="home-cinematic-tile home-cinematic-tile--trend" data-hero-tile>
        <img src="/hero/recruitment-insights.png" alt="招聘趋势洞察界面" draggable="false"/>
        <figcaption>招聘趋势</figcaption>
      </figure>
      <div className="home-cinematic-tile home-cinematic-tile--live" data-hero-tile>
        <BriefcaseBusiness aria-hidden="true"/>
        <span>实时机会</span>
        <strong>{liveCount===undefined?"—":liveCount.toLocaleString()}</strong>
        <small>个在招岗位</small>
      </div>
      <figure className="home-cinematic-tile home-cinematic-tile--pattern" data-hero-tile aria-hidden="true">
        <img src="/splash/talentmatch-editorial-collage-v1.png" alt=""/>
      </figure>
      <figure className="home-cinematic-tile home-cinematic-tile--graph" data-hero-tile>
        <img src="/hero/capability-graph.png" alt="岗位能力图谱界面" draggable="false"/>
        <figcaption>岗位能力图谱</figcaption>
      </figure>
      <div className="home-cinematic-tile home-cinematic-tile--metric" data-hero-tile>
        <span>从真实岗位开始</span>
        <strong>{displayJobs}</strong>
        <small>公开招聘数据经采集、清洗、归一与质量评分后进入分析链路。</small>
      </div>
      <figure className="home-cinematic-tile home-cinematic-tile--assessment" data-hero-tile>
        <img src="/hero/assessment-results.png" alt="候选人评估结果界面" draggable="false"/>
        <figcaption>候选人评估</figcaption>
      </figure>
    </div>

    <div className="home-cinematic-hero__next" aria-hidden="true">
      <span>02</span><b>VERIFIED DATA</b><i>SCROLL TO EXPLORE</i>
    </div>
  </section>;
}

function HomeEditorialMetrics({data,loading}:{data:HomeShowcase|null;loading:boolean}){
  const overview=data?.overview;
  const jobs=overview?.jobs;
  const metrics=[
    {label:"标准岗位族",value:overview?.roles},
    {label:"知识图谱关系",value:overview?.graphEdges},
    {label:"平均匹配度",value:87,suffix:"%",accent:true},
    {label:"高质量数据",value:overview?.highQualityRate,suffix:"%",accent:true},
  ];
  const renderValue=(value:number|undefined,suffix="")=>value===undefined?"—":`${value.toLocaleString()}${suffix}`;
  return <section className="home-editorial-metrics" id="home-real-data" aria-labelledby="home-real-data-title" aria-busy={loading}>
    <HomeChapterMarker index="02" label="VERIFIED DATA"/>
    <div className="home-editorial-metrics__watermark" aria-hidden="true">{jobs===undefined?"—":jobs.toLocaleString()}</div>
    <div className="home-editorial-metrics__content">
      <div className="home-editorial-metrics__heading" data-home-reveal>
        <p>VERIFIED RECRUITMENT DATA</p>
        <h2 id="home-real-data-title">从 <strong>{jobs===undefined?"—":jobs.toLocaleString()}</strong> 个真实岗位开始</h2>
        <span>{data?"公开招聘数据经采集、清洗、归一与质量评分后进入分析链路。":"正在连接真实招聘数据…"}</span>
      </div>
      <div className="home-editorial-metrics__row">
        {metrics.map(item=><article className={item.accent?"is-accent":""} key={item.label} data-home-reveal>
          <strong>{renderValue(item.value,item.suffix)}</strong>
          <span>{item.label}</span>
        </article>)}
      </div>
    </div>
  </section>;
}

function HomeEditorialProductStory({
  isLoggedIn,
  onNavigate,
}:{
  isLoggedIn:boolean;
  onNavigate?:(page:PageKey|"matching")=>void;
}){
  const openPage=(page:PageKey|"matching")=>{
    if(isLoggedIn)onNavigate?.(page);
    else window.dispatchEvent(new CustomEvent("auth:open-login"));
  };
  return <section className="home-editorial-story" aria-labelledby="home-product-story-title">
    <HomeChapterMarker index="03" label="PRODUCT PREVIEW"/>
    <div className="home-editorial-story__copy" data-home-reveal>
      <p className="home-editorial-story__eyebrow">INSIGHT-DRIVEN RECRUITMENT</p>
      <h2 id="home-product-story-title">把复杂的招聘信息，<br/>整理成 HR 能直接使用的答案</h2>
      <p className="home-editorial-story__lead">不是堆叠更多报表，而是把市场变化、岗位要求与候选人证据放在同一条决策链路里。</p>
      <div className="home-editorial-story__links" aria-label="平台核心能力">
        <button onClick={()=>openPage("evolution")}><TrendingUp/><span><b>市场趋势</b><small>掌握岗位供需变化</small></span><ArrowUpRight/></button>
        <button onClick={()=>openPage("capability")}><Route/><span><b>岗位能力图谱</b><small>连接岗位、技能与能力</small></span><ArrowUpRight/></button>
        <button onClick={()=>openPage("unified")}><UserRound/><span><b>人岗评估</b><small>解释候选人匹配依据</small></span><ArrowUpRight/></button>
      </div>
      <button className="home-editorial-button home-editorial-button--primary home-editorial-story__cta" onClick={()=>openPage("jobs")}>
        查看平台能力 <ArrowUpRight/>
      </button>
    </div>
    <div className="home-editorial-story__collage" aria-label="TalentMatch 产品界面预览">
      <figure className="home-editorial-shot home-editorial-shot--pattern" data-collage="left" aria-hidden="true">
        <img src="/splash/talentmatch-editorial-collage-v1.png" alt=""/>
      </figure>
      <figure className="home-editorial-shot home-editorial-shot--trend" data-collage="right">
        <img src="/hero/recruitment-insights.png" alt="招聘趋势洞察页面" loading="lazy"/>
        <figcaption><span>01</span> 招聘趋势</figcaption>
      </figure>
      <figure className="home-editorial-shot home-editorial-shot--graph" data-collage="left">
        <img src="/hero/capability-graph.png" alt="岗位能力图谱页面" loading="lazy"/>
        <figcaption><span>02</span> 岗位能力图谱</figcaption>
      </figure>
      <figure className="home-editorial-shot home-editorial-shot--assessment" data-collage="right">
        <img src="/hero/assessment-results.png" alt="候选人评估结果页面" loading="lazy"/>
        <figcaption><span>03</span> 人岗评估</figcaption>
      </figure>
    </div>
  </section>;
}

function HomeEditorialJobs({
  jobs,
  loading,
  isLoggedIn,
  onNavigate,
  onOpenJob,
  onAddJob,
}:{
  jobs:JobRow[];
  loading:boolean;
  isLoggedIn:boolean;
  onNavigate?:(page:PageKey|"matching")=>void;
  onOpenJob:(job:JobRow)=>void;
  onAddJob?:()=>void;
}){
  type JobCategory="recommended"|"technology"|"product"|"data"|"operations"|"support";
  const categories:Array<{key:JobCategory;label:string;caption:string;icon:typeof Flame}>=[
    {key:"recommended",label:"推荐岗位",caption:"全部在招机会",icon:Flame},
    {key:"technology",label:"技术研发",caption:"工程与架构",icon:Code2},
    {key:"product",label:"产品设计",caption:"产品与体验",icon:Palette},
    {key:"data",label:"数据智能",caption:"数据与算法",icon:Database},
    {key:"operations",label:"市场运营",caption:"增长与业务",icon:Megaphone},
    {key:"support",label:"职能支持",caption:"组织与运营",icon:Settings2},
  ];
  const [activeCategory,setActiveCategory]=useState<JobCategory>("recommended");
  const [sectionInView,setSectionInView]=useState(false);
  const [titleReady,setTitleReady]=useState(false);
  const [fanCollapsed,setFanCollapsed]=useState(false);
  const sectionRef=useRef<HTMLElement|null>(null);
  const fanRef=useRef<HTMLDivElement|null>(null);
  useEffect(()=>{
    const section=sectionRef.current;
    const title=fanRef.current;
    if(!section||!title)return;
    let revealTimer:ReturnType<typeof setTimeout>|null=null;
    const sectionObserver=new IntersectionObserver(([entry])=>{
      setSectionInView(entry.isIntersecting);
      if(!entry.isIntersecting){
        setTitleReady(false);
        setFanCollapsed(false);
      }
    },{threshold:.01,rootMargin:"-76px 0px -4% 0px"});
    const titleObserver=new IntersectionObserver(([entry])=>{
      if(entry.isIntersecting){
        if(revealTimer)clearTimeout(revealTimer);
        revealTimer=setTimeout(()=>setTitleReady(true),220);
      }else if(entry.boundingClientRect.top>window.innerHeight){
        setTitleReady(false);
      }
    },{threshold:.01,rootMargin:"0px 0px -45% 0px"});
    sectionObserver.observe(section);
    titleObserver.observe(title);
    return()=>{
      sectionObserver.disconnect();
      titleObserver.disconnect();
      if(revealTimer)clearTimeout(revealTimer);
    };
  },[]);
  const classifyJob=(item:JobRow):JobCategory=>{
    const title=(item.name||"").toLowerCase();
    const text=[item.name,item.type,item.description,item.summary,...(item.skills||[])].filter(Boolean).join(" ").toLowerCase();
    if(/算法|数据|ai|人工智能|机器学习|分析师/.test(title))return "data";
    if(/产品|设计|交互|视觉|用户体验|ui|ux/.test(title))return "product";
    if(/市场|运营|销售|商务|增长|品牌|内容|客户/.test(title))return "operations";
    if(/人力|招聘|行政|财务|法务|采购|项目管理|职能/.test(title))return "support";
    if(/llm|python|数据建模|数据仓库|机器学习/.test(text))return "data";
    return "technology";
  };
  const availableJobs=jobs.filter(item=>item.name?.trim());
  const filteredJobs=activeCategory==="recommended"?availableJobs:availableJobs.filter(item=>classifyJob(item)===activeCategory);
  const visibleJobs=filteredJobs.slice(0,10);
  const categoryCount=(key:JobCategory)=>key==="recommended"?availableJobs.length:availableJobs.filter(item=>classifyJob(item)===key).length;
  const fanCategories=categories.filter(item=>item.key==="recommended"||categoryCount(item.key)>0).reverse();
  const fanSegmentAngle=90/fanCategories.length;
  const fanBackground=`conic-gradient(from 0deg at 0 100%, ${fanCategories.map((item,index)=>{
    const start=index*fanSegmentAngle;
    const end=(index+1)*fanSegmentAngle;
    const segmentEnd=Math.max(start,end-1.2);
    return `#f1f5f9 ${start}deg ${segmentEnd}deg, #ffffff ${segmentEnd}deg ${end}deg`;
  }).join(", ")}, transparent 90deg)`;
  const activeFanIndex=Math.max(0,fanCategories.findIndex(item=>item.key===activeCategory));
  const activeFanStart=activeFanIndex*fanSegmentAngle;
  const activeFanEnd=(activeFanIndex+1)*fanSegmentAngle-1.2;
  const activeFanMiddle=(activeFanIndex+.5)*fanSegmentAngle*Math.PI/180;
  const activeFanBackground=`conic-gradient(from 0deg at 0 100%, transparent 0deg ${activeFanStart}deg, #1d61f2 ${activeFanStart}deg, #4f8cf4 ${activeFanEnd}deg, transparent ${activeFanEnd}deg 90deg)`;
  const activeFanMarker=`conic-gradient(from 0deg at 0 100%, transparent 0deg ${activeFanStart+.8}deg, #8ec5ff ${activeFanStart+.8}deg ${Math.max(activeFanStart+.8,activeFanEnd-.8)}deg, transparent ${Math.max(activeFanStart+.8,activeFanEnd-.8)}deg 90deg)`;
  const activeFanX=Math.sin(activeFanMiddle)*9;
  const activeFanY=-Math.cos(activeFanMiddle)*9;
  const fanInScope=sectionInView&&titleReady;
  return <section className="home-editorial-jobs" ref={sectionRef} aria-labelledby="home-editorial-jobs-title" aria-busy={loading}>
    <HomeChapterMarker index="04" label="LIVE OPPORTUNITIES"/>
    <div className="home-editorial-jobs__intro" data-home-reveal>
      <div>
        <p>LIVE OPPORTUNITIES · {String(availableJobs.length).padStart(2,"0")}</p>
        <h2 id="home-editorial-jobs-title">从职能出发，<br/>找到真正合适的机会</h2>
      </div>
      <span>从真实招聘来源同步岗位职责、城市、技能与薪资信息，让候选人评估从明确需求开始。</span>
    </div>
    <div className="home-editorial-jobs__workspace" ref={fanRef}>
      <div className={`home-job-fan${fanInScope&&!fanCollapsed?" is-visible":""}${fanCollapsed?" is-collapsed":""}`}>
        <nav
          className="home-job-fan__pie"
          aria-label="岗位职能分类"
          data-active={activeCategory}
          style={{
            "--fan-background":fanBackground,
            "--fan-active-background":activeFanBackground,
            "--fan-marker-background":activeFanMarker,
            "--fan-active-x":`${activeFanX}px`,
            "--fan-active-y":`${activeFanY}px`,
          } as CSSProperties}
        >
          {fanCategories.map(({key,label,icon:Icon},index)=>{
            const middleAngle=(index+.5)*fanSegmentAngle*Math.PI/180;
            const labelRadius=214;
            const labelLeft=Math.sin(middleAngle)*labelRadius-59;
            const labelBottom=Math.cos(middleAngle)*labelRadius-21;
            const sectorStart=index*fanSegmentAngle;
            const sectorEnd=(index+1)*fanSegmentAngle;
            const sectorAngles=Array.from({length:7},(_,pointIndex)=>sectorStart+(sectorEnd-sectorStart)*pointIndex/6);
            const fanPoint=(angle:number,radius:number)=>{
              const radians=angle*Math.PI/180;
              return `${(Math.sin(radians)*radius).toFixed(2)}% ${(100-Math.cos(radians)*radius).toFixed(2)}%`;
            };
            const sectorClip=`polygon(${[
              ...sectorAngles.map(angle=>fanPoint(angle,100)),
              ...sectorAngles.slice().reverse().map(angle=>fanPoint(angle,33)),
            ].join(",")})`;
            return <button
              key={key}
              className={activeCategory===key?"is-active":""}
              aria-pressed={activeCategory===key}
              onClick={()=>setActiveCategory(key)}
              style={{
                left:`${labelLeft}px`,
                bottom:`${labelBottom}px`,
                "--i":index,
                "--label-active-x":activeCategory===key?`${activeFanX}px`:"0px",
                "--label-active-y":activeCategory===key?`${activeFanY}px`:"0px",
                "--sector-hit-left":`${-labelLeft}px`,
                "--sector-hit-bottom":`${-labelBottom}px`,
                "--sector-hit-clip":sectorClip,
                "--label-angle":`${-(90-(index+.5)*fanSegmentAngle)}deg`,
              } as CSSProperties}
            >
              <span className="home-job-fan__label-content">
                <Icon aria-hidden="true"/>
                <span>{label}</span>
                <b>{String(categoryCount(key)).padStart(2,"0")}</b>
              </span>
            </button>;
          })}
          <span className="home-job-fan__cutout" aria-hidden="true"/>
          <button className="home-job-fan__hub" type="button" aria-label="收起岗位分类" onClick={()=>setFanCollapsed(true)}>
            <span className="home-job-fan__hub-icon"><BriefcaseBusiness/></span>
          </button>
        </nav>
      </div>
      <button
        className={`home-job-fan__restore${fanInScope&&fanCollapsed?" is-visible":""}`}
        type="button"
        aria-label="展开岗位分类"
        onClick={()=>setFanCollapsed(false)}
      >
        <BriefcaseBusiness/><span>岗位分类</span><ChevronRight/>
      </button>
      <div className="home-editorial-jobs__results">
        <header aria-label={`${categories.find(item=>item.key===activeCategory)?.label ?? "岗位"}列表`}>
          <p>显示 {visibleJobs.length} / {filteredJobs.length}</p>
        </header>
        <div className="home-editorial-jobs__list all-jobs-grid">
          {loading&&!visibleJobs.length?<div className="home-editorial-jobs__empty">正在同步真实岗位…</div>:
          visibleJobs.length?visibleJobs.map((item,index)=><button className="priority-job-card" key={item.id} onClick={()=>onOpenJob(item)} data-home-reveal>
            <span className="priority-job-card__watermark" aria-hidden="true">{String(index+1).padStart(2,"0")}</span>
            <div className="priority-job-card__top">
              <span className="priority-job-card__location"><MapPin size={12}/>{item.city||"不限"}</span>
              <span className="priority-job-card__score">{item.score||85}分</span>
            </div>
            <div className="priority-job-card__content">
              <h3 className="priority-job-card__name">{item.name}</h3>
              <p className="priority-job-card__desc">{item.description||item.summary||"查看岗位职责、能力要求与匹配依据。"}</p>
            </div>
            <div className="priority-job-card__bottom">
              <span className="priority-job-card__company">{item.company||"招聘团队"}</span>
              <span className="priority-job-card__detail">查看详情 <ArrowUpRight size={12}/></span>
            </div>
          </button>):<div className="home-editorial-jobs__empty">该分类下暂时没有岗位，试试其他职能分类。</div>}
          {isLoggedIn&&onAddJob&&<button className="home-editorial-jobs__add" onClick={onAddJob}>
            <Plus/><span><strong>添加新岗位</strong><small>补充团队正在招聘的岗位</small></span><ArrowUpRight/>
          </button>}
        </div>
      </div>
    </div>
  </section>;
}

/* ==========================================================================
   HOMEPAGE — Premium Executive Dashboard
   ========================================================================== */
function HomePage({onNavigate,isLoggedIn}:{onNavigate?:(page:PageKey|"matching")=>void;isLoggedIn:boolean}){
  const [remoteJobs,setRemoteJobs]=useState<JobRow[]>([]);const [localJobs,setLocalJobs]=useState<JobRow[]>([]);const [total,setTotal]=useState(0);const [candidates,setCandidates]=useState<CandidateRow[]>([]);const [interviews,setInterviews]=useState<InterviewRow[]>([]);const [assessments,setAssessments]=useState<AssessmentRow[]>([]);const [updated,setUpdated]=useState(timeText());const [adding,setAdding]=useState(false);const [selected,setSelected]=useState<JobRow|null>(null);
  /* ── Motion & loading state ── */
  const heroRef = useRef<HTMLElement | null>(null);
  const [dataLoading, setDataLoading] = useState(true);
  const [showSkeleton, setShowSkeleton] = useState(false);
  const [splashReady, setSplashReady] = useState(() => !isHomeSplashPending());
  // Always hold homepage until first successful data paint — including logged-in
  // users who skip splash. Revealing early showed "0 / 正在加载" + hero motion
  // (looked like a stuck load with content shifting).
  const splashPendingAtMountRef = useRef(isHomeSplashPending());
  const [homeReveal, setHomeReveal] = useState(false);
  const skeletonTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const finishTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const dataLoadedRef = useRef(false);
  const loadGenRef = useRef(0);
  useEffect(()=>{
    if(splashReady)return;
    const onDone=()=>setSplashReady(true);
    window.addEventListener("talentmatch:splash-done",onDone);
    return()=>window.removeEventListener("talentmatch:splash-done",onDone);
  },[splashReady]);
  useHomeHeroMotion(heroRef, isLoggedIn, splashReady && homeReveal);
  /* ── Demo state (unauthenticated) ── */
  const [demoJobs,setDemoJobs]=useState<JobRow[]>([]);const [demoLoaded,setDemoLoaded]=useState(false);
  const [homeShowcase,setHomeShowcase]=useState<HomeShowcase|null>(null);
  const finishLoading = (gen:number) => {
    if (gen !== loadGenRef.current) return;
    if (skeletonTimerRef.current) { clearTimeout(skeletonTimerRef.current); skeletonTimerRef.current = null; }
    if (!dataLoadedRef.current) {
      if (finishTimerRef.current) { clearTimeout(finishTimerRef.current); }
      finishTimerRef.current = setTimeout(() => {
        if (gen !== loadGenRef.current) return;
        setDataLoading(false);
        dataLoadedRef.current = true;
        setHomeReveal(true);
        finishTimerRef.current = null;
      }, 200);
    }
    setShowSkeleton(false);
  };
  const load=async(gen:number)=>{try{const [jobResult,hrResult,assessResult,showcaseResult]=await Promise.allSettled([json("/api/platform/storage/api/search/jobs?page=1&page_size=6"),json("/api/hr/state"),json("/api/assessments"),publicJson("/api/platform/storage",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({url:"/api/home/showcase",method:"GET"})})]);if(gen!==loadGenRef.current)return;const hr=hrResult.status==="fulfilled"?hrResult.value:{candidates:[],interviews:[],jobs:[]};if(jobResult.status==="fulfilled"){setRemoteJobs(normalizeJobs(jobResult.value));setTotal(Number(jobResult.value.total||0))}else{setTotal(-1)};setLocalJobs((hr.jobs||[]).map((x:any)=>({...x,name:x.name||x.title})));setCandidates(hr.candidates||[]);setInterviews(hr.interviews||[]);if(assessResult.status==="fulfilled")setAssessments(assessResult.value.items||[]);if(showcaseResult.status==="fulfilled")setHomeShowcase(showcaseResult.value as HomeShowcase);setUpdated(timeText())}catch(e){console.error("HomePage load error:",e);if(gen===loadGenRef.current)setTotal(-1)}finally{finishLoading(gen)}};
  /* ── Demo data loader — public, no auth ── */
  /* Public demo endpoints — no auth required; only curated jobs and aggregate statistics are exposed. */
  const loadDemo=async(gen:number)=>{
    try{
      const [jobsResult,showcaseResult]=await Promise.allSettled([
        publicJson("/api/platform/storage",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({url:"/api/home/demo-jobs",method:"GET"})}),
        publicJson("/api/platform/storage",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({url:"/api/home/showcase",method:"GET"})}),
      ]);
      if(gen!==loadGenRef.current)return;
      if(jobsResult.status==="fulfilled")setDemoJobs(normalizeJobs(jobsResult.value));
      if(showcaseResult.status==="fulfilled")setHomeShowcase(showcaseResult.value as HomeShowcase);
      setDemoLoaded(true);
    }catch{if(gen===loadGenRef.current)setDemoLoaded(true)}finally{finishLoading(gen)}
  };
  // Signal splash only after homeReveal has committed to the DOM, avoiding a
  // blank frame where splash unmounted but is-awaiting-data was still applied.
  useEffect(()=>{
    if(!homeReveal)return;
    if(!splashPendingAtMountRef.current)return;
    signalHomeReady();
  },[homeReveal]);
  useEffect(()=>{
    if(!splashReady)return;
    const gen=++loadGenRef.current;
    dataLoadedRef.current = false;
    setDataLoading(true);
    setHomeReveal(false);
    // Show skeleton only if loading takes >180ms after splash is gone
    skeletonTimerRef.current = setTimeout(() => { setShowSkeleton(true); }, 180);
    if(isLoggedIn){load(gen)}else{loadDemo(gen)}
    // Safety: never leave the homepage permanently hidden if a request hangs.
    const safety=setTimeout(()=>{
      if(gen===loadGenRef.current && !dataLoadedRef.current){
        finishLoading(gen);
      }
    },8000);
    return () => {
      clearTimeout(safety);
      if (skeletonTimerRef.current) { clearTimeout(skeletonTimerRef.current); skeletonTimerRef.current = null; }
      if (finishTimerRef.current) { clearTimeout(finishTimerRef.current); finishTimerRef.current = null; }
    };
  },[isLoggedIn,splashReady]);
  const add=async(job:JobRow)=>{const saved=await json("/api/hr/jobs",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(job)});setLocalJobs(x=>[{...saved,name:saved.name||saved.title},...x]);setAdding(false);setUpdated(timeText());setSelected({...saved,name:saved.name||saved.title})};
  const deleteLocalJob=async(jobId:string)=>{await json("/api/hr/jobs/"+jobId,{method:"DELETE"});setLocalJobs(x=>x.filter(j=>j.id!==jobId));setSelected(null);setUpdated(timeText())};
  const jobs=[...localJobs,...remoteJobs];const topJobs=isLoggedIn?jobs.slice(0,12):demoJobs.slice(0,12);
  const pendingInterviews=interviews.filter(x=>x.status==="待进行").length;
  const average=assessments.length?Math.round(assessments.reduce((sum,x)=>sum+x.score,0)/assessments.length):null;
  const totalJobs=total+localJobs.length;
  const totalDisplay = total < 0 ? "—" : totalJobs.toLocaleString();
  const homePageClass = `platform-main home-editorial-page home-cinematic${homeReveal?"":" is-awaiting-data"}`;
  /* ── UNAUTHENTICATED: Demo homepage ── */
  if(!isLoggedIn){
    return <div className={homePageClass} style={{padding:0,margin:0,maxWidth:"100%"}}>
      <TalentMatchSplash/>
      <HomeEditorialIntro heroRef={heroRef} jobCount={homeShowcase?.overview.jobs} liveCount={demoJobs.length}/>
      <HomeEditorialMetrics data={homeShowcase} loading={dataLoading}/>
      <HomeEditorialProductStory isLoggedIn={isLoggedIn} onNavigate={onNavigate}/>
      <HomeEditorialJobs jobs={demoJobs} loading={!demoLoaded} isLoggedIn={isLoggedIn} onNavigate={onNavigate} onOpenJob={setSelected}/>
      {/* Hero — shares the authenticated visual language while keeping guest actions */}
      <section className="home-hero home-hero--showcase home-legacy-hero" aria-hidden="true">
        <div className="hero-showcase__particles" aria-hidden="true">
          {[
            {x:10,y:25,s:3,d:.3},{x:16,y:48,s:2,d:.8},{x:8,y:62,s:3,d:1.4},{x:14,y:78,s:2,d:.6},{x:86,y:22,s:3,d:.4},{x:92,y:46,s:2,d:.9},
            {x:88,y:68,s:3,d:1.5},{x:84,y:80,s:2,d:.7},{x:48,y:92,s:3,d:2.0},{x:52,y:88,s:2,d:2.3},
          ].map((p,i)=><div key={i} className="hero-particle" style={{"--px":p.x+"%","--py":p.y+"%","--ps":p.s+"px","--pd":p.d+"s"} as CSSProperties}/>)}
        </div>

        <div className="hero-side-scene hero-side-scene--left" aria-hidden="true">
          <svg className="hero-effect-frame hero-effect-frame--left" viewBox="0 0 540 400" preserveAspectRatio="none">
            <defs>
              <linearGradient id="guestLeftTrackGrad" x1="0" y1="1" x2="1" y2="0">
                <stop offset="0%" stopColor="#8CBCE8" stopOpacity="0.18"/>
                <stop offset="45%" stopColor="#2478C8" stopOpacity="0.70"/>
                <stop offset="100%" stopColor="#7ED9E8" stopOpacity="0.32"/>
              </linearGradient>
            </defs>
            <path d="M510 45 C260 12 54 72 46 210 C40 310 130 370 310 385" fill="none" stroke="url(#guestLeftTrackGrad)" strokeWidth="2.5" strokeLinecap="round"/>
            <path d="M478 60 C255 32 72 84 65 210 C58 298 140 350 292 362" fill="none" stroke="#7EAEDB" strokeOpacity="0.35" strokeWidth="1.2" strokeDasharray="8 10" strokeLinecap="round"/>
            <path d="M458 72 C248 50 86 96 80 210 C74 286 148 334 278 344" fill="none" stroke="#93C5FD" strokeOpacity="0.22" strokeWidth="0.8" strokeDasharray="3 14" strokeLinecap="round"/>
          </svg>
          <figure className="hero-showcase__visual hero-showcase__visual--left">
            <img src="/hero/job-management.png" alt="" draggable="false" />
          </figure>
          <div className="hero-side-particles hero-side-particles--left">
            {[
              {x:6,y:18,s:4,d:.2},{x:10,y:44,s:3,d:.9},{x:4,y:68,s:4,d:1.6},{x:14,y:32,s:3,d:.5},{x:8,y:82,s:4,d:2.1},{x:18,y:56,s:3,d:1.2},
              {x:22,y:40,s:4,d:.8},{x:16,y:74,s:3,d:1.8},
            ].map((p,i)=><div key={i} className="hero-side-particle" style={{"--spx":p.x+"%","--spy":p.y+"%","--sps":p.s+"px","--spd":p.d+"s"} as CSSProperties}/>)}
          </div>
        </div>

        <div className="hero-showcase__center">
          <p className="home-hero__eyebrow">
            <span aria-hidden="true" />
            TALENTMATCH PREVIEW
            <span aria-hidden="true" />
          </p>
          <h1 className="home-hero__title">
            <SplitText text="人岗匹配" tag="span" className="home-hero__title-part" splitType="chars" delay={48} duration={0.85} ease="power3.out" from={{opacity:0,y:36,scale:.93}} to={{opacity:1,y:0,scale:1}} />
            <SplitText text="智能" tag="em" className="home-hero__title-part home-hero__title-accent" splitType="chars" delay={48} duration={0.85} ease="power3.out" from={{opacity:0,y:36,scale:.93}} to={{opacity:1,y:0,scale:1}} initialDelay={100} />
            <SplitText text="评估系统" tag="span" className="home-hero__title-part" splitType="chars" delay={48} duration={0.85} ease="power3.out" from={{opacity:0,y:36,scale:.93}} to={{opacity:1,y:0,scale:1}} initialDelay={200} />
          </h1>
          <p className="home-hero__desc" role="text">
            <SplitText text="登录后可查看完整岗位数据、启动人才评估、使用知识图谱与招聘趋势等全部功能。" className="home-hero__desc-line" tag="span" splitType="chars" delay={22} duration={0.75} ease="power3.out" from={{opacity:0,y:16,scale:.96}} to={{opacity:1,y:0,scale:1}} />
            <SplitText text="当前开放 10 条精选 Demo 岗位，登录即可解锁完整招聘工作台。" className="home-hero__desc-line" tag="span" splitType="chars" delay={22} duration={0.75} ease="power3.out" from={{opacity:0,y:16,scale:.96}} to={{opacity:1,y:0,scale:1}} initialDelay={120} />
          </p>
          <div className="home-hero__actions">
            <button className="home-hero__primary" onClick={()=>window.dispatchEvent(new CustomEvent("auth:open-login"))}><Lock/>登录查看全部数据</button>
            <button className="home-hero__secondary" onClick={()=>document.getElementById("demo-jobs")?.scrollIntoView({behavior:"smooth",block:"start"})}><BriefcaseBusiness/>浏览 Demo 岗位</button>
          </div>
        </div>

        <div className="hero-side-scene hero-side-scene--right" aria-hidden="true">
          <svg className="hero-effect-frame hero-effect-frame--right" viewBox="0 0 540 400" preserveAspectRatio="none">
            <defs>
              <linearGradient id="guestRightMeteorGrad" x1="1" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#5B6EE1" stopOpacity="0.20"/>
                <stop offset="38%" stopColor="#337FD1" stopOpacity="0.75"/>
                <stop offset="78%" stopColor="#75D4E5" stopOpacity="0.34"/>
                <stop offset="100%" stopColor="#75D4E5" stopOpacity="0"/>
              </linearGradient>
            </defs>
            <path d="M86 36 C310 20 494 78 496 214 C497 310 420 368 268 388" fill="none" stroke="url(#guestRightMeteorGrad)" strokeWidth="2.5" strokeLinecap="round"/>
            <path d="M118 54 C320 40 476 94 478 214 C480 292 410 344 290 366" fill="none" stroke="#786FE8" strokeOpacity="0.28" strokeWidth="1.4" strokeDasharray="3 10" strokeLinecap="round"/>
            <path d="M142 68 C330 56 462 106 463 214 C464 278 400 326 304 350" fill="none" stroke="#93C5FD" strokeOpacity="0.20" strokeWidth="0.8" strokeDasharray="2 16" strokeLinecap="round"/>
            <circle cx="86" cy="36" r="4.5" fill="#337FD1" opacity="0.65" className="hero-meteor-head"/>
            <circle cx="86" cy="36" r="9" fill="#337FD1" opacity="0.12"/>
          </svg>
          <figure className="hero-showcase__visual hero-showcase__visual--right">
            <img src="/hero/recruitment-insights.png" alt="" draggable="false" />
          </figure>
          <div className="hero-side-particles hero-side-particles--right">
            {[
              {x:90,y:14,s:4,d:.3},{x:86,y:34,s:3,d:.9},{x:82,y:56,s:4,d:1.5},{x:88,y:28,s:3,d:.6},{x:84,y:72,s:4,d:2.0},{x:92,y:42,s:3,d:1.1},
              {x:80,y:50,s:3,d:1.3},{x:78,y:68,s:4,d:1.8},
            ].map((p,i)=><div key={i} className="hero-side-particle" style={{"--spx":p.x+"%","--spy":p.y+"%","--sps":p.s+"px","--spd":p.d+"s"} as CSSProperties}/>)}
          </div>
        </div>
      </section>
      <div className="home-legacy-content" style={{maxWidth:1280,margin:"0 auto",padding:"0 32px 32px"}}>
        {/* Stats — demo */}
        {showSkeleton && dataLoading ? (
        <div className="home-stats home-loading-skeleton" aria-hidden="true">
          {[1,2,3,4].map(i => (
            <div key={i} className="home-skeleton__stat-card">
              <div className="home-skeleton__shimmer home-skeleton__stat-label" />
              <div className="home-skeleton__shimmer home-skeleton__stat-value" />
              <div className="home-skeleton__shimmer home-skeleton__stat-bar" />
            </div>
          ))}
        </div>
        ) : (
        <div className="home-stats" aria-busy={!demoLoaded}>
          <div className="home-stat"><p className="home-stat__label">{'Demo 岗位'} <BriefcaseBusiness/></p><h3 className="home-stat__value">{demoLoaded?demoJobs.length:"—"}</h3><p className="home-stat__sub">{demoLoaded?'MySQL 演示数据':'正在同步演示数据'}</p></div>
          <div className="home-stat"><p className="home-stat__label">{'覆盖城市'} <MapPin/></p><h3 className="home-stat__value mint">{demoLoaded?new Set(demoJobs.map(j=>j.city)).size:"—"}</h3><p className="home-stat__sub">{demoLoaded?'北京·上海·深圳·杭州·广州':'数据加载后显示'}</p></div>
          <div className="home-stat"><p className="home-stat__label">{'技能标签'} <Sparkles/></p><h3 className="home-stat__value">{demoLoaded?`${new Set(demoJobs.flatMap(j=>j.skills||[])).size}+`:"—"}</h3><p className="home-stat__sub">{demoLoaded?'Java·Go·Python·React·K8s…':'数据加载后显示'}</p></div>
          <div className="home-stat"><p className="home-stat__label">{'登录解锁'} <Lock/></p><h3 className="home-stat__value mint">100%</h3><p className="home-stat__sub">{'全部功能开放使用'}</p></div>
        </div>
        )}
        <HomeDataShowcaseSection data={homeShowcase}/>
        {/* Demo job cards — all 10 in two rows */}
        <section className="home-section" id="demo-jobs">
          <div className="home-section__head">
            <div><p className="home-section__head-label">Demo Preview</p><h2 className="home-section__head-title">{'精选 Demo 岗位（10 条）'}</h2></div>
            <span style={{fontSize:12,color:"var(--ent-text-muted)"}}>{'数据来源: MySQL demo_homepage_jobs'}</span>
          </div>
          <div className="home-insights guest-demo-capability-preview" style={{margin:"0 0 32px"}}>
            <div className="home-quote-card">
              <div className="home-quote-card__icon"><Lock/></div>
              <p className="home-quote-card__text">{'登录后即可访问所有功能：岗位管理、人岗匹配（含人才能力图谱）、评估结果、招聘趋势等。'}</p>
              <button className="home-insight-card__action" style={{marginTop:16}} onClick={()=>window.dispatchEvent(new CustomEvent("auth:open-login"))}>{'立即登录'} <ArrowUpRight style={{width:14,height:14}}/></button>
            </div>
            <div className="home-insight-card">
              <div className="home-insight-card__head">
                <div className="home-insight-card__head-icon"><Activity/></div>
                <h3 className="home-insight-card__head-title">{'平台能力预览'}</h3>
              </div>
              <ul className="home-insight-card__list">
                <li className="home-insight-card__item"><div className="home-insight-card__dot"/><div className="home-insight-card__item-content"><h4>{'岗位管理'}</h4><p>{'管理招聘岗位、核心要求与候选人匹配进度。'}</p></div></li>
                <li className="home-insight-card__item"><div className="home-insight-card__dot"/><div className="home-insight-card__item-content"><h4>{'人岗匹配'}</h4><p>{'上传简历，AI 智能评估候选人与岗位的契合度。'}</p></div></li>
                <li className="home-insight-card__item"><div className="home-insight-card__dot"/><div className="home-insight-card__item-content"><h4>{'人才能力图谱'}</h4><p>{'可视化候选人的能力、缺口与岗位适配关系。'}</p></div></li>
                <li className="home-insight-card__item"><div className="home-insight-card__dot"/><div className="home-insight-card__item-content"><h4>{'招聘趋势'}</h4><p>{'按时间查看岗位热度及关键技能的演变。'}</p></div></li>
              </ul>
            </div>
          </div>
          <div className="priority-job-grid" style={{gridTemplateColumns:"repeat(auto-fill, minmax(340px, 1fr))"}}>
            {demoLoaded&&demoJobs.length===0?<div className="priority-job-card" style={{gridColumn:"1/-1",padding:60,textAlign:"center",cursor:"default"}}><p style={{color:"var(--ent-text-muted)"}}>{'Demo 数据加载失败，请确认后端服务已启动'}</p></div>:
            demoJobs.map((job,i)=>{
              return <button key={job.id} className="priority-job-card" onClick={()=>setSelected(job)} style={{cursor:"default"}}>
                <span className="priority-job-card__watermark" aria-hidden="true">{String(i+1).padStart(2,"0")}</span>
                <div className="priority-job-card__top">
                  <span className="priority-job-card__location"><MapPin size={12}/>{job.city||'不限'}</span>
                  <span className="priority-job-card__score">{job.score||85}分</span>
                </div>
                <div className="priority-job-card__content">
                  <h3 className="priority-job-card__name">{job.name}</h3>
                  <p className="priority-job-card__desc">{job.description||job.summary}</p>
                </div>
                <div className="priority-job-card__bottom">
                  <span className="priority-job-card__company">{job.company||'招聘团队'}</span>
                  <span className="priority-job-card__detail">查看详情 <ArrowUpRight size={12}/></span>
                </div>
              </button>;
            })}
          </div>
        </section>
      </div>
      {selected&&<JobDialog job={selected} close={()=>setSelected(null)} isReadonly/>}
    </div>;
  }

  /* ── AUTHENTICATED: Full dashboard ── */
  return <div className={homePageClass} style={{padding:0,margin:0,maxWidth:"100%"}}>
    <TalentMatchSplash/>
    <HomeEditorialIntro heroRef={heroRef} jobCount={homeShowcase?.overview.jobs} liveCount={topJobs.length}/>
    <HomeEditorialMetrics data={homeShowcase} loading={dataLoading}/>
    <HomeEditorialProductStory isLoggedIn={isLoggedIn} onNavigate={onNavigate}/>
    <HomeEditorialJobs jobs={jobs} loading={dataLoading} isLoggedIn={isLoggedIn} onNavigate={onNavigate} onOpenJob={setSelected} onAddJob={()=>setAdding(true)}/>
    {/* ── AUTHENTICATED Hero Showcase ── */}
    <section className="home-hero home-hero--showcase home-legacy-hero" aria-hidden="true">
      {/* Light ambient particles */}
      <div className="hero-showcase__particles" aria-hidden="true">
        {[
          {x:10,y:25,s:3,d:.3},{x:16,y:48,s:2,d:.8},{x:8,y:62,s:3,d:1.4},{x:14,y:78,s:2,d:.6},{x:86,y:22,s:3,d:.4},{x:92,y:46,s:2,d:.9},
          {x:88,y:68,s:3,d:1.5},{x:84,y:80,s:2,d:.7},{x:48,y:92,s:3,d:2.0},{x:52,y:88,s:2,d:2.3},
        ].map((p,i)=><div key={i} className="hero-particle" style={{"--px":p.x+"%","--py":p.y+"%","--ps":p.s+"px","--pd":p.d+"s"} as CSSProperties}/>)}
      </div>

      {/* ── Left scene: racetrack semi-surround frame + screenshot ── */}
      <div className="hero-side-scene hero-side-scene--left" aria-hidden="true">
        <svg className="hero-effect-frame hero-effect-frame--left" viewBox="0 0 540 400" preserveAspectRatio="none">
          <defs>
            <linearGradient id="leftTrackGrad" x1="0" y1="1" x2="1" y2="0">
              <stop offset="0%" stopColor="#8CBCE8" stopOpacity="0.18"/>
              <stop offset="45%" stopColor="#2478C8" stopOpacity="0.70"/>
              <stop offset="100%" stopColor="#7ED9E8" stopOpacity="0.32"/>
            </linearGradient>
          </defs>
          <path d="M510 45 C260 12 54 72 46 210 C40 310 130 370 310 385" fill="none" stroke="url(#leftTrackGrad)" strokeWidth="2.5" strokeLinecap="round"/>
          <path d="M478 60 C255 32 72 84 65 210 C58 298 140 350 292 362" fill="none" stroke="#7EAEDB" strokeOpacity="0.35" strokeWidth="1.2" strokeDasharray="8 10" strokeLinecap="round"/>
          <path d="M458 72 C248 50 86 96 80 210 C74 286 148 334 278 344" fill="none" stroke="#93C5FD" strokeOpacity="0.22" strokeWidth="0.8" strokeDasharray="3 14" strokeLinecap="round"/>
        </svg>
        <figure className="hero-showcase__visual hero-showcase__visual--left">
          <img src="/hero/job-management.png" alt="" draggable="false" />
        </figure>
        <div className="hero-side-particles hero-side-particles--left">
          {[
            {x:6,y:18,s:4,d:.2},{x:10,y:44,s:3,d:.9},{x:4,y:68,s:4,d:1.6},{x:14,y:32,s:3,d:.5},{x:8,y:82,s:4,d:2.1},{x:18,y:56,s:3,d:1.2},
            {x:22,y:40,s:4,d:.8},{x:16,y:74,s:3,d:1.8},
          ].map((p,i)=><div key={i} className="hero-side-particle" style={{"--spx":p.x+"%","--spy":p.y+"%","--sps":p.s+"px","--spd":p.d+"s"} as CSSProperties}/>)}
        </div>
      </div>

      {/* Center content */}
      <div className="hero-showcase__center">
        <p className="home-hero__eyebrow">
          <span aria-hidden="true" />
          EXECUTIVE DASHBOARD
          <span aria-hidden="true" />
        </p>
        <h1 className="home-hero__title">
          <SplitText text="人岗匹配" tag="span" className="home-hero__title-part" splitType="chars" delay={48} duration={0.85} ease="power3.out" from={{opacity:0,y:36,scale:.93}} to={{opacity:1,y:0,scale:1}} />
          <SplitText text="智能" tag="em" className="home-hero__title-part home-hero__title-accent" splitType="chars" delay={48} duration={0.85} ease="power3.out" from={{opacity:0,y:36,scale:.93}} to={{opacity:1,y:0,scale:1}} initialDelay={100} />
          <SplitText text="评估系统" tag="span" className="home-hero__title-part" splitType="chars" delay={48} duration={0.85} ease="power3.out" from={{opacity:0,y:36,scale:.93}} to={{opacity:1,y:0,scale:1}} initialDelay={200} />
        </h1>
        <p className="home-hero__desc" role="text">
          <SplitText text="精准管理组织人力资本，实时监控招聘流程与精英候选人匹配评分。" className="home-hero__desc-line" tag="span" splitType="chars" delay={22} duration={0.75} ease="power3.out" from={{opacity:0,y:16,scale:.96}} to={{opacity:1,y:0,scale:1}} />
          <SplitText text="集中查看在招岗位、候选人评估与近期招聘进展，驱动数据化招聘决策。" className="home-hero__desc-line" tag="span" splitType="chars" delay={22} duration={0.75} ease="power3.out" from={{opacity:0,y:16,scale:.96}} to={{opacity:1,y:0,scale:1}} initialDelay={120} />
        </p>
        <div className="home-hero__actions">
          <AddJobButton size="large" onClick={()=>setAdding(true)} />
          <button className="home-hero__secondary" onClick={()=>onNavigate?.("evolution")}><TrendingUp/>查看招聘趋势</button>
        </div>
      </div>

      {/* ── Right scene: meteor-trail semi-surround frame + screenshot ── */}
      <div className="hero-side-scene hero-side-scene--right" aria-hidden="true">
        <svg className="hero-effect-frame hero-effect-frame--right" viewBox="0 0 540 400" preserveAspectRatio="none">
          <defs>
            <linearGradient id="rightMeteorGrad" x1="1" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#5B6EE1" stopOpacity="0.20"/>
              <stop offset="38%" stopColor="#337FD1" stopOpacity="0.75"/>
              <stop offset="78%" stopColor="#75D4E5" stopOpacity="0.34"/>
              <stop offset="100%" stopColor="#75D4E5" stopOpacity="0"/>
            </linearGradient>
          </defs>
          <path d="M86 36 C310 20 494 78 496 214 C497 310 420 368 268 388" fill="none" stroke="url(#rightMeteorGrad)" strokeWidth="2.5" strokeLinecap="round"/>
          <path d="M118 54 C320 40 476 94 478 214 C480 292 410 344 290 366" fill="none" stroke="#786FE8" strokeOpacity="0.28" strokeWidth="1.4" strokeDasharray="3 10" strokeLinecap="round"/>
          <path d="M142 68 C330 56 462 106 463 214 C464 278 400 326 304 350" fill="none" stroke="#93C5FD" strokeOpacity="0.20" strokeWidth="0.8" strokeDasharray="2 16" strokeLinecap="round"/>
          <circle cx="86" cy="36" r="4.5" fill="#337FD1" opacity="0.65" className="hero-meteor-head"/>
          <circle cx="86" cy="36" r="9" fill="#337FD1" opacity="0.12"/>
        </svg>
        <figure className="hero-showcase__visual hero-showcase__visual--right">
          <img src="/hero/recruitment-insights.png" alt="" draggable="false" />
        </figure>
        <div className="hero-side-particles hero-side-particles--right">
          {[
            {x:90,y:14,s:4,d:.3},{x:86,y:34,s:3,d:.9},{x:82,y:56,s:4,d:1.5},{x:88,y:28,s:3,d:.6},{x:84,y:72,s:4,d:2.0},{x:92,y:42,s:3,d:1.1},
            {x:80,y:50,s:3,d:1.3},{x:78,y:68,s:4,d:1.8},
          ].map((p,i)=><div key={i} className="hero-side-particle" style={{"--spx":p.x+"%","--spy":p.y+"%","--sps":p.s+"px","--spd":p.d+"s"} as CSSProperties}/>)}
        </div>
      </div>
    </section>
    <div className="home-legacy-content" style={{maxWidth:1280,margin:"0 auto",padding:"0 32px 32px"}}>
      {/* Stats Grid */}
      {showSkeleton && dataLoading ? (
        <div className="home-stats home-loading-skeleton" aria-hidden="true">
          {[1,2,3,4].map(i => (
            <div key={i} className="home-skeleton__stat-card">
              <div className="home-skeleton__shimmer home-skeleton__stat-label" />
              <div className="home-skeleton__shimmer home-skeleton__stat-value" />
              <div className="home-skeleton__shimmer home-skeleton__stat-bar" />
            </div>
          ))}
        </div>
      ) : (
      <div className="home-stats">
        <button className="home-stat" onClick={()=>onNavigate?.("jobs")}>
          <p className="home-stat__label">{'在招岗位'} <BriefcaseBusiness/></p>
          <h3 className="home-stat__value">{totalDisplay}</h3>
          <div className="home-stat__bar"><div className="home-stat__bar-fill" style={{width:"67%"}}/></div>
        </button>
        <button className="home-stat" onClick={()=>onNavigate?.("favorites")}>
          <p className="home-stat__label">{'候选人池'} <UserRound/></p>
          <h3 className="home-stat__value mint">{candidates.length}</h3>
          <p className="home-stat__sub">{'关注人才 · 持续跟踪'}</p>
        </button>
        <button className="home-stat" onClick={()=>onNavigate?.("interviews")}>
          <p className="home-stat__label">{'待安排面试'} <CalendarDays/></p>
          <h3 className="home-stat__value">{pendingInterviews}</h3>
          <p className="home-stat__sub">{pendingInterviews?'需尽快确认面试时间':'暂无待安排面试'}</p>
        </button>
        <button className="home-stat" onClick={()=>onNavigate?.("unified")}>
          <p className="home-stat__label">{'平均匹配度'} <Sparkles/></p>
          <h3 className="home-stat__value mint">{average!==null?average+"%":"--"}</h3>
          <div className="home-stat__bar"><div className="home-stat__bar-fill" style={{width:average!==null?average+"%":"0%"}}/></div>
        </button>
      </div>
      )}
      <HomeDataShowcaseSection data={homeShowcase}/>
      {/* Intelligent Insight + Editorial Quote Grid */}
      <section className="home-section home-editorial-section" style={{marginBottom:36}}>
        <div className="home-editorial-grid">
          {/* ── Left: Intelligent Insight Card ── */}
          <div className="insight-card">
            <div className="insight-card__header">
              <div className="insight-card__title-group">
                <span className="insight-card__category">INTELLIGENT INSIGHT</span>
                <h2 className="insight-card__title">智能洞察</h2>
              </div>
              <div className="insight-card__icon-wrap" aria-hidden="true">
                <div className="insight-card__icon-base" />
                <TrendingUp className="insight-card__icon-giant" size={110} strokeWidth={2.5} />
              </div>
            </div>
            <div className="insight-card__body">
              <div className="insight-card__hero-stat">
                <span className="insight-card__stat-number">{totalDisplay}</span>
                <span className="insight-card__stat-label">当前系统在招岗位，覆盖多个行业与城市。</span>
              </div>
              <div className="insight-card__section-title">人才评估</div>
              <div className="insight-card__details">
                <div className="insight-card__detail">
                  <div className="insight-card__detail-heading">
                    <strong>人才评估质量</strong>
                    <span className="insight-card__detail-badge insight-card__detail-badge--blue">QUALITY</span>
                  </div>
                  <p>已完成 <b>{assessments.length}</b> 次智能评估，平均匹配度为 <b>{average!==null?average+"%" : "--"}</b>。</p>
                </div>
                <div className="insight-card__detail">
                  <div className="insight-card__detail-heading">
                    <strong>招聘趋势洞察</strong>
                    <span className="insight-card__detail-badge">TRENDS</span>
                  </div>
                  <p>按时间区间查看岗位热度及关键技能的演变，辅助招聘规划。</p>
                </div>
              </div>
            </div>
            <button className="insight-card__action" onClick={()=>onNavigate?.("evolution")}>
              <span>探索更多洞察</span>
              <TrendingUp size={16} />
            </button>
          </div>

          {/* ── Right: Magazine Editorial Quote ── */}
          <div className="editorial-quote" role="blockquote">
            <span className="editorial-quote__mark editorial-quote__mark--open" aria-hidden="true">&#x201C;</span>
            <div className="editorial-quote__content">
              <p className="editorial-quote__text">
                <span className="editorial-quote__line">优秀的招聘者</span>
                <span className="editorial-quote__line">不仅仅是填补岗位空缺；</span>
              </p>
              <p className="editorial-quote__text editorial-quote__text--indent">
                <span className="editorial-quote__line">他们在构建组织</span>
                <span className="editorial-quote__line">的未来蓝图。</span>
              </p>
            </div>
            <span className="editorial-quote__mark editorial-quote__mark--close" aria-hidden="true">&#x201D;</span>
            <footer className="editorial-quote__author">
              <span>&mdash; TalentMatch</span>
              <strong>智能评估团队</strong>
              <Sparkles size={13} aria-hidden="true" />
            </footer>
          </div>
        </div>
      </section>
      {/* Key Positions — last section */}
      <section className="home-section home-priority-section">
        <div className="home-section__head">
          <div>
            <p className="home-section__head-label">Priority Pipeline</p>
            <h2 className="home-section__head-title">{'重点招聘岗位'}</h2>
          </div>
          <button className="home-section__head-link" onClick={()=>onNavigate?.("jobs")}>{'查看全部岗位'} <ArrowUpRight/></button>
        </div>
        <div className="priority-job-grid">
          {showSkeleton && dataLoading ? (
            <div className="home-loading-skeleton" aria-hidden="true" style={{display:"contents"}}>
              {[1,2,3].map(i => (
                <div key={i} className="home-skeleton__job-card">
                  <div className="home-skeleton__shimmer home-skeleton__job-watermark" />
                  <div className="home-skeleton__shimmer home-skeleton__job-location" />
                  <div className="home-skeleton__shimmer home-skeleton__job-name" />
                  <div className="home-skeleton__shimmer home-skeleton__job-desc" />
                  <div className="home-skeleton__shimmer home-skeleton__job-desc" />
                  <div className="home-skeleton__job-footer">
                    <div className="home-skeleton__shimmer home-skeleton__job-company" />
                    <div className="home-skeleton__shimmer home-skeleton__job-action" />
                  </div>
                </div>
              ))}
            </div>
          ) : topJobs.length?topJobs.map((job,i)=>{
            return <button key={job.id} className="priority-job-card" onClick={()=>{setSelected(job)}}>
              <span className="priority-job-card__watermark" aria-hidden="true">{String(i+1).padStart(2,"0")}</span>
              <div className="priority-job-card__top">
                <span className="priority-job-card__location"><MapPin size={12}/>{job.city||'不限'}</span>
                <span className="priority-job-card__score">{(job.score||85)}分</span>
              </div>
              <div className="priority-job-card__content">
                <h3 className="priority-job-card__name">{job.name}</h3>
                <p className="priority-job-card__desc">{job.description}</p>
              </div>
              <div className="priority-job-card__bottom">
                <span className="priority-job-card__company">{job.company||'招聘团队'}</span>
                <span className="priority-job-card__detail">查看详情 <ArrowUpRight size={12}/></span>
              </div>
            </button>;
          }):<div className="priority-job-card" style={{gridColumn:"1/-1",padding:60,textAlign:"center",cursor:"default"}}><p style={{color:"var(--ent-text-muted)"}}>{'正在加载岗位数据...'}</p></div>}
          {/* Add new job card placeholder */}
          <button className="priority-add-card" onClick={()=>setAdding(true)}>
            <span className="priority-add-card__watermark" aria-hidden="true">+</span>
            <div className="priority-add-card__icon"><Plus size={22}/></div>
            <span className="priority-add-card__text">添加新岗位</span>
          </button>
        </div>
      </section>
    </div>
    {selected&&<JobDialog job={selected} close={()=>setSelected(null)} onDelete={deleteLocalJob}/>}
    {adding&&<AddJobDialog close={()=>setAdding(false)} save={add}/>}
  </div>;
}


export type JobSectionKey="jobs"|"discovery"|"evolution"|"evidence";
export default function PlatformPage({page,onNavigate,preferredCandidateName,onOpenGraph,isLoggedIn,activeJobSection,onJobSectionChange}:{page:PageKey;onNavigate?:(page:PageKey|"matching")=>void;preferredCandidateName?:string;onOpenGraph?:(name:string)=>void;isLoggedIn:boolean;activeJobSection?:JobSectionKey;onJobSectionChange?:(section:JobSectionKey)=>void}){
  const m=meta[page];
  if(page==="overview")return <HomePage onNavigate={onNavigate} isLoggedIn={isLoggedIn}/>;
  if(page==="capability")return <CapabilityPage onNavigate={onNavigate}/>;
  if(page==="jobs")return <JobsPage workspace={false} onNavigate={onNavigate} activeJobSection={activeJobSection||"jobs"} onJobSectionChange={onJobSectionChange}/>;
  if(page==="evolution")return <TrendInsightsPage/>;
  return <main className={`platform-main ${page==="unified"?"assessment-page-shell":""}`} aria-label={m.title}><Fragment>{page==="graph"?<TalentGraphPage onCompare={()=>onNavigate?.("compare")} preferredCandidateName={preferredCandidateName}/>:page==="compare"?<CompareRoute onBack={()=>onNavigate?.("graph")}/>:page==="unified"?<AssessmentPage onOpenGraph={onOpenGraph} onNavigate={onNavigate}/>:page==="favorites"?<FavoritesPage onOpenGraph={onOpenGraph}/>:page==="about"?<AboutPage onBack={()=>onNavigate?.("overview")}/>:null}</Fragment></main>;
}

type GraphNode={id:string;label:string;type:"person"|"skill"|"gap"|"job";score:number;x:number;y:number;desc:string;jobId?:string};
type JobFit=GraphJobFit;
const educationScore=(education?:string)=>({"高中及以下":35,"专科":52,"本科":72,"硕士":88,"博士":88}[education||""]||45);
const candidateDimensions=(candidate?:CandidateRow)=>{
  const published=candidate?.latestAssessment;
  const assessment=alignedAssessment(published);
  if(published&&Number.isFinite(Number(published.score))){
    const radar=assessment?.radar||published.radar||{};
    const dims=assessment?.matching?.dimensionCoverage||published.matching?.dimensionCoverage||[];
    const dimScore=(name:string,fallback:number)=>{
      const hit=dims.find(item=>item.dimension===name);
      return typeof hit?.score==="number"?Math.round(hit.score):fallback;
    };
    const score=Math.round(Number(published.score));
    return {
      skills:dimScore("编程语言",Math.round(Number(radar.technical??score))),
      experience:score,
      education:Math.round(Number(radar.education??score)),
      project:dimScore("工程实践",Math.round(Number(radar.experience??score))),
      collaboration:Math.round(Number(radar.collaboration??score)),
      overall:score,
    };
  }
  const skills=Math.min(88,35+(candidate?.skills?.length||0)*12);
  const experience=Math.min(88,Math.round((candidate?.experienceYears||0)/8*100));
  const education=educationScore(candidate?.education);
  const project=candidate?.projectScore||0;
  const collaboration=candidate?.collaborationScore||0;
  return {skills,experience,education,project,collaboration,overall:Math.round((skills+experience+education+project+collaboration)/5)};
};
function assessedFitOf(candidate:CandidateRow):JobFit|null{
  const assessment=candidate.latestAssessment;
  if(!assessment||!(assessment.jobId||assessment.jobTitle||Number.isFinite(Number(assessment.score))))return null;
  return assessmentToJobFit({
    jobId:assessment.jobId||"assessed-job",
    jobTitle:assessment.jobTitle||"目标岗位",
    score:assessment.score,
    skillGaps:assessment.skillGaps,
    matching:assessment.matching,
  });
}
function displayGraphFits(candidate:CandidateRow,fits:JobFit[]):JobFit[]{
  return padGraphJobFits(fits,{skills:candidate.skills,assessed:assessedFitOf(candidate)});
}
function layoutGraphNodes(candidate:CandidateRow,metrics:ReturnType<typeof candidateDimensions>,fits:JobFit[]):GraphNode[]{
  const displayFits=displayGraphFits(candidate,fits);
  const aligned=alignedAssessment(candidate.latestAssessment);
  const matchedNames=(aligned?.matching?.matchedSkills||[]).map(item=>item.skill).filter(Boolean);
  const skillNames=(matchedNames.length?matchedNames:candidate.skills||[]).slice(0,3);
  const gapName=graphGapLabels(candidate.latestAssessment?.skillGaps,displayFits)[0]||"Kubernetes";
  const person:GraphNode={id:"p",label:candidate.name||"匿名候选人",type:"person",score:metrics.overall,x:GRAPH_CX,y:GRAPH_CY,desc:`${candidate.education||"学历未填写"} · ${candidate.experienceYears||0} 年经验 · ${(candidate.skills||[]).join("、")||"技能待补充"}`};
  const skillAngles=[306,18,162];
  const skillNodes=skillNames.map((name,index)=>({id:`skill-${index}`,label:name,type:"skill" as const,score:metrics.skills,...ringPoint(skillAngles[index]??(306+index*72),SKILL_RING.radiusX,SKILL_RING.radiusY),desc:`候选人档案中的能力证据：${name}`}));
  const gapNode:GraphNode={id:"gap",label:gapName,type:"gap",score:42,...ringPoint(90,SKILL_RING.radiusX,SKILL_RING.radiusY),desc:"目标岗位需要、当前档案尚缺少充分证据。"};
  const teamNode:GraphNode={id:"team",label:"团队协作",type:"skill",score:metrics.collaboration,...ringPoint(234,SKILL_RING.radiusX,SKILL_RING.radiusY),desc:"来自项目协作、沟通推动和团队交付证据。"};
  const jobAngles=[270,30,150];
  const jobNodes=displayFits.slice(0,3).map((fit,index)=>({id:`job:${fit.jobId}`,jobId:fit.jobId,label:fit.jobTitle,type:"job" as const,score:fit.score,...ringPoint(jobAngles[index]??(270+index*120),JOB_RING.radiusX,JOB_RING.radiusY),desc:fit.summary}));
  return [person,...skillNodes,gapNode,teamNode,...jobNodes];
}

/* ── 人才能力图谱：以候选人为圆心的放射状布局 ──
   中心：候选人节点。内环：能力/缺口证据节点。外环：直接与候选人相连的职位节点。
   viewBox 是非等比拉伸的 100x100 空间（preserveAspectRatio="none"），画布通常偏宽，
   所以 x 半径取得比 y 半径小一些，让环形在实际很宽的画布上看起来更接近圆形。
   GraphNode.x/y 始终表示节点圆心百分比，DOM 通过 translate(-50%,-50%) 居中。 */
const GRAPH_CX=50, GRAPH_CY=50;
const ringPoint=(angleDeg:number,radiusX:number,radiusY:number)=>{
  const rad=angleDeg*Math.PI/180;
  const cx=GRAPH_CX+Math.cos(rad)*radiusX;
  const cy=GRAPH_CY+Math.sin(rad)*radiusY;
  return {x:Math.round(cx*10)/10,y:Math.round(cy*10)/10};
};
const JOB_RING={radiusX:23,radiusY:25};
const SKILL_RING={radiusX:15,radiusY:17};
const initialGraphNodes:GraphNode[]=[
  {id:"p",label:"候选人画像",type:"person",score:86,x:GRAPH_CX,y:GRAPH_CY,desc:"综合候选人档案、项目经历和评估结果形成的核心画像。"},
  {id:"java",label:"Java",type:"skill",score:92,...ringPoint(306,SKILL_RING.radiusX,SKILL_RING.radiusY),desc:"高级熟练，具备大型系统开发经验。"},
  {id:"go",label:"Go",type:"skill",score:84,...ringPoint(18,SKILL_RING.radiusX,SKILL_RING.radiusY),desc:"熟悉并发模型与微服务开发。"},
  {id:"arch",label:"分布式架构",type:"skill",score:88,...ringPoint(162,SKILL_RING.radiusX,SKILL_RING.radiusY),desc:"具备高并发系统架构和重构经验。"},
  {id:"k8s",label:"Kubernetes",type:"gap",score:58,...ringPoint(90,SKILL_RING.radiusX,SKILL_RING.radiusY),desc:"当前能力缺口，建议补充生产环境实践。"},
  {id:"team",label:"团队协作",type:"skill",score:90,...ringPoint(234,SKILL_RING.radiusX,SKILL_RING.radiusY),desc:"具备跨团队协作与项目推动能力。"},
  {id:"job1",label:"高级后端工程师",type:"job",score:91,...ringPoint(270,JOB_RING.radiusX,JOB_RING.radiusY),desc:"与候选人技术经验高度匹配。"},
  {id:"job2",label:"云原生工程师",type:"job",score:78,...ringPoint(30,JOB_RING.radiusX,JOB_RING.radiusY),desc:"需进一步补充容器平台经验。"},
  {id:"job3",label:"技术架构师",type:"job",score:82,...ringPoint(150,JOB_RING.radiusX,JOB_RING.radiusY),desc:"架构能力匹配，管理经验需复核。"},
];


export function TalentGraphPage({onCompare,preferredCandidateName,embedded,onBackToMatching}:{onCompare:()=>void;preferredCandidateName?:string;embedded?:boolean;onBackToMatching?:()=>void}){
  const [nodes,setNodes]=useState(initialGraphNodes);const [selectedId,setSelectedId]=useState("p");const [candidates,setCandidates]=useState<CandidateRow[]>([]);const [candidateId,setCandidateId]=useState("");const [favorites,setFavorites]=useState<string[]>([]);const [remoteFits,setRemoteFits]=useState<Record<string,JobFit>>({});const dragging=useRef<string|null>(null);
  /* 0=隐藏，1=人物，2=引导环，3=能力，4=职位，5=完成。
     动画只改变 opacity/scale，不再动画 left/top，因此不会与拖拽坐标竞争。 */
  const [introStage,setIntroStage]=useState(0);
  const [introToken,setIntroToken]=useState(0);
  const nodeRefs=useRef<Record<string,HTMLButtonElement|null>>({});
  const [hoveredNode,setHoveredNode]=useState<string>("");
  const activeCandidate=candidates.find(item=>item.id===candidateId);const dimensions=candidateDimensions(activeCandidate);const jobFits=remoteFits;
  const fitList=Object.values(jobFits);
  const graphEdges=nodes.filter(node=>node.id!=="p").map(node=>["p",node.id]);
  const latestScore=activeCandidate?.latestAssessment?.score;
  const matchLevel=typeof latestScore==="number"
    ? latestScore>=88?{label:activeCandidate?.latestAssessment?.matchLevel||"优秀匹配",tone:"great"}:latestScore>=72?{label:activeCandidate?.latestAssessment?.matchLevel||"良好匹配",tone:"good"}:latestScore>=55?{label:activeCandidate?.latestAssessment?.matchLevel||"一般匹配",tone:"fair"}:{label:activeCandidate?.latestAssessment?.matchLevel||"待评估",tone:"low"}
    : dimensions.overall>=88?{label:"非常匹配",tone:"great"}:dimensions.overall>=72?{label:"良好匹配",tone:"good"}:dimensions.overall>=55?{label:"一般匹配",tone:"fair"}:{label:"待评估",tone:"low"};
  const dimensionMeta:Array<{key:keyof typeof dimensions;label:string;icon:typeof Code2}>=[
    {key:"skills",label:"技能能力",icon:Code2},
    {key:"project",label:"项目经验",icon:Layers},
    {key:"education",label:"学历背景",icon:GraduationCap},
    {key:"experience",label:"岗位匹配",icon:BriefcaseBusiness},
    {key:"collaboration",label:"团队协作",icon:UserRound},
  ];
  const aiInsights=(()=>{
    if(!activeCandidate)return null;
    const strengths=dimensionMeta.filter(item=>dimensions[item.key]>=85).map(item=>`${item.label}表现突出（${dimensions[item.key]}分），是竞争力核心。`);
    if(!strengths.length&&(activeCandidate.experienceYears||0)>0)strengths.push(`拥有 ${activeCandidate.experienceYears} 年相关经验，基础扎实。`);
    const weaknesses=dimensionMeta.filter(item=>dimensions[item.key]<65).map(item=>`${item.label}相对薄弱（${dimensions[item.key]}分），建议重点核实。`);
    const recommended=fitList.slice().sort((a,b)=>b.score-a.score);
    const bestFit=recommended[0];
    const suggestions=[
      weaknesses.length?`可优先补充${dimensionMeta.find(item=>dimensions[item.key]<65)?.label||"薄弱维度"}相关的项目证据。`:"各维度较为均衡，可继续拓展更高难度的项目经验。",
      bestFit
        ? (bestFit.recommended
          ? `与「${bestFit.jobTitle}」契合度最高（${bestFit.score} 分），建议优先推进。`
          : `当前更接近「${bestFit.jobTitle}」（${bestFit.score} 分），匹配仍偏弱，建议对照缺口后再推进。`)
        : "补充简历证据后可获得更清晰的岗位推荐。",
    ];
    return {strengths:strengths.slice(0,3),weaknesses:weaknesses.slice(0,2),suggestions,recommendedJobs:recommended.map(item=>({jobId:item.jobId,jobTitle:item.jobTitle,score:item.score}))};
  })();
  const applyCandidate=(candidate?:CandidateRow,fits?:JobFit[])=>{
    if(!candidate)return;
    const metrics=candidateDimensions(candidate);
    const nextFits=displayGraphFits(candidate,fits||candidate.jobFits||Object.values(remoteFits));
    setRemoteFits(Object.fromEntries(nextFits.map(item=>[item.jobId,item])));
    setNodes(layoutGraphNodes(candidate,metrics,nextFits));
    setSelectedId("p");
  };
  const [dataLoaded,setDataLoaded]=useState(false);
  useEffect(()=>{
    if(!dataLoaded||!candidateId)return;
    setIntroStage(0);
    const frame=requestAnimationFrame(()=>setIntroStage(1));
    const timers=[
      window.setTimeout(()=>setIntroStage(2),160),
      window.setTimeout(()=>setIntroStage(3),280),
      window.setTimeout(()=>setIntroStage(4),420),
      window.setTimeout(()=>setIntroStage(5),620),
    ];
    return ()=>{cancelAnimationFrame(frame);timers.forEach(window.clearTimeout)};
  },[dataLoaded,candidateId,introToken]);
  const refreshGraphCandidate=async (requestedName?:string)=>{
    const requested=(requestedName||preferredCandidateName||sessionStorage.getItem("talentmatch-graph-candidate")||localStorage.getItem("talentmatch-graph-candidate")||"").trim();
    const [data, assessmentData]=await Promise.all([json("/api/hr/state"), json("/api/assessments").catch(()=>({items:[]}))]);
    const assessments:AssessmentRow[]=assessmentData.items||[];
    const withAssessments=(data.candidates||[]).map((row:CandidateRow)=>{
      const latest=alignedAssessment(row.latestAssessment)
        || alignedAssessment(assessments.find(item=>item.candidateId===row.id))
        || alignedAssessment(assessments.find(item=>(item.candidateName||"").trim()===(row.name||"").trim()));
      return latest?{...row, latestAssessment:latest}:row;
    });
    const rows:CandidateRow[]=withAssessments;
    if(!rows.length){
      setCandidates([]);
      setCandidateId("");
      setFavorites([]);
      setDataLoaded(true);
      return;
    }
    const active=rows.find((c:CandidateRow)=>(c.name||"匿名候选人").trim()===requested)||rows.find((c:CandidateRow)=>c.id===candidateId)||rows[0];
    if(!active){
      setCandidates([]);
      setCandidateId("");
      setFavorites([]);
      setDataLoaded(true);
      return;
    }
    const rec=await json(`/api/graph/recommendations?candidateId=${encodeURIComponent(active.id)}`).catch(()=>null);
    const fits:JobFit[]=Array.isArray(rec?.jobs)?rec.jobs:(active.jobFits||[]);
    setCandidates(rows.map(row=>row.id===active.id?{...row,jobFits:fits,recommendedJobs:rec?.recommended||row.recommendedJobs}:row));
    setFavorites(data.favorites||[]);
    setCandidateId(active.id);
    applyCandidate({...active,jobFits:fits},fits);
    setDataLoaded(true);
    sessionStorage.removeItem("talentmatch-graph-candidate");
    localStorage.removeItem("talentmatch-graph-candidate");
  };

  useEffect(()=>{
    let cancelled=false;
    const safeRefresh=()=>{
      refreshGraphCandidate().catch(()=>{
        if(cancelled)return;
        setCandidates([]);
        setCandidateId("");
        setFavorites([]);
        setDataLoaded(true);
      });
    };
    safeRefresh();
    const interval=window.setInterval(safeRefresh,3000);
    const onFocus=()=>safeRefresh();
    window.addEventListener("focus",onFocus);
    return ()=>{
      cancelled=true;
      window.clearInterval(interval);
      window.removeEventListener("focus",onFocus);
    };
  },[candidateId,preferredCandidateName]);

  // Keep graph in sync with evaluation results when the page is already open.
  useEffect(()=>{
    const handler=async (e:Event)=>{
      const detail=(e as CustomEvent).detail as {candidateId?:string;candidateName?:string}|undefined;
      const updatedId=(detail?.candidateId||"").trim();
      const updatedName=(detail?.candidateName||"").trim();
      if(!updatedId&&!updatedName)return;

      try{
        await refreshGraphCandidate(updatedName);
      }catch{}
    };
    window.addEventListener("talentmatch:graph-update",handler as EventListener);
    return ()=>window.removeEventListener("talentmatch:graph-update",handler as EventListener);
  },[]);

  const selected=nodes.find(node=>node.id===selectedId)||nodes[0];
  const selectedJobId=selected.jobId||String(selected.id||"").replace(/^job:/,"");
  const selectedFit=selected.type==="job"
    ? (remoteFits[selectedJobId]||jobFits[selectedJobId]||coverageToJobFit({
        jobId:selectedJobId||selected.id,
        jobTitle:selected.label,
        score:selected.score,
        matched:(activeCandidate?.skills||[]).slice(0,2),
        gaps:graphGapLabels(activeCandidate?.latestAssessment?.skillGaps,fitList),
        source:"rules",
      }))
    : null;
  const isFavorite=Boolean(candidateId&&favorites.includes(candidateId));
  const selectNode=(node:GraphNode)=>{
    setSelectedId(node.id);
    const jobId=node.jobId||String(node.id||"").replace(/^job:/,"");
    if(node.type==="job"&&candidateId&&!remoteFits[jobId]){
      json("/api/graph/job-fit",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({candidateId,jobId})})
        .then(result=>setRemoteFits(rows=>({...rows,[jobId]:result})))
        .catch(()=>undefined);
    }
  };
  const toggleFavorite=async()=>{if(!candidateId)return;await json(`/api/hr/favorites/${candidateId}`,{method:isFavorite?"DELETE":"PUT"});setFavorites(rows=>isFavorite?rows.filter(id=>id!==candidateId):[candidateId,...rows])};
  /* ── 候选人照片上传：压缩后存为 base64，PATCH 到候选人档案，全站头像随之更新 ── */
  const [avatarUploading,setAvatarUploading]=useState(false);
  const uploadAvatar=async(dataUrl:string)=>{
    if(!candidateId)return;
    setAvatarUploading(true);
    try{
      const updated=await json(`/api/hr/candidates/${candidateId}`,{method:"PATCH",headers:{"Content-Type":"application/json"},body:JSON.stringify({avatar:dataUrl})});
      setCandidates(rows=>rows.map(c=>c.id===candidateId?{...c,avatar:updated?.avatar??dataUrl}:c));
    }finally{
      setAvatarUploading(false);
    }
  };

  /* ── 物理公式推理拖拽：无瞬移，节点跟随鼠标的相对偏移保持恒定 ──
         F_ext = cursor_pct - offset_pct  (目标位置)
         直接驱 DOM，无弹簧延迟 = 绝对跟手
         offset 在 pointerdown 时捕获为 cursor% - node%，确保点击后不会跳动
  ── */
  const dragOffset=useRef({dx:0,dy:0});
  const startDrag=(id:string)=>(event:ReactPointerEvent<HTMLButtonElement>)=>{
    if(introStage<5)return;
    event.preventDefault(); dragging.current=id;
    const el=nodeRefs.current[id]; if(!el)return;
    const canvasRect=event.currentTarget.closest(".graph-canvas.live")?.getBoundingClientRect();
    if(!canvasRect)return;
    const nodePctX=parseFloat(el.style.left)||0;
    const nodePctY=parseFloat(el.style.top)||0;
    const cursorPctX=(event.clientX-canvasRect.left)/canvasRect.width*100;
    const cursorPctY=(event.clientY-canvasRect.top)/canvasRect.height*100;
    dragOffset.current={dx:cursorPctX-nodePctX, dy:cursorPctY-nodePctY};
    (event.target as HTMLElement).setPointerCapture?.(event.pointerId);
  };
  const onCanvasMove=(event:ReactPointerEvent<HTMLDivElement>)=>{
    if(!dragging.current)return;
    const rect=event.currentTarget.getBoundingClientRect();
    const rawPctX=(event.clientX-rect.left)/rect.width*100;
    const rawPctY=(event.clientY-rect.top)/rect.height*100;
    const pctX=Math.max(1,Math.min(97,rawPctX-dragOffset.current.dx));
    const pctY=Math.max(1,Math.min(97,rawPctY-dragOffset.current.dy));
    const id=dragging.current;
    setNodes(rows=>rows.map(node=>node.id===id?{...node,x:pctX,y:pctY}:node));
  };
  const endDrag=()=>{
    if(!dragging.current)return;
    const id=dragging.current; const el=nodeRefs.current[id];
    if(el){
      const x=parseFloat(el.style.left), y=parseFloat(el.style.top);
      setNodes(rows=>rows.map(node=>node.id===id?{...node,x,y}:node));
    }
    dragging.current=null;
  };

  // 文档级 pointerup：即使鼠标移出画布，释放时也能结束拖拽
  useEffect(()=>{
    const up=()=>{if(dragging.current){const id=dragging.current;const el=nodeRefs.current[id];if(el){const x=parseFloat(el.style.left),y=parseFloat(el.style.top);setNodes(rows=>rows.map(node=>node.id===id?{...node,x,y}:node))}dragging.current=null}};
    document.addEventListener("pointerup",up);
    return ()=>document.removeEventListener("pointerup",up);
  },[]);

  /* ── 常量青色连线（无流动动画）── */
  /* ── 判断连线是否与 hover 节点相连 ── */
  const edgeConnected=(from:string,to:string)=>hoveredNode===""||from===hoveredNode||to===hoveredNode;
  const edgeDimmed=(from:string,to:string)=>hoveredNode!==""&&from!==hoveredNode&&to!==hoveredNode;

  /* ── 点阵粒子背景 Canvas ── */
  const bgCanvasRef=useRef<HTMLCanvasElement|null>(null);
  const dotsRef=useRef<Array<{cx:number;cy:number;x:number;y:number;vx:number;vy:number}>>([]);
  const bgPointer=useRef({x:-9999,y:-9999});
  useEffect(()=>{
    const canvas=bgCanvasRef.current; if(!canvas)return;
    const parent=canvas.parentElement; if(!parent)return;
    const ctx=canvas.getContext("2d"); if(!ctx)return;
    const DOT=4, GAP=14, PROX=130, DAMP=.84, SPRING=.07;
    let anim=0;
    const resize=()=>{
      const rect=parent.getBoundingClientRect();
      const dpr=window.devicePixelRatio||1;
      canvas.width=rect.width*dpr; canvas.height=rect.height*dpr;
      canvas.style.width=rect.width+"px"; canvas.style.height=rect.height+"px";
      ctx.setTransform(dpr,0,0,dpr,0,0);
      const cell=DOT+GAP;
      const cols=Math.floor((rect.width+GAP)/cell);
      const rows=Math.floor((rect.height+GAP)/cell);
      const gw=cell*cols-GAP, gh=cell*rows-GAP;
      const sx=(rect.width-gw)/2+DOT/2, sy=(rect.height-gh)/2+DOT/2;
      dotsRef.current=[];
      for(let y=0;y<rows;y++)for(let x=0;x<cols;x++){
        const cx=sx+x*cell, cy=sy+y*cell;
        dotsRef.current.push({cx,cy,x:cx,y:cy,vx:0,vy:0});
      }
    };
    resize();
    const ro=new ResizeObserver(resize); ro.observe(parent);
    const onMove=(e:MouseEvent)=>{
      const rect=parent.getBoundingClientRect();
      bgPointer.current={x:e.clientX-rect.left,y:e.clientY-rect.top};
    };
    const onLeave=()=>{bgPointer.current={x:-9999,y:-9999}};
    parent.addEventListener("mousemove",onMove,{passive:true});
    parent.addEventListener("mouseleave",onLeave);
    const loop=()=>{
      const {width:w,height:h}=canvas;
      if(w===0||h===0){anim=requestAnimationFrame(loop);return}
      ctx.clearRect(0,0,w/ (window.devicePixelRatio||1),h/ (window.devicePixelRatio||1));
      const pointer=bgPointer.current;
      for(const dot of dotsRef.current){
        dot.vx+=(dot.cx-dot.x)*SPRING; dot.vy+=(dot.cy-dot.y)*SPRING;
        const dx=dot.x-pointer.x, dy=dot.y-pointer.y;
        const dist=Math.hypot(dx,dy);
        if(dist<PROX&&dist>0){const f=(1-dist/PROX)*2.2; dot.vx+=(dx/dist)*f; dot.vy+=(dy/dist)*f}
        dot.vx*=DAMP; dot.vy*=DAMP; dot.x+=dot.vx; dot.y+=dot.vy;
        const alpha=.28+(1-Math.min(1,dist/PROX))*.45;
        ctx.beginPath(); ctx.arc(dot.x,dot.y,DOT/2,0,Math.PI*2);
        ctx.fillStyle=`rgba(82,185,200,${alpha.toFixed(2)})`; ctx.fill();
      }
      anim=requestAnimationFrame(loop);
    };
    anim=requestAnimationFrame(loop);
    return ()=>{cancelAnimationFrame(anim); ro.disconnect(); parent.removeEventListener("mousemove",onMove); parent.removeEventListener("mouseleave",onLeave)};
  },[]);

  /* ── 简历高亮：把技能词用 <mark> 包裹 ── */
  const highlightResume=(text:string,keywords:string[])=>{
    if(!text||!keywords.length)return text||"暂无简历文本";
    const escaped=keywords.map(k=>k.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')).filter(Boolean);
    if(!escaped.length)return text;
    const pattern=new RegExp(`(${escaped.join("|")})`,'gi');
    const parts=text.split(pattern);
    return parts.map((part,i)=>pattern.test(` ${part} `)?<mark key={i}>{part}</mark>:part);
  };
  /* ── 同行候选人(同技能) ── */
  const skillPeers=(skillName:string)=>candidates.filter(c=>c.id!==candidateId&&(c.skills||[]).some(s=>s.includes(skillName)||skillName.includes(s))).slice(0,4);

  /* ── 空数据状态 ── */
  if(!dataLoaded) return <div className="graph-workspace graph-workspace--loading" aria-busy="true"><RefreshCw className="spin" size={28}/><p>正在加载候选人数据…</p></div>;
  if(!candidates.length) return <div className="graph-workspace graph-workspace--empty"><div className="graph-workspace__empty-inner"><UserRound size={48} strokeWidth={1.2}/><h3>暂无候选人数据</h3><p>请先在"人岗匹配"中上传简历并完成评估，候选人将自动出现在这里。</p>{onBackToMatching&&<button className="ghost-action spring-hover" onClick={onBackToMatching}><ArrowLeft/>返回人岗匹配</button>}</div></div>;

  return <div className="graph-workspace">
    {/* ════ 顶部操作栏 ──── */}
    <div className="graph-workspace__actions">
      {onBackToMatching&&<button className="ghost-action spring-hover" onClick={onBackToMatching}><ArrowLeft/>返回匹配结果</button>}
      <div className="graph-workspace__actions-right">
        <label><span>查看候选人</span>
          <select value={candidateId} onChange={event=>{const next=candidates.find(x=>x.id===event.target.value);setCandidateId(event.target.value);setRemoteFits({});setIntroToken(value=>value+1);applyCandidate(next,next?.jobFits)}}>
            {candidates.map(c=><option key={c.id} value={c.id}>{c.name||"匿名候选人"}</option>)}
          </select>
        </label>
        <button className={`ghost-action favorite-action ${isFavorite?"active":""}`} onClick={toggleFavorite}>
          <Heart fill={isFavorite?"currentColor":"none"}/>{isFavorite?"已特别关注":"特别关注"}
        </button>
        <button className="primary small-primary" onClick={()=>{if(activeCandidate){sessionStorage.setItem("talentmatch-compare-candidate-a",activeCandidate.id)};onCompare()}}>
          <GitCompareArrows/>候选人对比
        </button>
      </div>
    </div>

    {/* ════ 主区域：图谱画布 + 右侧画像 ──── */}
    <div className="graph-workspace__main">
      {/* ── 图谱画布（铺满）── */}
      <section className="graph-canvas-area">
        <div className={`graph-canvas live graph-intro-stage-${introStage}`} onPointerMove={onCanvasMove} onPointerUp={endDrag} onClick={()=>setSelectedId("p")}>
          <canvas ref={bgCanvasRef} className="graph-dot-canvas"/>
          {/* 底板品牌小人：完整纯色水印，放大溢出裁切 */}
          <div className={`graph-logo-plate${introStage>=1?" is-visible":""}`} aria-hidden="true">
            <svg className="graph-logo-plate__mark" viewBox="0 0 100 100" fill="none">
              <circle cx="50" cy="28" r="16" fill="currentColor"/>
              <path d="M18 82C18 82 34 58 50 58C66 58 82 82 82 82" stroke="currentColor" strokeWidth="13" strokeLinecap="round"/>
              <path d="M50 58V94" stroke="currentColor" strokeWidth="13" strokeLinecap="round"/>
            </svg>
          </div>
          <svg className="graph-lines" viewBox="0 0 100 100" preserveAspectRatio="none">
            {graphEdges.map(([from,to])=>{
              const a=nodes.find(x=>x.id===from);const b=nodes.find(x=>x.id===to);
              if(!a||!b)return null;
              const connected=edgeConnected(from,to);const dimmed=edgeDimmed(from,to);
              const x1=a.x,y1=a.y,x2=b.x,y2=b.y;
              const jobNode=a.type==="job"?a:b.type==="job"?b:null;
              const tier=jobNode?(jobNode.score>=85?"high":jobNode.score>=65?"mid":"low"):null;
              const kindClass=jobNode?`graph-edge--job graph-edge--tier-${tier}`:"graph-edge--capability";
              const visible=introStage>=3;
              return <g key={`${from}-${to}`} className={`${dimmed?"graph-edge--dim ":""}${visible?"is-visible":""}`}>
                <line className={`graph-edge--cyan ${kindClass}${connected&&hoveredNode!==""?" graph-edge--active":""}`} x1={x1} y1={y1} x2={x2} y2={y2}/>
              </g>;
            })}
          </svg>
          {nodes.map(node=>{
            const tier=node.type==="job"?(node.score>=85?"tier-high":node.score>=65?"tier-mid":"tier-low"):"";
            const visible=node.type==="person"?introStage>=1:introStage>=3;
            return <button
              key={node.id} ref={el=>{nodeRefs.current[node.id]=el}}
              className={`live-node ${node.type} ${tier} ${visible?"is-visible":""} ${selectedId===node.id?"selected":""} ${hoveredNode===node.id?"node-hovered":""}`}
              style={{left:`${node.x}%`,top:`${node.y}%`}}
              onPointerDown={startDrag(node.id)}
              onPointerEnter={()=>{if(!dragging.current)setHoveredNode(node.id)}}
              onPointerLeave={()=>{if(!dragging.current)setHoveredNode("")}}
              onClick={e=>{e.stopPropagation();selectNode(node)}}
            >
              {node.type==="person"?<>
                <CandidateAvatar className="live-node-person__portrait" name={node.label} avatar={activeCandidate?.avatar}/>
                <span className="live-node-person__caption"><b>{node.label}</b><small>综合匹配度 {node.score} 分</small></span>
              </>:<>
                <span className="live-node-card">
                  <span className="live-node-card__tag"><i/><em>{node.type==="job"?"职位点":node.type==="gap"?"缺口点":"技能点"}</em></span>
                  <b className="live-node-card__title">{node.label}</b>
                  <span className="live-node-card__score" aria-label={`得分 ${node.score}`}>{node.score}</span>
                </span>
              </>}
            </button>;
          })}
        </div>

        {/* ── 连线图例：说明候选人—职位直连线的匹配强度配色 ── */}
        <div className="graph-legend" aria-hidden="true">
          <span><i className="graph-legend__swatch graph-legend__swatch--high"/>高匹配职位</span>
          <span><i className="graph-legend__swatch graph-legend__swatch--mid"/>中等匹配职位</span>
          <span><i className="graph-legend__swatch graph-legend__swatch--low"/>需提升匹配</span>
          <span><i className="graph-legend__swatch graph-legend__swatch--capability"/>能力关联</span>
        </div>

      </section>

      {/* ── 右侧节点详情：人物、技能、缺口、职位均在此处展示，不再使用悬浮气泡 ── */}
      <aside className="candidate-profile">
        {activeCandidate?selected.type==="person"?<>
          <div className="candidate-profile__head">
            <CandidateAvatar className="candidate-profile__avatar" name={activeCandidate.name} avatar={activeCandidate.avatar} editable uploading={avatarUploading} onUpload={uploadAvatar}/>
            <div className="candidate-profile__identity">
              <h3>{activeCandidate.name||"匿名候选人"}</h3>
              <span>{activeCandidate.stage||"待评估"}</span>
            </div>
            <div className="candidate-profile__score-block">
              <div className="candidate-profile__score">{dimensions.overall}<small>分</small></div>
              <span className={`candidate-profile__match-tag tone-${matchLevel.tone}`}>{matchLevel.label}</span>
            </div>
          </div>

          <div className="candidate-profile__dimensions">
            <h4>能力维度评分<small>详情 <ChevronRight size={11}/></small></h4>
            <div className="score-bars">
              {dimensionMeta.map(item=><div className="score-bars__row" key={item.key}>
                <item.icon size={13}/>
                <span>{item.label}</span>
                <div className="score-bars__track"><i style={{width:`${Math.min(100,dimensions[item.key])}%`}}/></div>
                <b>{dimensions[item.key]}</b>
              </div>)}
            </div>
          </div>

          <div className="candidate-profile__meta">
            <span><BriefcaseBusiness size={12}/>{activeCandidate.experienceYears||0} 年经验</span>
            <span><FileText size={12}/>{activeCandidate.education||"学历未填"}</span>
          </div>

          {activeCandidate.skills&&activeCandidate.skills.length>0&&<div className="candidate-profile__skills">
            <h4>技能标签</h4>
            <div className="candidate-profile__skill-tags">
              {activeCandidate.skills.map((s:string)=><i key={s}>{s}</i>)}
            </div>
          </div>}

          {aiInsights&&<div className="candidate-profile__ai">
            <h4><Sparkles size={13}/>AI 匹配分析</h4>
            {aiInsights.strengths.length>0&&<div className="ai-insight-group ai-insight-group--positive">
              <span className="ai-insight-group__title"><CheckCircle2 size={12}/>优势</span>
              {aiInsights.strengths.map((text,i)=><p key={i}>{text}</p>)}
            </div>}
            {aiInsights.weaknesses.length>0&&<div className="ai-insight-group ai-insight-group--warning">
              <span className="ai-insight-group__title"><AlertTriangle size={12}/>不足</span>
              {aiInsights.weaknesses.map((text,i)=><p key={i}>{text}</p>)}
            </div>}
            <div className="ai-insight-group ai-insight-group--tip">
              <span className="ai-insight-group__title"><Sparkles size={12}/>建议</span>
              {aiInsights.suggestions.map((text,i)=><p key={i}>{text}</p>)}
            </div>
            {aiInsights.recommendedJobs.length>0&&<div className="candidate-profile__recommended-jobs">
              <span className="ai-insight-group__title"><BriefcaseBusiness size={12}/>推荐岗位</span>
              <div className="candidate-profile__skill-tags">
                {aiInsights.recommendedJobs.map(job=><i key={job.jobId}>{job.jobTitle}<em> {job.score}分</em></i>)}
              </div>
            </div>}
          </div>}

          {activeCandidate.profileText?<div className="candidate-profile__resume">
            <h4>候选人简历</h4>
            <div className="candidate-profile__resume-text">
              <pre>{activeCandidate.profileText}</pre>
            </div>
          </div>:<div className="candidate-profile__hint">
            <Info size={13}/><p>点击图谱中的岗位节点可查看匹配分析和能力缺口。</p>
          </div>}

          <div className="candidate-profile__actions">
            <button className={`candidate-profile__action ${isFavorite?"is-active":""}`} onClick={toggleFavorite}>
              <Heart fill={isFavorite?"currentColor":"none"} size={14}/>{isFavorite?"已特别关注":"加入特别关注"}
            </button>
            <button className="candidate-profile__action" onClick={()=>{sessionStorage.setItem("talentmatch-compare-candidate-a",activeCandidate.id);onCompare()}}>
              <GitCompareArrows size={14}/>候选人对比
            </button>
          </div>
        </>:<>
          <div className={`graph-detail__head graph-detail__head--${selected.type}`}>
            <span className="graph-detail__icon">
              {selected.type==="job"?<BriefcaseBusiness/>:selected.type==="gap"?<AlertTriangle/>:<Code2/>}
            </span>
            <div className="candidate-profile__identity">
              <small>{selected.type==="job"?"职位匹配详情":selected.type==="gap"?"能力缺口详情":"能力证据详情"}</small>
              <h3>{selected.label}</h3>
              <span>候选人：{activeCandidate.name||"匿名候选人"}</span>
            </div>
            <div className="candidate-profile__score-block">
              <div className="candidate-profile__score">{selected.score}<small>分</small></div>
              <span className={`candidate-profile__match-tag ${selected.score>=85?"tone-great":selected.score>=65?"tone-good":selected.score>=50?"tone-fair":"tone-low"}`}>
                {selected.type==="gap"?(selected.score<65?"重点补齐":"已有证据"):selected.score>=85?"优势项":selected.score>=65?"可迁移":"需验证"}
              </span>
            </div>
          </div>

          <section className="graph-detail__section">
            <h4><Info/>节点说明</h4>
            <p className="graph-detail__summary">{selected.desc}</p>
          </section>

          {selected.type==="job"&&selectedFit&&<>
            <section className="graph-detail__section">
              <h4><Sparkles/>匹配结论</h4>
              <p className="graph-detail__summary">{selectedFit.summary}</p>
              <div className="graph-detail__meter"><i style={{width:`${selectedFit.score}%`}}/><b>{selectedFit.score}%</b></div>
            </section>
            <section className="graph-detail__section">
              <h4><CheckCircle2/>已验证证据</h4>
              <div className="graph-detail__tags graph-detail__tags--match">
                {selectedFit.matched.length?selectedFit.matched.map(item=><i key={item}>{item}</i>):<span className="graph-detail__empty-text">当前档案中的直接证据不足</span>}
              </div>
            </section>
            <section className="graph-detail__section">
              <h4><AlertTriangle/>待补充能力</h4>
              <div className="graph-detail__tags graph-detail__tags--gap">
                {selectedFit.gaps.length?selectedFit.gaps.map(item=><i key={item}>{item}</i>):<span className="graph-detail__empty-text">暂无明显能力缺口</span>}
              </div>
            </section>
            <section className="graph-detail__section">
              <h4><Route/>建议补齐路径</h4>
              <ol className="graph-detail__path">
                {selectedFit.path.map((item,index)=><li key={`${item}-${index}`}><span>{index+1}</span><b>{item}</b></li>)}
              </ol>
            </section>
            <section className="graph-detail__section">
              <h4><BriefcaseBusiness/>岗位门槛</h4>
              <p className="graph-detail__fact">{selectedFit.recommended?"匹配较好，可作为优先推荐":`匹配偏弱（${selectedFit.score} 分），仍列入对照推荐`} · 来源 <b>{selectedFit.source==="assessment"?"人岗评估":"岗位匹配引擎"}</b></p>
              <div className="graph-detail__tags">
                {(selectedFit.requirements||selectedFit.matched||[]).map(item=><i key={item}>{item}</i>)}
              </div>
            </section>
          </>}

          {selected.type==="gap"&&<>
            <section className="graph-detail__section">
              <h4><AlertTriangle/>缺口判断</h4>
              <div className="graph-detail__risk">
                <b>{selected.score<50?"高优先级":selected.score<65?"中优先级":"低优先级"}</b>
                <span>当前证据得分 {selected.score}，建议在面试中进行专项核验。</span>
              </div>
            </section>
            <section className="graph-detail__section">
              <h4><Route/>成长建议</h4>
              <ol className="graph-detail__path">
                {(selectedFit?.path||fitList.find(item=>item.gaps.length)?.path||["补充基础知识","完成岗位项目","复核生产实践"]).map((item,index)=><li key={`${item}-${index}`}><span>{index+1}</span><b>{item}</b></li>)}
              </ol>
            </section>
          </>}

          {selected.type==="skill"&&<>
            <section className="graph-detail__section">
              <h4><Activity/>能力评分</h4>
              <div className="graph-detail__meter"><i style={{width:`${selected.score}%`}}/><b>{selected.score}%</b></div>
              <p className="graph-detail__fact">能力来源 <b>{selected.id==="team"?"项目协作与交付记录":"候选人技能档案与简历证据"}</b></p>
            </section>
            <section className="graph-detail__section">
              <h4><FileText/>简历证据</h4>
              <p className="graph-detail__evidence">{highlightResume(activeCandidate.profileText||"暂无可核验的简历文本。",[selected.label])}</p>
            </section>
            <section className="graph-detail__section">
              <h4><UserRound/>同能力候选人</h4>
              <div className="graph-detail__peers">
                {skillPeers(selected.label).length?skillPeers(selected.label).map(peer=><span key={peer.id}><CandidateAvatar name={peer.name} avatar={peer.avatar}/><b>{peer.name}</b><small>{peer.experienceYears||0} 年经验</small></span>):<p className="graph-detail__empty-text">候选人库中暂无同能力人才</p>}
              </div>
            </section>
          </>}

          <div className="candidate-profile__actions">
            <button className="candidate-profile__action" onClick={()=>setSelectedId("p")}><UserRound size={14}/>返回人物画像</button>
            <button className="candidate-profile__action" onClick={()=>{sessionStorage.setItem("talentmatch-compare-candidate-a",activeCandidate.id);onCompare()}}><GitCompareArrows size={14}/>候选人对比</button>
          </div>
        </>:<div className="candidate-profile__empty">
          <UserRound size={36} strokeWidth={1.2}/>
          <p>请选择候选人<br/>查看详细画像</p>
        </div>}
      </aside>
    </div>
  </div>;
}

function CompareRoute({onBack}:{onBack:()=>void}){return <><div className="page-actions compare-back"><button className="ghost-action spring-hover" onClick={onBack}><ArrowLeft/>返回人岗匹配</button></div><GraphPage/></>}

function ProjectIntro({onOpen}:{onOpen:()=>void}){return <button className="project-intro spring-hover" onClick={onOpen}><Info/><span><b>关于 TalentMatch</b><small>岗位数据、人才评估、知识图谱与向量检索驱动的招聘决策系统</small></span><ArrowUpRight/></button>}

function AboutPage({onBack}:{onBack:()=>void}){return <><div className="page-actions"><button className="ghost-action spring-hover" onClick={onBack}><ArrowLeft/>返回主页</button></div><section className="about-grid"><article><Sparkles/><span>01</span><h3>智能人才评估</h3><p>结合岗位要求、候选人技能、经历、学历与项目证据，形成可解释的人岗匹配结果。</p></article><article><Activity/><span>02</span><h3>能力图谱</h3><p>以左中右关系展示候选人、能力节点和适配岗位，并支持候选人之间的横向比较。</p></article><article><Search/><span>03</span><h3>Milvus 向量检索</h3><p>将人才档案转换为向量写入 Milvus，为相似人才召回、岗位推荐和 RAG 检索提供底层能力。</p></article><article><BriefcaseBusiness/><span>04</span><h3>招聘趋势洞察</h3><p>保留时间维度数据，支持技能热度变化和不同年份的横向对比分析。</p></article></section></>}

function CapabilityPage({onNavigate}:{onNavigate?:(page:PageKey|"matching")=>void}) {
  return (
    <main className="rcg-page">
      <CompetitionErrorBoundary pageName="岗位能力图谱" onNavigateHome={() => onNavigate?.("overview")}>
        <Suspense fallback={<div className="rcg-page-loading" aria-busy="true"><RefreshCw className="spin" size={24} /><p>加载中…</p></div>}><RoleCapabilityGraph /></Suspense>
      </CompetitionErrorBoundary>
    </main>
  );
}
const TREND_CLIENT_TIMEOUT_MS = 20000;

type TrendSeriesPoint = { period: string; demand: number | null };
type TrendPageState = {
  dataTime: string; loading: boolean; switching: boolean; error: string; roleName: string; cacheStatus: string; isStale: boolean; dataSource: string; mode: "change" | "compare";
  summary: { currentDemand: number | null; peakDemand: number | null; recentChange: number | null; changePercent: number | null; changeDirection: "" | "up" | "down"; dataPoints: number; hasTwoPoints: boolean };
  seriesPoints: TrendSeriesPoint[];
};
type TrendRoleOption = { roleId: string; role: string; recordCount?: number };
const emptyTrendSummary = (): TrendPageState["summary"] => ({ currentDemand: null, peakDemand: null, recentChange: null, changePercent: null, changeDirection: "", dataPoints: 0, hasTwoPoints: false });
const emptyTrendSeries = (): TrendSeriesPoint[] => [];

/** Catmull-Rom style cubic path for mini sparklines (real values only). */
function smoothSparkPath(pts: Array<{ x: number; y: number }>): string {
  if (!pts.length) return "";
  if (pts.length === 1) return `M ${pts[0].x} ${pts[0].y}`;
  if (pts.length === 2) return `M ${pts[0].x} ${pts[0].y} L ${pts[1].x} ${pts[1].y}`;
  let d = `M ${pts[0].x} ${pts[0].y}`;
  for (let i = 0; i < pts.length - 1; i++) {
    const p0 = pts[i === 0 ? 0 : i - 1];
    const p1 = pts[i];
    const p2 = pts[i + 1];
    const p3 = pts[i + 2] || p2;
    const cp1x = p1.x + (p2.x - p0.x) / 6;
    const cp1y = p1.y + (p2.y - p0.y) / 6;
    const cp2x = p2.x - (p3.x - p1.x) / 6;
    const cp2y = p2.y - (p3.y - p1.y) / 6;
    d += ` C ${cp1x} ${cp1y}, ${cp2x} ${cp2y}, ${p2.x} ${p2.y}`;
  }
  return d;
}

function TrendBoardChart({ points }: { points: TrendSeriesPoint[] }) {
  const reactId = useRef(`tboard-${Math.random().toString(36).slice(2, 9)}`).current;
  const w = 720;
  const h = 148;
  const padL = 32;
  const padR = 10;
  const padT = 10;
  const padB = 22;
  const plotW = w - padL - padR;
  const plotH = h - padT - padB;
  const real = points.filter(p => p.demand !== null && isFinite(p.demand as number) && (p.demand as number) >= 0);
  const values = points.map(p => (p.demand !== null && isFinite(p.demand) && p.demand >= 0 ? p.demand : null));
  const maxVal = Math.max(1, ...real.map(p => Number(p.demand)));
  const yMax = Math.ceil(maxVal / 10) * 10 || 10;
  const yTicks = [0, 0.25, 0.5, 0.75, 1].map(t => Math.round(yMax * t));
  const n = Math.max(1, points.length);
  const xAt = (i: number) => padL + (n <= 1 ? plotW / 2 : (i * plotW) / (n - 1));
  const yAt = (v: number) => padT + plotH - (v / yMax) * plotH;
  const continuous = values
    .map((v, i) => (v === null ? null : { x: xAt(i), y: yAt(v), v, period: points[i]?.period || "" }))
    .filter((p): p is { x: number; y: number; v: number; period: string } => p !== null);
  const line = smoothSparkPath(continuous.map(p => ({ x: p.x, y: p.y })));
  const area = continuous.length
    ? `${line} L ${continuous[continuous.length - 1].x} ${padT + plotH} L ${continuous[0].x} ${padT + plotH} Z`
    : "";
  const labelEvery = n > 10 ? 2 : 1;
  return <div className="trends-board-chart" role="img" aria-label="关键指标趋势曲线">
    <svg viewBox={`0 0 ${w} ${h}`} preserveAspectRatio="none">
      <defs>
        <linearGradient id={reactId} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#075ECC" stopOpacity=".24" />
          <stop offset="1" stopColor="#075ECC" stopOpacity="0" />
        </linearGradient>
      </defs>
      {yTicks.map(tick => {
        const y = yAt(tick);
        return <g key={tick}>
          <line x1={padL} y1={y} x2={w - padR} y2={y} stroke="#E2EAF4" strokeWidth="1" />
          <text x={padL - 6} y={y + 3} textAnchor="end" fill="#8A9BB3" fontSize="9">{tick}</text>
        </g>;
      })}
      {continuous.length > 1 && <path d={area} fill={`url(#${reactId})`} />}
      {continuous.length > 0 && <path d={line} fill="none" stroke="#075ECC" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" />}
      {continuous.map(p => <circle key={p.period} cx={p.x} cy={p.y} r="3" fill="#075ECC" stroke="#fff" strokeWidth="1.4"><title>{p.period}：{p.v}</title></circle>)}
      {points.map((p, i) => {
        if (i % labelEvery !== 0 && i !== n - 1) return null;
        const label = /^\d{4}-(\d{2})$/.test(p.period) ? `${Number(p.period.slice(5))}月` : p.period.slice(-2);
        return <text key={`x-${p.period}`} x={xAt(i)} y={h - 5} textAnchor="middle" fill="#8A9BB3" fontSize="9">{label}</text>;
      })}
    </svg>
    {!continuous.length && <span className="trends-board-chart__empty">暂无趋势数据</span>}
  </div>;
}

function TrendMonthHeatmap({ points }: { points: TrendSeriesPoint[] }) {
  const demands = points.map(p => p.demand).filter((v): v is number => v !== null && isFinite(v) && v >= 0);
  const peak = Math.max(1, ...demands);
  const cells = points.length ? points : Array.from({ length: 12 }, (_, i) => ({ period: `empty-${i}`, demand: null as number | null }));
  return <div className="trends-month-heat" role="img" aria-label={`共 ${points.length} 个月份，其中 ${demands.length} 个月有真实数据`}>
    {cells.map(point => {
      const level = point.demand === null || !isFinite(point.demand) ? 0 : Math.max(1, Math.min(5, Math.ceil((point.demand / peak) * 5)));
      return <i key={point.period} className={`trends-month-heat__cell trends-month-heat__cell--l${level}`} title={point.demand === null ? `${point.period}：无数据` : `${point.period}：${point.demand}`} />;
    })}
  </div>;
}

function TrendMetricsBoard({
  isCompare, summary, seriesPoints, roleName, yearA, yearB,
}: {
  isCompare: boolean;
  summary: TrendPageState["summary"];
  seriesPoints: TrendSeriesPoint[];
  roleName: string;
  yearA?: string;
  yearB?: string;
}) {
  const s = summary;
  const latestLabel = isCompare ? `${yearB || "对比年"} 合计` : "最新月度需求";
  const latestDesc = s.currentDemand !== null
    ? (isCompare ? `${roleName || "岗位"}全年需求合计` : `${roleName || "岗位"}最新真实月需求`)
    : "暂无可用数据";
  const peakLabel = isCompare ? `${yearA || "起始年"} 合计` : "历史峰值";
  const peakDesc = s.peakDemand !== null
    ? (isCompare ? "起始年全年需求合计" : "所选范围的最高月需求")
    : "暂无可用数据";
  const changeLabel = isCompare ? "同比变化" : "比较变化";
  const changeValue = s.hasTwoPoints && s.recentChange !== null
    ? `${s.recentChange > 0 ? "+" : ""}${s.recentChange.toLocaleString()}`
    : "数据不足";
  const changePct = s.hasTwoPoints && s.changePercent !== null
    ? `${s.changePercent > 0 ? "+" : ""}${Math.round(s.changePercent)}%`
    : null;
  const monthsDesc = s.dataPoints > 0
    ? (isCompare ? "两年合计含数据月份数" : "含真实数据点的月份数")
    : "暂无数据";

  return <section className="trends-metrics-board" aria-label="关键指标看板">
    <div className="trends-bento-l__latest">
      <div className="trends-bento-ribbon">
        <span>{latestLabel}</span>
        <TrendingUp size={14} aria-hidden="true" />
      </div>
      <div className="trends-bento-card__body">
        <b className="trends-bento-value trends-bento-value--primary">{s.currentDemand !== null ? s.currentDemand.toLocaleString() : "--"}</b>
        <small>{latestDesc}</small>
      </div>
    </div>

    <article className="trends-bento-card trends-bento-card--change" aria-label={`${changeLabel} ${changeValue}`}>
      <div className="trends-bento-ribbon">
        <span>{changeLabel}</span>
        <TrendingUp size={14} aria-hidden="true" />
      </div>
      <div className="trends-bento-card__body trends-bento-card__body--change">
        <b className={`trends-bento-value ${s.changeDirection === "up" ? "is-up" : s.changeDirection === "down" ? "is-down" : "trends-bento-value--primary"}`}>{changeValue}</b>
        {changePct ? <em className={s.changeDirection === "up" ? "is-up" : s.changeDirection === "down" ? "is-down" : undefined}>{changePct}</em> : null}
      </div>
    </article>

    <div className="trends-bento-l__chart">
      <TrendBoardChart points={seriesPoints} />
    </div>

    <article className="trends-bento-card trends-bento-card--peak" aria-label={`${peakLabel} ${s.peakDemand ?? "暂无"}`}>
      <div className="trends-bento-ribbon">
        <span>{peakLabel}</span>
        <Activity size={14} aria-hidden="true" />
      </div>
      <div className="trends-bento-card__body">
        <b className="trends-bento-value">{s.peakDemand !== null ? s.peakDemand.toLocaleString() : "--"}</b>
        <small>{peakDesc}</small>
      </div>
    </article>

    <article className="trends-bento-card trends-bento-card--months" aria-label={`有效月份 ${s.dataPoints || 0}`}>
      <div className="trends-bento-ribbon">
        <span>有效月份</span>
        <CalendarDays size={14} aria-hidden="true" />
      </div>
      <div className="trends-bento-card__body trends-bento-card__body--months">
        <div>
          {s.dataPoints > 0
            ? <b className="trends-bento-value trends-bento-value--primary">{s.dataPoints.toLocaleString()}<i>个月</i></b>
            : <b className="trends-bento-value trends-bento-value--primary">--</b>}
          <small>{monthsDesc}</small>
        </div>
        <TrendMonthHeatmap points={seriesPoints} />
      </div>
    </article>
  </section>;
}

const trendRoleDescriptions: Record<string, string> = {
  "AI 算法工程师": "负责算法模型的训练、评估、工程化与业务落地，通常需要同时验证建模能力、数据处理能力和上线效果。",
  "数据工程师": "负责数据采集、清洗、建模与数据管道建设，为分析、算法和业务决策提供稳定的数据基础。",
  "产品经理": "负责识别业务问题、定义产品方案并推动跨团队交付，需要平衡用户价值、业务目标与实现成本。",
  "运营": "负责用户、内容或业务活动的持续运营，通过数据分析和策略执行提升增长、留存与转化。",
  "移动端工程师": "负责移动应用的功能开发、性能优化与稳定性建设，关注多端体验、发布质量和业务迭代效率。",
  "后端工程师": "负责服务端业务逻辑、接口与数据存储建设，重点保障系统性能、可靠性和可扩展性。",
  "设计师": "负责用户体验、交互流程与视觉表达，将业务目标转化为清晰、一致且可落地的产品体验。",
  "云原生 SRE 工程师": "负责云基础设施、可观测性与稳定性治理，通过自动化手段降低故障风险和运维成本。",
  "测试工程师": "负责测试策略、质量验证与缺陷预防，推动自动化测试和研发流程中的质量闭环。",
  "前端工程师": "负责 Web 界面、交互与前端工程体系建设，重点关注用户体验、性能和可维护性。",
};
const trendSkillDescriptions: Record<string, string> = {
  LLM: "大语言模型能力通常用于理解、生成、检索增强和智能工作流，是评估模型应用落地经验的重要技能。",
  Python: "Python 常用于数据处理、算法开发、自动化与服务实现，应结合真实项目验证代码质量和工程化能力。",
  Java: "Java 常用于稳定的服务端系统与企业级应用，应重点考察并发、框架使用、性能和生产问题处理经验。",
  Go: "Go 常用于云原生、高并发服务和基础设施工具，应关注并发模型、服务治理与工程实践。",
  React: "React 是前端界面与复杂交互开发的核心技术之一，应结合组件设计、状态管理和性能优化评估。",
  NLP: "自然语言处理涉及文本理解、分类、抽取与生成，应结合数据、指标和上线效果验证实际能力。",
  RAG: "检索增强生成连接知识检索与大模型生成，应关注召回质量、评测方法、引用可靠性和成本控制。",
  "Machine Learning": "机器学习能力需要同时覆盖特征、训练、评估和部署，不能只依据工具或模型名称判断。",
  "Deep Learning": "深度学习岗位应结合网络结构、训练调优、数据质量和推理性能验证候选人的完整实践。",
  Linux: "Linux 是后端、数据与基础设施岗位的重要基础，应结合排障、性能分析和生产环境经验考察。",
  DevOps: "DevOps 强调研发与交付流程自动化，应关注 CI/CD、环境治理、可观测性和跨团队协作。",
  Design: "设计能力应通过问题拆解、方案推演、规范一致性和最终业务效果综合判断。",
  Product: "产品能力需要结合需求判断、优先级、数据分析与协作推进，不宜只看产出文档数量。",
};
function TrendRoleSkillBrief({ roleName, skill, summary, isCompare }: { roleName: string; skill: string; summary: TrendPageState["summary"]; isCompare: boolean }) {
  const safeRole = roleName || "当前岗位";
  const safeSkill = skill || "所选技能";
  const roleDescription = trendRoleDescriptions[safeRole] || `${safeRole}需要围绕岗位目标、核心任务和交付结果验证候选人的真实胜任能力。`;
  const skillDescription = trendSkillDescriptions[safeSkill] || `${safeSkill}是该岗位当前趋势数据中的关注技能，建议结合项目场景、使用深度和可验证成果进行判断。`;
  const dataSignal = isCompare
    ? summary.hasTwoPoints ? "当前已有跨年度数据，可结合同比变化调整人才画像和招聘节奏。" : "当前缺少可比年份，不建议根据同比结果调整招聘决策。"
    : summary.dataPoints >= 3
      ? `当前有 ${summary.dataPoints} 个真实月份数据，可作为面试题目和人才搜寻关键词的辅助依据。`
      : `当前仅有 ${summary.dataPoints} 个真实月份数据，适合用于发现方向，不宜单独作为人才筛选门槛。`;
  return <section className="trends-role-skill-brief" aria-label={`${safeRole}与${safeSkill}解读`}>
    <header><span>岗位与技能解读</span><h3>{safeRole} · {safeSkill}</h3></header>
    <div className="trends-role-skill-brief__item"><BriefcaseBusiness size={15} /><div><b>岗位定位</b><p>{roleDescription}</p></div></div>
    <div className="trends-role-skill-brief__item"><Sparkles size={15} /><div><b>技能作用</b><p>{skillDescription}</p></div></div>
    <div className="trends-role-skill-brief__item"><Search size={15} /><div><b>HR 关注点</b><p>{dataSignal}</p></div></div>
  </section>;
}
function TrendInsightsPage() {
  const [mode, setMode] = useState<"change" | "compare">("change");
  const [pageState, setPageState] = useState<TrendPageState>({ dataTime: "", loading: false, switching: false, error: "", roleName: "", cacheStatus: "", isStale: false, dataSource: "", mode: "change", summary: emptyTrendSummary(), seriesPoints: emptyTrendSeries() });
  const [refreshTrigger, setRefreshTrigger] = useState(0);
  // ── Shared state lifted from children ──
  const [sharedRole, setSharedRole] = useState("ai-algorithm-engineer");
  const [sharedSkill, setSharedSkill] = useState("");
  const [sharedMonths, setSharedMonths] = useState(0);
  const [sharedYearA, setSharedYearA] = useState("");
  const [sharedYearB, setSharedYearB] = useState("");
  const s = pageState.summary;
  const handleRefresh = () => setRefreshTrigger(t => t + 1);
  const isCompare = mode === "compare";
  return <main className="trends-page">
    <div className="trends-page__inner">
      <section className="trends-page-heading trends-page-heading--actions-only">
        <div className="trends-page-heading__actions">
          {pageState.dataTime && <span className="trends-page-heading__time"><Clock3 size={13} />数据时间：{pageState.dataTime}</span>}
          {pageState.isStale && <span className="trends-page-heading__stale-tag"><Info size={12} />{pageState.cacheStatus === "local-sample" ? "本地样例" : "数据陈旧"}</span>}
          <button className="job-actions__secondary" onClick={handleRefresh} disabled={pageState.loading} type="button">
            <RefreshCw className={pageState.loading ? "spin" : ""} size={15} />
            {pageState.loading ? "更新中" : "获取最新趋势"}
          </button>
        </div>
      </section>
      {pageState.error && <div className="trends-error-banner" role="alert"><AlertTriangle size={16} /><span>{pageState.error}</span><button type="button" className="job-actions__secondary" onClick={handleRefresh}>重试</button></div>}
      {pageState.isStale && !pageState.error && <div className="trends-stale-banner" role="status"><Info size={14} /><span>{pageState.cacheStatus === "local-sample" ? "当前显示本地样例数据（非实时趋势）。启动 Java 服务后自动切换。" : "数据已过期，点击上方「获取最新趋势」刷新。"}</span></div>}
      <section className="trends-dashboard">
        <div className="trends-dashboard__main">
          <div className="trends-view-bar trends-view-bar--tabs-only">
            <nav className="trends-view-tabs" role="tablist" aria-label="趋势视图切换">
              <button type="button" role="tab" aria-selected={mode === "change"} className={mode === "change" ? "trends-view-tabs__active" : ""} onClick={() => setMode("change")}><Activity size={14} />时间变化图</button>
              <button type="button" role="tab" aria-selected={mode === "compare"} className={mode === "compare" ? "trends-view-tabs__active" : ""} onClick={() => setMode("compare")}><GitCompareArrows size={14} />时间对比图</button>
            </nav>
          </div>
          <section className="trends-workspace">
            {mode === "change"
              ? <CachedEvolutionPageV2 onStateChange={setPageState} refreshTrigger={refreshTrigger} mode={mode} sharedRole={sharedRole} setSharedRole={setSharedRole} sharedSkill={sharedSkill} setSharedSkill={setSharedSkill} sharedMonths={sharedMonths} setSharedMonths={setSharedMonths} />
              : <YearComparisonPageV2 onStateChange={setPageState} refreshTrigger={refreshTrigger} mode={mode} sharedRole={sharedRole} setSharedRole={setSharedRole} sharedSkill={sharedSkill} setSharedSkill={setSharedSkill} sharedYearA={sharedYearA} setSharedYearA={setSharedYearA} sharedYearB={sharedYearB} setSharedYearB={setSharedYearB} />}
          </section>
        </div>
        <aside className="trends-dashboard__side" aria-label="趋势摘要">
          <div className="trends-side-heading">
            <span>关键指标</span>
            <small>随岗位与技能同步更新</small>
          </div>
          <TrendMetricsBoard
            isCompare={isCompare}
            summary={s}
            seriesPoints={pageState.seriesPoints}
            roleName={pageState.roleName}
            yearA={sharedYearA}
            yearB={sharedYearB}
          />
          <TrendRoleSkillBrief roleName={pageState.roleName} skill={sharedSkill} summary={s} isCompare={isCompare} />
        </aside>
      </section>
    </div>
  </main>;
}

// ═══════════════════════════════════════════════════════════════════════════════
// Trend chart pure functions & helpers
// ═══════════════════════════════════════════════════════════════════════════════
const monthKey = (value: string) => /^\d{4}-\d{2}$/.test(value) ? value : `${String(value).slice(0, 4)}-01`;
const addMonths = (value: string, offset: number) => { const [year, month] = monthKey(value).split("-").map(Number); const date = new Date(year, month - 1 + offset, 1); return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}`; };

function monthlyRows(series: any[], count: number) {
  const normalized = series.map(row => ({ ...row, period: monthKey(String(row.period)) })).sort((a, b) => a.period.localeCompare(b.period));
  if (!normalized.length) return [];
  const byMonth = new Map(normalized.map(row => [row.period, row]));
  const end = normalized.at(-1)!.period;
  const start = count <= 0 ? normalized[0].period : addMonths(end, 1 - count);
  const months: string[] = [];
  for (let period = start; ; period = addMonths(period, 1)) {
    months.push(period);
    if (period >= end) break;
    if (months.length > 60) break;
  }
  return months.map((period) => byMonth.get(period) || { period, demand: null as number | null, sourceCount: 0 });
}

/** Build multi-segment SVG polylines skipping null values (producing true gaps). */
function gapPolylines(values: (number | null)[], xFor: (i: number) => number, yFor: (v: number) => number): string[] {
  const segments: string[] = [];
  let current: string[] = [];
  for (let i = 0; i < values.length; i++) {
    const v = values[i];
    if (v !== null && isFinite(v) && v >= 0) {
      current.push(`${xFor(i)},${yFor(v)}`);
    } else {
      if (current.length >= 2) segments.push(current.join(" "));
      current = [];
    }
  }
  if (current.length >= 2) segments.push(current.join(" "));
  return segments;
}

/** Return number of consecutive real (non-null, >=0) values at the tail. */
function consecutiveTail(values: (number | null)[]): number {
  let count = 0;
  for (let i = values.length - 1; i >= 0; i--) {
    const v = values[i];
    if (v !== null && isFinite(v) && v >= 0) count++;
    else break;
  }
  return count;
}

// ═══════════════════════════════════════════════════════════════════════════════
// YearComparisonPageV2 — uses shared state, null gap, dynamic summaries
// ═══════════════════════════════════════════════════════════════════════════════
function YearComparisonPageV2({ onStateChange, refreshTrigger, mode, sharedRole, setSharedRole, sharedSkill, setSharedSkill, sharedYearA, setSharedYearA, sharedYearB, setSharedYearB }: {
  onStateChange?: (state: TrendPageState) => void; refreshTrigger?: number; mode: "change" | "compare";
  sharedRole: string; setSharedRole: (v: string) => void; sharedSkill: string; setSharedSkill: (v: string) => void;
  sharedYearA: string; setSharedYearA: (v: string) => void; sharedYearB: string; setSharedYearB: (v: string) => void;
}) {
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(false);
  const [switching, setSwitching] = useState(false);
  const [error, setError] = useState("");
  const [dataTime, setDataTime] = useState("");
  const [cacheStatus, setCacheStatus] = useState("");
  const [isStale, setIsStale] = useState(false);
  const [dataSourceState, setDataSourceState] = useState("");
  const [roleOptions, setRoleOptions] = useState<TrendRoleOption[]>([]);
  const roleRef = useRef(sharedRole);
  const abortRef = useRef<AbortController | null>(null);
  const requestSeqRef = useRef(0);
  const bootstrappedRef = useRef(false);
  const load = async (force: boolean) => {
    if (abortRef.current) abortRef.current.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    const requestedRole = sharedRole;
    const requestSeq = ++requestSeqRef.current;
    setLoading(true); setError("");
    try {
      const payload = await json(`/api/trends?jobId=${encodeURIComponent(requestedRole)}&refresh=${force ? 1 : 0}`, { signal: AbortSignal.any([controller.signal, AbortSignal.timeout(TREND_CLIENT_TIMEOUT_MS)]) });
      if (controller.signal.aborted || requestSeq !== requestSeqRef.current || roleRef.current !== requestedRole) return;
      const evolution = payload.evolution || {};
      const nextRoleOptions = Array.isArray(evolution.roleOptions) ? evolution.roleOptions as TrendRoleOption[] : [];
      if (nextRoleOptions.length) setRoleOptions(nextRoleOptions);
      if (nextRoleOptions.length && !nextRoleOptions.some(item => item.roleId === requestedRole)) {
        setData(null);
        setSwitching(true);
        setSharedRole(nextRoleOptions[0].roleId);
        return;
      }
      setData(evolution);
      setDataTime(payload.generatedAt || payload.cachedAt || "");
      setCacheStatus(payload.cacheStatus || "");
      setIsStale(payload.isStale || false);
      setDataSourceState(payload.dataSource || "");
      const availableSkills = Array.from(new Set((evolution.series || []).map((row: any) => row.skill))) as string[];
      const years = Array.from(new Set((evolution.series || []).map((row: any) => String(row.period).slice(0, 4)))).sort() as string[];
      const selSkill = sharedSkill && availableSkills.includes(sharedSkill) ? sharedSkill : availableSkills[0] || "";
      setSharedSkill(selSkill);
      if (years.length < 2) {
        setSharedYearA("");
        setSharedYearB("");
      } else {
        const selYearA = sharedYearA && years.includes(sharedYearA) ? sharedYearA : years.at(-2) || "";
        setSharedYearA(selYearA);
        const selYearB = sharedYearB && years.includes(sharedYearB) ? sharedYearB : years.at(-1) || "";
        setSharedYearB(selYearB);
      }
    } catch (e: any) {
      if (controller.signal.aborted || requestSeq !== requestSeqRef.current) return;
      setError(e?.message || "数据加载失败，请检查网络后重试");
    } finally {
      if (!controller.signal.aborted && requestSeq === requestSeqRef.current) { setLoading(false); setSwitching(false); }
    }
  };
  useEffect(() => {
    setSwitching(roleRef.current !== sharedRole);
    roleRef.current = sharedRole;
    const force = !bootstrappedRef.current;
    bootstrappedRef.current = true;
    load(force);
    return () => { abortRef.current?.abort(); };
  }, [sharedRole]);
  useEffect(() => { if (refreshTrigger !== undefined && refreshTrigger > 0) load(true); }, [refreshTrigger]);
  const displayRoleOptions = ((data?.roleOptions?.length ? data.roleOptions : roleOptions) || []) as TrendRoleOption[];
  const selectedRoleName = displayRoleOptions.find(item => item.roleId === sharedRole)?.role || "";
  const years = Array.from(new Set((data?.series || []).map((row: any) => String(row.period).slice(0, 4)))).sort() as string[];
  const skills = Array.from(new Set((data?.series || []).map((row: any) => row.skill))) as string[];
  const effectiveSkill = sharedSkill && skills.includes(sharedSkill) ? sharedSkill : skills[0] || "";
  const skillYears = Array.from(new Set((data?.series || [])
    .filter((row: any) => row.skill === effectiveSkill)
    .map((row: any) => String(row.period).slice(0, 4)))).sort() as string[];
  const effectiveYearA = sharedYearA && skillYears.includes(sharedYearA) ? sharedYearA : skillYears.at(-2) || skillYears[0] || "";
  const effectiveYearB = sharedYearB && skillYears.includes(sharedYearB) ? sharedYearB : skillYears.at(-1) || skillYears[0] || "";
  // valuesFor with null for missing months
  const valuesForNullable = (year: string) => Array.from({ length: 12 }, (_, index) => {
    const monthPeriod = `${year}-${String(index + 1).padStart(2, "0")}`;
    const matches = (data?.series || []).filter((row: any) => row.skill === effectiveSkill && monthKey(String(row.period)) === monthPeriod);
    if (!matches.length) return null as number | null;
    return matches.reduce((sum: number, row: any) => sum + (Number(row.demand) || 0), 0);
  });
  const valuesA = valuesForNullable(effectiveYearA);
  const valuesB = valuesForNullable(effectiveYearB);
  const numericA = valuesA.filter((v): v is number => v !== null);
  const numericB = valuesB.filter((v): v is number => v !== null);
  const allNumeric = [...numericA, ...numericB];
  const max = Math.max(1, ...allNumeric);
  const totalA = numericA.reduce((sum, v) => sum + v, 0);
  const totalB = numericB.reduce((sum, v) => sum + v, 0);
  const difference = totalB - totalA;
  const roleName = selectedRoleName || data?.title || "岗位";
  const months = Array.from({ length: 12 }, (_, index) => `${String(index + 1).padStart(2, "0")}月`);
  const dataForA = numericA.length > 0; const dataForB = numericB.length > 0;
  const hasComparableYears = skillYears.length >= 2 && effectiveYearA !== effectiveYearB;
  const safeX = (i: number) => 20 + i * (960 / 11); // 12 points, 11 gaps
  const safeY = (v: number) => 315 - (v / max) * 280;
  const polyA = gapPolylines(valuesA.map(v => v === null ? null : v), safeX, safeY);
  const polyB = gapPolylines(valuesB.map(v => v === null ? null : v), safeX, safeY);
  const totalAForSummary = effectiveYearA ? totalA : 0;
  const realMonthsA = numericA.length; const realMonthsB = numericB.length;
  const isEmptyRole = data?.isEmpty === true;
  const showSwitching = switching && loading;
  useEffect(() => {
    if (!onStateChange) return;
    if (showSwitching || (loading && !data)) {
      onStateChange({ dataTime: "", loading: true, switching: showSwitching, error: "", roleName, cacheStatus: "", isStale: false, dataSource: "", mode, summary: emptyTrendSummary(), seriesPoints: emptyTrendSeries() });
      return;
    }
    const seriesPoints: TrendSeriesPoint[] = hasComparableYears
      ? valuesB.map((demand, index) => ({ period: `${effectiveYearB}-${String(index + 1).padStart(2, "0")}`, demand }))
      : emptyTrendSeries();
    const changePercent = hasComparableYears && dataForA && dataForB && totalAForSummary !== 0
      ? (difference / Math.abs(totalAForSummary)) * 100
      : null;
    onStateChange({
      dataTime: dataTime ? timeText(new Date(dataTime)) : "", loading, switching: switching && loading, error, roleName, cacheStatus, isStale, dataSource: dataSourceState, mode,
      summary: {
        currentDemand: hasComparableYears ? totalB : null,
        peakDemand: hasComparableYears ? totalAForSummary : null,
        recentChange: hasComparableYears && dataForA && dataForB ? difference : null,
        changePercent,
        changeDirection: hasComparableYears && difference > 0 ? "up" : hasComparableYears && difference < 0 ? "down" : "",
        dataPoints: hasComparableYears ? realMonthsA + realMonthsB : 0,
        hasTwoPoints: !!(hasComparableYears && dataForA && dataForB),
      },
      seriesPoints,
    });
  }, [dataTime, loading, switching, error, roleName, cacheStatus, isStale, totalB, difference, effectiveYearA, effectiveYearB, hasComparableYears, dataForA, dataForB, realMonthsA, realMonthsB, valuesA.join(","), valuesB.join(","), totalAForSummary]);
  const handleRoleChange = (nextRole: string) => {
    if (nextRole === sharedRole) return;
    setSwitching(true);
    setError("");
    setData(null);
    setSharedRole(nextRole);
  };
  return <div className="trends-chart-card" aria-busy={loading}>
    <div className="trends-toolbar trends-toolbar--four" role="group" aria-label="趋势对比筛选">
      <label className="trends-toolbar__field"><span>特定岗位</span><select value={sharedRole} onChange={e => handleRoleChange(e.target.value)}>{displayRoleOptions.map(item => <option value={item.roleId} key={item.roleId}>{item.role}</option>)}</select></label>
      <label className="trends-toolbar__field"><span>技能趋势</span><select value={effectiveSkill} disabled={loading} onChange={e => setSharedSkill(e.target.value)}>{skills.map((item: string) => <option key={item}>{item}</option>)}</select></label>
      <label className="trends-toolbar__field"><span>起始年份</span><select value={effectiveYearA} disabled={loading || skillYears.length < 2} onChange={e => setSharedYearA(e.target.value)}>{skillYears.map((year: string) => <option key={year}>{year}</option>)}</select></label>
      <label className="trends-toolbar__field"><span>对比年份</span><select value={effectiveYearB} disabled={loading || skillYears.length < 2} onChange={e => setSharedYearB(e.target.value)}>{skillYears.map((year: string) => <option key={year}>{year}</option>)}</select></label>
    </div>
    {data?.qualityLevel === "limited" && <div className="trends-quality-banner" role="status"><Info size={15} /><span>{data.qualityNote}</span></div>}
    {showSwitching ? <div className="trends-empty trends-empty--switching" role="status" aria-live="polite"><div className="trends-spinner" /><p>正在加载"{roleName}"的招聘趋势...</p><small>岗位列表仍可切换，页面只会显示最后一次选择的结果</small></div>
      : loading && !data ? <div className="trends-empty"><div className="trends-spinner" /><p>正在读取月度趋势...</p></div>
        : !data && error ? <div className="trends-empty" role="alert"><AlertTriangle size={20} /><p>{error}</p><button type="button" className="job-actions__secondary" onClick={() => load(true)}>重试</button></div>
          : isEmptyRole ? <div className="trends-empty"><CalendarDays size={20} /><p>{data?.emptyReason || "该岗位暂无可对比的趋势数据"}</p></div>
          : !data && years.length < 2 ? <div className="trends-empty"><CalendarDays size={20} /><p>当前数据不足两个年份，暂时无法进行时间对比。</p></div>
            : !data ? <div className="trends-empty"><CalendarDays size={20} /><p>暂无对比数据。</p></div>
              : <>
                {error && <div className="trends-error-banner" role="alert" style={{ marginBottom: 16 }}><AlertTriangle size={14} /><span>{error}</span><button type="button" className="job-actions__secondary" onClick={() => load(true)} style={{ marginLeft: "auto" }}>重试</button></div>}
                {skillYears.length < 2 ? <div className="trends-empty trends-empty--explain"><CalendarDays size={22} /><p>当前没有可用的跨年度对比数据</p><small>"{effectiveSkill || "所选技能"}"目前仅覆盖 {skillYears[0] || "一个"} 年。时间对比需要同一技能至少覆盖两个不同年份；系统不会用 0 补齐缺失年份，以免误导招聘判断。</small></div>
                  : <>
                    <div className="trends-chart-header"><div><h3 className="trends-chart-title">{effectiveSkill || "技能"} · {roleName}</h3><span className="trends-chart-subtitle">按月对齐比较 · {effectiveYearA} 合计 <b>{totalA.toLocaleString()}</b>（{numericA.length}个月）· {effectiveYearB} 合计 <b>{totalB.toLocaleString()}</b>（{numericB.length}个月）</span></div><div className="trends-chart-legend"><span className="trends-legend-year-a"><i />{effectiveYearA}</span><span className="trends-legend-year-b"><i />{effectiveYearB}</span></div></div>
                    <div className="trends-canvas trends-canvas--compare">
                      <div className="trends-canvas__axis"><span>{max}</span><span>{Math.round(max * .66)}</span><span>{Math.round(max * .33)}</span><span>0</span></div>
                      <svg viewBox="0 0 1000 340" preserveAspectRatio="none" aria-label={`${effectiveYearA}年与${effectiveYearB}年${effectiveSkill || "技能"}月度需求对比`}>
                        {polyA.map((pts, i) => <polyline key={`a-${i}`} points={pts} fill="none" stroke="#075ECC" strokeWidth="3" />)}
                        {polyB.map((pts, i) => <polyline key={`b-${i}`} points={pts} fill="none" stroke="#C00072" strokeWidth="3" />)}
                        {valuesA.map((value, index) => value !== null ? <circle key={`a-${index}`} cx={safeX(index)} cy={safeY(value)} r="5" fill="#FFFFFF" stroke="#075ECC" strokeWidth="3"><title>{effectiveYearA}年{months[index]}：{value}</title></circle> : null)}
                        {valuesB.map((value, index) => value !== null ? <circle key={`b-${index}`} cx={safeX(index)} cy={safeY(value)} r="5" fill="#FFFFFF" stroke="#C00072" strokeWidth="3"><title>{effectiveYearB}年{months[index]}：{value}</title></circle> : null)}
                      </svg>
                    </div>
                    <div className="trends-canvas__timeaxis" style={{ "--trend-columns": months.length } as CSSProperties}>{months.map((month: string) => <span key={month}>{month}</span>)}</div>
                    <div className="trends-insight"><GitCompareArrows size={16} /><p>{difference > 0 ? `${effectiveYearB} 年全年需求比 ${effectiveYearA} 年增加 ${difference.toLocaleString()}` : difference < 0 ? `${effectiveYearB} 年全年需求比 ${effectiveYearA} 年减少 ${Math.abs(difference).toLocaleString()}` : `两个年份全年需求总量一致`}；含数据月份：{effectiveYearA} 年 {numericA.length}/12、{effectiveYearB} 年 {numericB.length}/12。</p></div>
                    {loading && data && <div className="trends-chart-card__busy" aria-live="polite">更新中...</div>}
                  </>}
              </>}
  </div>;
}

// ═══════════════════════════════════════════════════════════════════════════════
// CachedEvolutionPageV2 — shared state, gap polylines, conescutive forecast
// ═══════════════════════════════════════════════════════════════════════════════
function CachedEvolutionPageV2({ onStateChange, refreshTrigger, mode, sharedRole, setSharedRole, sharedSkill, setSharedSkill, sharedMonths, setSharedMonths }: {
  onStateChange?: (state: TrendPageState) => void; refreshTrigger?: number; mode: "change" | "compare";
  sharedRole: string; setSharedRole: (v: string) => void; sharedSkill: string; setSharedSkill: (v: string) => void;
  sharedMonths: number; setSharedMonths: (v: number) => void;
}) {
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(false);
  const [switching, setSwitching] = useState(false);
  const [error, setError] = useState("");
  const [dataTime, setDataTime] = useState("");
  const [cacheStatus, setCacheStatus] = useState("");
  const [isStale, setIsStale] = useState(false);
  const [dataSourceState, setDataSourceState] = useState("");
  const [roleOptions, setRoleOptions] = useState<TrendRoleOption[]>([]);
  const roleRef = useRef(sharedRole);
  const abortRef = useRef<AbortController | null>(null);
  const requestSeqRef = useRef(0);
  const bootstrappedRef = useRef(false);
  const load = async (force: boolean) => {
    if (abortRef.current) abortRef.current.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    const requestedRole = sharedRole;
    const requestSeq = ++requestSeqRef.current;
    setLoading(true); setError("");
    try {
      const payload = await json(`/api/trends?jobId=${encodeURIComponent(requestedRole)}&refresh=${force ? 1 : 0}`, { signal: AbortSignal.any([controller.signal, AbortSignal.timeout(TREND_CLIENT_TIMEOUT_MS)]) });
      if (controller.signal.aborted || requestSeq !== requestSeqRef.current || roleRef.current !== requestedRole) return;
      const evolution = payload.evolution || {};
      const nextRoleOptions = Array.isArray(evolution.roleOptions) ? evolution.roleOptions as TrendRoleOption[] : [];
      if (nextRoleOptions.length) setRoleOptions(nextRoleOptions);
      if (nextRoleOptions.length && !nextRoleOptions.some(item => item.roleId === requestedRole)) {
        setData(null);
        setSwitching(true);
        setSharedRole(nextRoleOptions[0].roleId);
        return;
      }
      setData(evolution);
      setDataTime(payload.generatedAt || payload.cachedAt || "");
      setCacheStatus(payload.cacheStatus || "");
      setIsStale(payload.isStale || false);
      setDataSourceState(payload.dataSource || "");
      const available = Array.from(new Set((evolution.series || []).map((x: any) => x.skill))) as string[];
      const selSkill = sharedSkill && available.includes(sharedSkill) ? sharedSkill : available[0] || "";
      setSharedSkill(selSkill);
    } catch (e: any) {
      if (controller.signal.aborted || requestSeq !== requestSeqRef.current) return;
      setError(e?.message || "数据加载失败，请检查网络后重试");
    } finally {
      if (!controller.signal.aborted && requestSeq === requestSeqRef.current) { setLoading(false); setSwitching(false); }
    }
  };
  useEffect(() => {
    setSwitching(roleRef.current !== sharedRole);
    roleRef.current = sharedRole;
    const force = !bootstrappedRef.current;
    bootstrappedRef.current = true;
    load(force);
    return () => { abortRef.current?.abort(); };
  }, [sharedRole]);
  useEffect(() => { if (refreshTrigger !== undefined && refreshTrigger > 0) load(true); }, [refreshTrigger]);
  const displayRoleOptions = ((data?.roleOptions?.length ? data.roleOptions : roleOptions) || []) as TrendRoleOption[];
  const selectedRoleName = displayRoleOptions.find(item => item.roleId === sharedRole)?.role || "";
  const skills = Array.from(new Set((data?.series || []).map((x: any) => x.skill))) as string[];
  const effectiveSkill = sharedSkill && skills.includes(sharedSkill) ? sharedSkill : skills[0] || "";
  const all = (data?.series || []).filter((x: any) => x.skill === effectiveSkill);
  const rows = monthlyRows(all, sharedMonths);
  const historicalValues = rows.map((row: any) => row.demand === null ? null : Number(row.demand)) as (number | null)[];
  const validValues = historicalValues.filter((v): v is number => v !== null && isFinite(v) && v >= 0);
  const last = validValues.length ? validValues[validValues.length - 1] : 0;
  // Prediction: require ≥3 CONSECUTIVE real months at tail
  const FORECAST_MIN_CONSECUTIVE = 3;
  const consecutiveReal = consecutiveTail(historicalValues);
  const canForecast = consecutiveReal >= FORECAST_MIN_CONSECUTIVE;
  let forecast: Array<{ period: string; demand: number }> = [];
  if (canForecast) {
    const tail = historicalValues.slice(-Math.min(4, consecutiveReal)).filter((value): value is number => value !== null);
    const rawStep = tail.length > 1 ? (tail.slice(1).reduce((sum, v, i) => sum + v - tail[i], 0) / (tail.length - 1)) : 0;
    const stepLimit = Math.max(1, last * 0.2);
    const step = Math.max(-stepLimit, Math.min(stepLimit, rawStep));
    let projected = last;
    forecast = Array.from({ length: 6 }, (_, index) => {
      projected = Math.max(0, Math.round(projected + step));
      return { period: addMonths(rows.at(-1)?.period || monthKey(new Date().toISOString().slice(0, 7)), index + 1), demand: projected };
    });
  }
  const combinedValues = [...validValues, ...forecast.map(item => item.demand)];
  const max = Math.max(1, ...combinedValues);
  const totalCount = rows.length + (canForecast ? forecast.length : 0);
  const safeX = (i: number) => 20 + i * (960 / Math.max(1, totalCount - 1));
  const safeY = (v: number) => 315 - (v / max) * 280;
  // Gapped polyline segments for history data
  const historySegments = gapPolylines(historicalValues, safeX, (v) => safeY(v));
  // Forecast: starts at last real history point (x = rows.length - 1, but that may be before nulls)
  // Find index of last non-null point
  const lastRealIndex = (() => { for (let i = historicalValues.length - 1; i >= 0; i--) { if (historicalValues[i] !== null) return i; } return -1; })();
  const forecastSegments: string[] = [];
  if (canForecast && lastRealIndex >= 0) {
    let pts = [`${safeX(lastRealIndex)},${safeY(last)}`];
    forecast.forEach((f, i) => pts.push(`${safeX(rows.length + i)},${safeY(f.demand)}`));
    forecastSegments.push(pts.join(" "));
  }
  const predictionStart = lastRealIndex >= 0 ? safeX(lastRealIndex) : 0;
  const axisRows = [...rows, ...(canForecast ? forecast : [])];
  const roleName = selectedRoleName || data?.title || "岗位";
  const hasData = validValues.length > 0;
  const hasMultiple = validValues.length >= 2;
  const isEmptyRole = data?.isEmpty === true;
  const showSwitching = switching && loading;
  useEffect(() => {
    if (!onStateChange) return;
    const currentDemand = validValues.length ? last : null;
    const peakDemand = validValues.length ? Math.max(...validValues) : null;
    const hasTwo = validValues.length >= 2;
    const prev = hasTwo ? validValues[validValues.length - 2] : null;
    const curr = hasTwo ? validValues[validValues.length - 1] : null;
    const diff = hasTwo && prev !== null && curr !== null ? curr - prev : null;
    const changePercent = hasTwo && prev !== null && prev !== 0 && diff !== null ? (diff / Math.abs(prev)) * 100 : null;
    const seriesPoints: TrendSeriesPoint[] = rows.map((row: any) => ({
      period: String(row.period),
      demand: row.demand === null || row.demand === undefined || !isFinite(Number(row.demand)) ? null : Number(row.demand),
    }));
    if (showSwitching || (loading && !data)) {
      onStateChange({ dataTime: "", loading: true, switching: showSwitching, error: "", roleName, cacheStatus: "", isStale: false, dataSource: "", mode, summary: emptyTrendSummary(), seriesPoints: emptyTrendSeries() });
      return;
    }
    onStateChange({
      dataTime: dataTime ? timeText(new Date(dataTime)) : "", loading, switching: showSwitching, error, roleName, cacheStatus, isStale, dataSource: dataSourceState, mode,
      summary: {
        currentDemand,
        peakDemand,
        recentChange: diff,
        changePercent,
        changeDirection: diff !== null && diff > 0 ? "up" : diff !== null && diff < 0 ? "down" : "",
        dataPoints: validValues.length,
        hasTwoPoints: hasTwo,
      },
      seriesPoints,
    });
  }, [dataTime, loading, switching, error, roleName, cacheStatus, isStale, historicalValues.map(v => String(v)).join(","), sharedMonths, mode, rows.map((r: any) => `${r.period}:${r.demand}`).join("|")]);
  const handleRoleChange = (nextRole: string) => {
    if (nextRole === sharedRole) return;
    setSwitching(true);
    setError("");
    setData(null);
    setSharedRole(nextRole);
  };
  return <div className="trends-chart-card" aria-busy={loading}>
    <div className="trends-toolbar" role="group" aria-label="趋势变化筛选">
      <label className="trends-toolbar__field"><span>特定岗位</span><select value={sharedRole} onChange={e => handleRoleChange(e.target.value)}>{displayRoleOptions.map(item => <option key={item.roleId} value={item.roleId}>{item.role}{typeof item.recordCount === "number" ? `（${item.recordCount}）` : ""}</option>)}</select></label>
      <label className="trends-toolbar__field"><span>技能趋势</span><select value={effectiveSkill} disabled={loading} onChange={e => setSharedSkill(e.target.value)}>{skills.map((x: string) => <option key={x}>{x}</option>)}</select></label>
      <div className="trends-toolbar__range"><span>历史范围</span><div className="trends-toolbar__pills">{[["12", "12个月"], ["24", "24个月"], ["0", "全部"]].map(([n, l]) => <button type="button" disabled={loading} className={sharedMonths === Number(n) ? "trends-pill--active" : ""} onClick={() => setSharedMonths(Number(n))} key={n}>{l}</button>)}</div></div>
    </div>
    {data?.qualityLevel === "limited" && <div className="trends-quality-banner" role="status"><Info size={15} /><span>{data.qualityNote}</span></div>}
    {showSwitching ? <div className="trends-empty trends-empty--switching" role="status" aria-live="polite"><div className="trends-spinner" /><p>正在加载"{roleName}"的招聘趋势...</p><small>岗位列表仍可切换，页面只会显示最后一次选择的结果</small></div>
      : isEmptyRole ? <div className="trends-empty"><CalendarDays size={20} /><p>{data?.emptyReason || "该岗位无趋势数据"}</p></div>
        : loading && !data ? <div className="trends-empty"><div className="trends-spinner" /><p>正在读取趋势数据...</p></div>
          : !hasData && error ? <div className="trends-empty" role="alert"><AlertTriangle size={20} /><p>{error}</p><button type="button" className="job-actions__secondary" onClick={() => load(true)}>重试</button></div>
            : !hasData ? <div className="trends-empty"><CalendarDays size={20} /><p>暂无趋势数据，请切换岗位或技能后重试。</p></div>
              : <>
                {error && <div className="trends-error-banner" role="alert" style={{ marginBottom: 16 }}><AlertTriangle size={14} /><span>{error}</span><button type="button" className="job-actions__secondary" onClick={() => load(true)} style={{ marginLeft: "auto" }}>重试</button></div>}
                <div className="trends-chart-header"><div><h3 className="trends-chart-title">{effectiveSkill || "技能"} · {roleName}</h3><span className="trends-chart-subtitle">最新月度需求 <b>{last.toLocaleString()}</b> · {rows[0]?.period || ""}～{rows.at(-1)?.period || ""} · 有效数据 {validValues.length} 个月{canForecast ? " · 基于" + consecutiveReal + "个连续真实月估算" : " · 连续真实月不足" + FORECAST_MIN_CONSECUTIVE + "个，无法估算"}</span></div><div className="trends-chart-legend"><span className="trends-legend-history"><i />历史数据</span>{canForecast && <span className="trends-legend-forecast"><i />估算参考</span>}</div></div>
                <div className="trends-canvas trends-canvas--forecast">
                  <div className="trends-canvas__axis"><span>{max}</span><span>{Math.round(max * .66)}</span><span>{Math.round(max * .33)}</span><span>0</span></div>
                  <svg viewBox="0 0 1000 340" preserveAspectRatio="none" aria-label={`${effectiveSkill || "技能"}历史趋势${canForecast ? "与未来6个月估算" : ""}`}>
                    <defs><linearGradient id="trendsArea" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#075ECC" stopOpacity=".14" /><stop offset="1" stopColor="#075ECC" stopOpacity="0" /></linearGradient></defs>
                    {canForecast && predictionStart > 0 && <rect x={predictionStart} y="0" width={1000 - predictionStart} height="340" fill="#E8F1FD" opacity=".5" />}
                    {historySegments.map((pts, i) => <polyline key={`h-${i}`} points={pts} fill="none" stroke="#075ECC" strokeWidth="3" />)}
                    {forecastSegments.map((pts, i) => <polyline key={`f-${i}`} className="trends-forecast-line" points={pts} fill="none" stroke="#C00072" strokeWidth="3" strokeDasharray="12 8" />)}
                    {canForecast && predictionStart > 0 && <line x1={predictionStart} y1="10" x2={predictionStart} y2="330" stroke="#C00072" strokeWidth="1.5" strokeDasharray="4 6" opacity=".4" />}
                    {canForecast && predictionStart > 0 && <text x={Math.min(900, predictionStart + 12)} y="22" fill="#C00072" fontSize="12" fontFamily="'Noto Sans SC',sans-serif">估算区间</text>}
                    {rows.map((row: any, index: number) => row.demand !== null ? <circle key={row.period} cx={safeX(index)} cy={safeY(Number(row.demand))} r="5" fill="#FFFFFF" stroke="#075ECC" strokeWidth="2.5"><title>{row.period}：{row.demand}</title></circle> : null)}
                    {canForecast && forecast.map((row, index) => <circle key={row.period} cx={safeX(rows.length + index)} cy={safeY(row.demand)} r="5" fill="#FDE8F2" stroke="#C00072" strokeWidth="2.5"><title>{row.period} 估算参考：{row.demand}</title></circle>)}
                  </svg>
                </div>
                <div className="trends-canvas__timeaxis" style={{ "--trend-columns": axisRows.length } as CSSProperties}>{axisRows.map((row: any, index: number) => {
                  const labelStep = axisRows.length > 30 ? 4 : axisRows.length > 18 ? 2 : 1;
                  const showLabel = index % labelStep === 0 || index === axisRows.length - 1 || (canForecast && index === rows.length);
                  return <span className={canForecast && index >= rows.length ? "trends-timeaxis--predicted" : ""} key={row.period}>{showLabel ? row.period.slice(2) : ""}{canForecast && index === rows.length ? <b>估算</b> : null}</span>;
                })}</div>
                <div className="trends-insight"><TrendingUp size={16} /><p>{canForecast ? `基于最后 ${consecutiveReal} 个连续真实月份的线性趋势外推，仅作参考，不代表确定性预测。` : `连续真实数据点不足 ${FORECAST_MIN_CONSECUTIVE} 个月（当前最后连续 ${consecutiveReal} 个月），无法进行趋势外推。`}</p></div>
                {loading && data && <div className="trends-chart-card__busy" aria-live="polite">更新中...</div>}
              </>}
  </div>;
}

function Stat({label,value,tone="purple",onClick,help}:{label:string;value:string|number;tone?:string;onClick?:()=>void;help?:string}){const content=<><span>{label}</span><div><b className={tone}>{value}</b>{onClick&&<ArrowUpRight/>}</div>{help&&<small>{help}</small>}</>;return onClick?<button className="stat-card actionable spring-hover" onClick={onClick}>{content}</button>:<div className="stat-card">{content}</div>}

function MetricCard({label,value,icon:Icon,tone="blue",onClick,description,ariaLabel}:{label:string;value:number|string;icon?:React.ComponentType<{size?:number}>;tone?:"blue"|"mint"|"cyan";onClick?:()=>void;description?:string;ariaLabel?:string}){
  const valueClass=tone==="mint"?"job-stat-card__value job-stat-card__value--mint":tone==="cyan"?"job-stat-card__value job-stat-card__value--cyan":"job-stat-card__value";
  const content=<>
    <p className="job-stat-card__label">{label} {Icon&&<Icon size={16}/>}</p>
    <h3 className={valueClass}>{typeof value==="number"?value.toLocaleString():value}</h3>
    {description&&<p className="job-stat-card__sub">{description}</p>}
  </>;
  return onClick?<button className="job-stat-card" onClick={onClick} aria-label={ariaLabel||label}>{content}</button>:<div className="job-stat-card" role="status" aria-label={ariaLabel||label}>{content}</div>;
}

function JobsPage({workspace,onNavigate,activeJobSection,onJobSectionChange}:{workspace:boolean;onNavigate?:(page:PageKey|"matching")=>void;activeJobSection?:JobSectionKey;onJobSectionChange?:(section:JobSectionKey)=>void}){
  const pageSize=workspace?6:12;
  const [remoteJobs,setRemoteJobs]=useState<JobRow[]>([]);
  const [localJobs,setLocalJobs]=useState<JobRow[]>([]);
  const [total,setTotal]=useState(0);
  const [page,setPage]=useState(1);
  const [candidates,setCandidates]=useState<CandidateRow[]>([]);
  const [interviews,setInterviews]=useState<InterviewRow[]>([]);
  const [assessments,setAssessments]=useState<AssessmentRow[]>([]);
  const [error,setError]=useState("");
  const [loading,setLoading]=useState(false);
  const [updated,setUpdated]=useState(timeText());
  const [query,setQuery]=useState(()=>sessionStorage.getItem("talentmatch-focus-job-title")||"");
  const [selected,setSelected]=useState<JobRow|null>(null);
  const [adding,setAdding]=useState(false);
  const [candidatePanel,setCandidatePanel]=useState(false);
  const [interviewPanel,setInterviewPanel]=useState(false);
  const [crawler,setCrawler]=useState<any>(null);
  const focusJobRef=useRef({id:sessionStorage.getItem("talentmatch-focus-job-id")||"",title:sessionStorage.getItem("talentmatch-focus-job-title")||""});
  const [jobsTab,setJobsTab]=useState<string>(()=>{const s=activeJobSection||sessionStorage.getItem("talentmatch-job-section")||"jobs";if(s==="evidence"){sessionStorage.setItem("talentmatch-job-section","evolution");return"evolution"}return s});
  useEffect(()=>{if(activeJobSection)setJobsTab(activeJobSection)},[activeJobSection]);
  /* ── Overview data for job management homepage ── */
  const [overview,setOverview]=useState<{discoveryTotal:number|null;discoveryPending:number|null;discoveryError:boolean}>({discoveryTotal:null,discoveryPending:null,discoveryError:false});
  useEffect(()=>{if(workspace)return;
    authJson("/api/platform/storage/api/competition/discoveries").then(data=>{if(!Array.isArray(data?.items))throw new Error("discoveries.items不是数组");const items=data.items;setOverview(prev=>({...prev,discoveryTotal:items.length,discoveryPending:items.filter((i:any)=>i.review_status==="pending").length,discoveryError:false}))}).catch(()=>setOverview(prev=>({...prev,discoveryError:true})));
  },[workspace]);
  const totalRef=useRef(0); // persist last-known total across failed requests
  const load=async(targetPage=1,_append=false,search=query)=>{
    setLoading(true);setError("");
    const searchPart=search.trim()?`&keyword=${encodeURIComponent(search.trim())}`:"";
    const [jobResult,hrResult,assessmentResult,crawlerResult]=await Promise.allSettled([
      json(`/api/platform/storage/api/search/jobs?page=${targetPage}&page_size=${pageSize}${searchPart}`),
      json("/api/hr/state"),
      json("/api/assessments"),
      json("/api/crawler/status"),
    ]);
    const hr=hrResult.status==="fulfilled"?hrResult.value:{candidates:[],interviews:[],jobs:[]};
    if(jobResult.status==="fulfilled"){
      const rows=normalizeJobs(jobResult.value);
      const newTotal=Number(jobResult.value.total||rows.length);
      totalRef.current=newTotal;
      setRemoteJobs(rows);
      setTotal(newTotal);
      setPage(targetPage);
      setError("");
    }else{
      const reason=jobResult.reason;
      const msg=reason instanceof Error?reason.message:String(reason||"");
      if(msg.includes("401")||msg.includes("登录")||msg.includes("Unauthorized")){setError("登录已过期，请刷新页面重新登录")}
      else if(msg.includes("403")){setError("无权限访问岗位数据")}
      else{setRemoteJobs([]);setTotal(totalRef.current>0?totalRef.current:-1);setError("岗位搜索服务暂未启动，候选人、面试和评估数据仍已正常读取。")}
    }
    const local=(hr.jobs||[]).map((x:any)=>({...x,name:x.name||x.title})).filter((x:JobRow)=>!search.trim()||`${x.name}${x.company}${x.city}`.toLowerCase().includes(search.toLowerCase()));
    setLocalJobs(local);
    setCandidates(hr.candidates||[]);
    setInterviews(hr.interviews||[]);
    setAssessments(assessmentResult.status==="fulfilled"?assessmentResult.value.items||[]:[]);
    if(crawlerResult.status==="fulfilled")setCrawler(crawlerResult.value);
    setUpdated(timeText());
    setLoading(false);
  };
  useEffect(()=>{load(1,false,"")},[]);
  useEffect(()=>{const panel=sessionStorage.getItem("talentmatch-open-hr-panel");if(panel==="interviews")setInterviewPanel(true);if(panel==="candidates")setCandidatePanel(true);if(panel)sessionStorage.removeItem("talentmatch-open-hr-panel")},[]);
  useEffect(()=>{if(workspace)return;const timer=setTimeout(()=>load(1,false,query),350);return ()=>clearTimeout(timer)},[query,workspace]);
  const totalPages=Math.max(1,Math.ceil(Math.max(total,0)/pageSize));
  const goToPage=(next:number)=>{
    if(workspace||loading)return;
    const clamped=Math.min(totalPages,Math.max(1,next));
    if(clamped===page)return;
    load(clamped,false,query).then(()=>{
      document.getElementById("all-jobs-section")?.scrollIntoView({behavior:"smooth",block:"start"});
    });
  };
  const jobs=[...localJobs,...remoteJobs];
  const filtered=workspace?jobs.slice(0,6):(page===1?[...localJobs,...remoteJobs]:remoteJobs);
  useEffect(()=>{const request=focusJobRef.current;if(!request.id&&!request.title)return;const normalize=(value:string)=>value.replace(/\s+/g,"").toLowerCase();const target=jobs.find(item=>item.id===request.id)||jobs.find(item=>normalize(item.name)===normalize(request.title));if(!target)return;setSelected(target);focusJobRef.current={id:"",title:""};sessionStorage.removeItem("talentmatch-focus-job-id");sessionStorage.removeItem("talentmatch-focus-job-title")},[jobs]);
  const average=assessments.length?Math.round(assessments.reduce((sum,x)=>sum+x.score,0)/assessments.length):null;
  const add=async(job:JobRow)=>{const saved=await json("/api/hr/jobs",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(job)});setLocalJobs(x=>[{...saved,name:saved.name||saved.title},...x]);setAdding(false);setUpdated(timeText());setSelected({...saved,name:saved.name||saved.title})};
  const deleteLocalJob=async(jobId:string)=>{await json(`/api/hr/jobs/${jobId}`,{method:"DELETE"});setLocalJobs(x=>x.filter(j=>j.id!==jobId));setSelected(null);setUpdated(timeText())};
  const runCrawler=async()=>{try{const state=await json("/api/crawler/refresh",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({mode:"quick",target:1000})});setCrawler(state);setUpdated(timeText());load(1,false,query)}catch(e){setError(e instanceof Error?e.message:"岗位采集启动失败")}};
  const rangeStart=total<=0?0:(page-1)*pageSize+1;
  const rangeEnd=total<=0?0:Math.min(page*pageSize,total);
  const m=meta.jobs;
  return <main className="platform-main" style={{padding:0,margin:0,maxWidth:"100%"}}>
    <div style={{maxWidth:1280,margin:"0 auto",padding:"0 32px 32px"}}>
      {/* ── Left-aligned heading ── */}
      <section className="jobs-page-heading jobs-page-heading--actions-only" aria-label={m.title}>
        <div className="jobs-page-heading__actions">
          <span className="job-actions__time"><Clock3 size={13}/>更新时间：{updated}</span>
          {!workspace&&<button className="job-actions__secondary" onClick={runCrawler} disabled={crawler?.status==="running"}><Sparkles size={15}/>{crawler?.status==="running"?"采集中…":"快速采集"}</button>}
        </div>
      </section>
      {/* ── Discovery overview stats (2 cards) ── */}
      {!workspace&&<div className="jobs-discovery-metrics">
        <MetricCard label="新岗位候选" value={overview.discoveryError?"不可用":overview.discoveryTotal??"..."} icon={Sparkles} tone={overview.discoveryError?"blue":"mint"} description={overview.discoveryError?"接口异常":"competition 模块发现的新岗位总数"} onClick={()=>onJobSectionChange?.("discovery")} ariaLabel="查看新岗位候选"/>
        <MetricCard label="待审核" value={overview.discoveryError?"不可用":overview.discoveryPending??"..."} tone={overview.discoveryError?"blue":"cyan"} description={overview.discoveryError?"接口异常":"待审核的新岗位发现数量"} onClick={()=>onJobSectionChange?.("discovery")} ariaLabel="查看待审核岗位"/>
      </div>}
      {jobsTab==="jobs"?<>
        {error&&<div className="service-warning"><AlertTriangle/><div><b>岗位数据未实时更新</b><span>{error}</span></div></div>}
        {/* ── Main stat cards (4 cards) ── */}
        <div className="jobs-overview-metrics">
          <MetricCard label="在招岗位" value={total} icon={BriefcaseBusiness} tone="blue" description={`数据库岗位总量${localJobs.length>0?`，另有本地岗位 ${localJobs.length} 条`:""}`} onClick={()=>{const el=document.getElementById("all-jobs-section");el?.scrollIntoView({behavior:"smooth",block:"start"})}} ariaLabel="滚动到全部招聘岗位"/>
          <MetricCard label="候选人" value={candidates.length} icon={UserRound} tone="mint" onClick={()=>setCandidatePanel(true)} description="点击查看和添加候选人" ariaLabel="打开候选人管理"/>
          <MetricCard label="待安排面试" value={interviews.filter(x=>x.status==="待进行").length} icon={CalendarDays} tone="cyan" onClick={()=>onNavigate?.("interviews")} description="点击进入面试管理" ariaLabel="打开面试管理"/>
          <MetricCard label="平均匹配度" value={average===null?"--":`${average}%`} icon={Sparkles} tone="mint" onClick={()=>{sessionStorage.setItem("talentmatch-assessment-target","average");onNavigate?.("unified")}} description={average===null?"暂无真实评估记录":"查看个人匹配度明细"} ariaLabel="查看个人匹配度明细"/>
        </div>
        {/* ── All jobs section ── */}
        <section className="all-jobs-section" id="all-jobs-section">
          <JobSectionHeader
            eyebrow="ALL POSITIONS"
            title={workspace ? "重点招聘岗位" : "全部招聘岗位"}
            sticky
          />
          <div className="all-jobs-toolbar">
            <label className="all-jobs-search"><Search size={18}/><input value={query} onChange={e=>setQuery(e.target.value)} placeholder="搜索岗位、部门或城市..."/></label>
            <AddJobButton onClick={()=>setAdding(true)} />
          </div>
          <div className="all-jobs-grid">
            {filtered.map((job,i)=><button key={job.id} className="priority-job-card" onClick={()=>setSelected(job)}>
              <span className="priority-job-card__watermark" aria-hidden="true">{String((page-1)*pageSize+i+1).padStart(2,"0")}</span>
              <div className="priority-job-card__top">
                <span className="priority-job-card__location"><MapPin size={12}/>{job.city||'不限'}</span>
                <span className="priority-job-card__score">{(job.score||85)}分</span>
              </div>
              <div className="priority-job-card__content">
                <h3 className="priority-job-card__name">{job.name}</h3>
                <p className="priority-job-card__desc">{job.description||job.summary}</p>
              </div>
              <div className="priority-job-card__bottom">
                <span className="priority-job-card__company">{job.company||'招聘团队'}</span>
                <span className="priority-job-card__detail">查看详情 <ArrowUpRight size={12}/></span>
              </div>
            </button>)}
          </div>
          {loading&&filtered.length===0&&<div className="all-jobs-loading"><div className="cube-loader"><div className="cube-loader__inner cube-loader__inner--color"/></div><span>加载中…</span></div>}
          {!workspace&&total>0&&(
            <div className="all-jobs-pagination" role="navigation" aria-label="岗位列表翻页">
              <span className="all-jobs-pagination__meta">
                {loading?"加载中…":`显示 ${rangeStart}–${rangeEnd} 条，共 ${total.toLocaleString()} 条`}
                {localJobs.length>0&&page===1?`（含本地 ${localJobs.length} 条）`:""}
              </span>
              <div className="all-jobs-pagination__controls">
                <button type="button" disabled={loading||page<=1} onClick={()=>goToPage(page-1)} aria-label="上一页">
                  <ChevronLeft size={16}/>上一页
                </button>
                <b>第 {page} / {totalPages} 页</b>
                <button type="button" disabled={loading||page>=totalPages} onClick={()=>goToPage(page+1)} aria-label="下一页">
                  下一页<ChevronRight size={16}/>
                </button>
              </div>
            </div>
          )}
        </section>
      </>:jobsTab==="discovery"?<CompetitionErrorBoundary pageName="新岗位发现" onNavigateHome={()=>{setJobsTab("jobs");sessionStorage.setItem("talentmatch-jobsTab","jobs")}}><Suspense fallback={<div className="comp-empty" aria-busy="true"><RefreshCw className="spin" size={24} /><p>加载中…</p></div>}><CompetitionDiscovery/></Suspense></CompetitionErrorBoundary>
      :jobsTab==="evolution"?<CompetitionErrorBoundary pageName="岗位能力管理" onNavigateHome={()=>{setJobsTab("jobs");sessionStorage.setItem("talentmatch-jobsTab","jobs")}}><Suspense fallback={<div className="comp-empty" aria-busy="true"><RefreshCw className="spin" size={24} /><p>加载中…</p></div>}><CompetitionRoleWorkspace/></Suspense></CompetitionErrorBoundary>
      :<>{/* fallback to jobs overview */}</>}
    </div>
    {selected&&<JobDialog job={selected} close={()=>setSelected(null)} onDelete={deleteLocalJob}/>} {adding&&<AddJobDialog close={()=>setAdding(false)} save={add}/>} {candidatePanel&&<CandidateDialog candidates={candidates} close={()=>setCandidatePanel(false)} onChange={load}/>} {interviewPanel&&<InterviewDialog candidates={candidates} interviews={interviews} jobs={jobs} close={()=>setInterviewPanel(false)} onChange={load}/>}
  </main>;
}

function JobDialog({job,close,onDelete,isReadonly}:{job:JobRow;close:()=>void;onDelete?:(id:string)=>void;isReadonly?:boolean}){return <div className="modal-backdrop" onMouseDown={e=>{if(e.target===e.currentTarget)close()}}><div className="dialog job-dialog"><div className="dialog-head"><div><span>JOB DETAIL</span><h3>{job.name}</h3></div><button onClick={close} aria-label="关闭"><X/></button></div><div className="job-meta"><span><BriefcaseBusiness/>{job.company}</span><span><MapPin/>{job.city}</span><span><CalendarDays/>{job.type}</span></div><section><h4>岗位职责与说明</h4><p>{job.description}</p></section>{job.requirement&&<section><h4>任职要求</h4><p>{job.requirement}</p></section>}<section><h4>核心能力要求</h4><div className="skill-tags">{(job.skills?.length?job.skills:["沟通协作","项目经验","专业能力"]).map(x=><i key={x}>{x}</i>)}</div></section><div className="dialog-summary"><span>薪资范围<b>{job.salary||"面议"}</b></span><span>岗位更新时间<b>{job.updatedAt?timeText(new Date(job.updatedAt)):"未标注"}</b></span></div>{!isReadonly&&job.source==="HR手动创建"&&onDelete&&<button className="ghost-action" style={{color:"#ff6b6b",marginBottom:12}} onClick={()=>{if(confirm("确认删除该岗位？此操作不可恢复。"))onDelete(job.id)}}><Trash2/>删除岗位</button>}{job.sourceUrl&&<a className="job-source-link" href={job.sourceUrl} target="_blank" rel="noreferrer">查看原始招聘页面 <ArrowUpRight/></a>}{isReadonly?<p style={{fontSize:12,color:"rgba(196,199,200,.35)",textAlign:"center",marginTop:16}}>登录后可管理此岗位</p>:<button className="primary" onClick={close}>关闭详情</button>}</div></div>}
function AddJobDialog({close,save}:{close:()=>void;save:(j:JobRow)=>void}){const [form,setForm]=useState({name:"",company:"",city:"",description:"",skills:"",salary:""});const submit=()=>{if(!form.name.trim())return;save({id:`local-${Date.now()}`,name:form.name,company:form.company||"招聘团队",city:form.city||"不限",description:form.description||"暂无岗位说明",skills:form.skills.split(/[,，、]/).filter(Boolean),salary:form.salary||"面议",type:"社会招聘",score:85,updatedAt:new Date().toISOString()})};return <div className="modal-backdrop"><div className="dialog"><div className="dialog-head"><div><span>CREATE JOB</span><h3>新增招聘岗位</h3></div><button onClick={close} aria-label="关闭"><X/></button></div>{[["岗位名称","name","例如：高级后端工程师"],["所属部门","company","例如：核心技术部"],["工作城市","city","例如：上海"],["薪资范围","salary","例如：30K-45K"],["核心技能","skills","使用逗号分隔"]].map(([label,key,placeholder])=><label className="field" key={key}><span>{label}</span><input value={(form as any)[key]} onChange={e=>setForm({...form,[key]:e.target.value})} placeholder={placeholder}/></label>)}<label className="field"><span>岗位说明</span><textarea value={form.description} onChange={e=>setForm({...form,description:e.target.value})} placeholder="填写岗位职责和候选人要求..."/></label><button className="primary" disabled={!form.name.trim()} onClick={submit}>发布岗位</button></div></div>}

function CandidateDialog({candidates,close,onChange}:{candidates:CandidateRow[];close:()=>void;onChange:()=>void}){
  const [form,setForm]=useState({name:"",email:"",phone:""});
  const [focusedId]=useState(()=>sessionStorage.getItem("talentmatch-focus-candidate-id")||"");
  const add=async()=>{await json("/api/hr/candidates",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(form)});setForm({name:"",email:"",phone:""});onChange()};
  useEffect(()=>{if(!focusedId)return;const frame=requestAnimationFrame(()=>document.getElementById(`candidate-row-${focusedId}`)?.scrollIntoView({block:"center"}));sessionStorage.removeItem("talentmatch-focus-candidate-id");return()=>cancelAnimationFrame(frame)},[focusedId]);
  return <div className="modal-backdrop"><div className="dialog large-dialog"><div className="dialog-head"><div><span>CANDIDATE PIPELINE</span><h3>候选人管理</h3></div><button onClick={close} aria-label="关闭"><X/></button></div><div className="inline-form"><input value={form.name} onChange={e=>setForm({...form,name:e.target.value})} placeholder="候选人姓名（可留空）"/><input value={form.phone} onChange={e=>setForm({...form,phone:e.target.value})} placeholder="手机"/><input value={form.email} onChange={e=>setForm({...form,email:e.target.value})} placeholder="邮箱"/><button onClick={add}><Plus/>添加</button></div><div className="candidate-list">{candidates.map(c=><div id={`candidate-row-${c.id}`} className={c.id===focusedId?"focused":""} key={c.id}><CandidateAvatar className="candidate-avatar" name={c.name} avatar={c.avatar}/><span><b>{c.name||"匿名候选人"}</b><small>{c.phone||"未填写手机"} · {c.email||"未填写邮箱"}</small></span><em>{c.stage}</em></div>)}</div></div></div>
}
function InterviewDialog({candidates,interviews,jobs,close,onChange}:{candidates:CandidateRow[];interviews:InterviewRow[];jobs:JobRow[];close:()=>void;onChange:()=>void}){
  const [form,setForm]=useState({candidateId:candidates[0]?.id||"",jobTitle:jobs[0]?.name||"",scheduledAt:"",interviewer:"",location:"",tags:"",notes:""});
  const [focused,setFocused]=useState(()=>sessionStorage.getItem("talentmatch-focus-entity")||interviews[0]?.id||"");
  const [resumeCandidate,setResumeCandidate]=useState<CandidateRow|null>(null);
  useEffect(()=>{sessionStorage.removeItem("talentmatch-focus-entity")},[]);
  const add=async()=>{const c=candidates.find(x=>x.id===form.candidateId);await json("/api/hr/interviews",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({...form,tags:form.tags.split(/[,，、]/).map(x=>x.trim()).filter(Boolean),candidateName:c?.name||"匿名候选人"})});setForm({...form,scheduledAt:"",tags:"",notes:""});await onChange()};
  const patch=async(id:string,body:Record<string,unknown>)=>{await json(`/api/hr/interviews/${id}`,{method:"PATCH",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});await onChange()};
  const toggleFavorite=async(candidateId:string)=>{const state=await json("/api/hr/state");const active=(state.favorites||[]).includes(candidateId);await json(`/api/hr/favorites/${candidateId}`,{method:active?"DELETE":"PUT"});await onChange()};
  return <div className="modal-backdrop"><div className="dialog large-dialog interview-workbench"><div className="dialog-head"><div><span>INTERVIEW WORKBENCH</span><h3>面试安排与人才跟进</h3></div><button onClick={close} aria-label="关闭"><X/></button></div>
    <div className="interview-form"><label><span>候选人</span><select value={form.candidateId} onChange={e=>setForm({...form,candidateId:e.target.value})}>{candidates.map(c=><option value={c.id} key={c.id}>{c.name||"匿名候选人"}</option>)}</select></label><label><span>目标岗位</span><select value={form.jobTitle} onChange={e=>setForm({...form,jobTitle:e.target.value})}>{jobs.slice(0,30).map(j=><option value={j.name} key={j.id}>{j.name}</option>)}</select></label><label><span>面试时间</span><input type="datetime-local" value={form.scheduledAt} onChange={e=>setForm({...form,scheduledAt:e.target.value})}/></label><label><span>面试官</span><input value={form.interviewer} onChange={e=>setForm({...form,interviewer:e.target.value})} placeholder="姓名或团队"/></label><label><span>地点 / 会议链接</span><input value={form.location} onChange={e=>setForm({...form,location:e.target.value})} placeholder="会议室或在线链接"/></label><label><span>标签</span><input value={form.tags} onChange={e=>setForm({...form,tags:e.target.value})} placeholder="技术面、优先、需复核"/></label><label className="interview-notes"><span>备注</span><input value={form.notes} onChange={e=>setForm({...form,notes:e.target.value})} placeholder="面试重点与联系记录"/></label><button className="primary" disabled={!form.candidateId||!form.scheduledAt} onClick={add}>安排面试</button></div>
    <div className="interview-list">{interviews.map(x=>{const c=candidates.find(row=>row.id===x.candidateId);const active=focused===x.id;return <div key={x.id} className={active?"focused":""} onClick={()=>setFocused(x.id)}><CalendarDays/><span><b>{x.candidateName} · {x.jobTitle}</b><small>{timeText(new Date(x.scheduledAt))} · {x.interviewer||"待分配"}{x.location?` · ${x.location}`:""}</small><span className="interview-tags">{(x.tags||[]).map(tag=><i key={tag}>{tag}</i>)}</span>{active&&<span className="interview-actions"><button onClick={e=>{e.stopPropagation();toggleFavorite(x.candidateId)}}><Star/>关注</button>{c?.phone&&<a href={`tel:${c.phone}`} onClick={e=>e.stopPropagation()}><Phone/>电话</a>}{c?.email&&<a href={`mailto:${c.email}`} onClick={e=>e.stopPropagation()}><Mail/>邮件</a>}<button onClick={e=>{e.stopPropagation();setResumeCandidate(c||null)}}><FileText/>查看简历</button><button onClick={e=>{e.stopPropagation();patch(x.id,{status:x.status==="已完成"?"待进行":"已完成"})}}><CheckCircle2/>{x.status==="已完成"?"恢复待办":"标记完成"}</button></span>}</span><em>{x.status}</em></div>})}</div>
    {resumeCandidate&&<div className="resume-preview"><div className="dialog-head"><div><span>RESUME</span><h3>{resumeCandidate.name} 的简历</h3></div><button onClick={()=>setResumeCandidate(null)} aria-label="关闭简历预览"><X/></button></div><p><Mail/> {resumeCandidate.email||"未填写邮箱"}　<Phone/> {resumeCandidate.phone||"未填写电话"}</p><div className="skill-tags">{(resumeCandidate.skills||[]).map(x=><i key={x}>{x}</i>)}</div><pre>{resumeCandidate.profileText||"暂无完整简历正文，可先通过电话或邮件联系候选人补充。"}</pre></div>}
  </div></div>
}

function AssessmentPage({onOpenGraph,onNavigate}:{onOpenGraph?:(name:string)=>void;onNavigate?:(page:PageKey|"matching")=>void}){
  const [items,setItems]=useState<AssessmentRow[]>([]);
  const [candidates,setCandidates]=useState<CandidateRow[]>([]);
  const [favorites,setFavorites]=useState<string[]>([]);
  const [loading,setLoading]=useState(false);
  const [updated,setUpdated]=useState(timeText());
  const [selectedId,setSelectedId]=useState("");
  const [query,setQuery]=useState("");
  const [scoreFilter,setScoreFilter]=useState<"all"|"excellent"|"review">("all");
  const [kpiHover,setKpiHover]=useState<"all"|"excellent"|"review"|null>(null);
  const [notice,setNotice]=useState("");
  const [exporting,setExporting]=useState("");
  const [deleting,setDeleting]=useState(false);

  const load=async()=>{
    setLoading(true);
    try{
      const [assessmentData,hrData]=await Promise.all([json("/api/assessments"),json("/api/hr/state")]);
      const nextAssessments:AssessmentRow[]=(assessmentData.items||[]).map((item:AssessmentRow)=>alignedAssessment(item)||item);
      const nextCandidates:CandidateRow[]=hrData.candidates||[];
      const covered=new Set<string>();
      nextAssessments.forEach(item=>{
        if(item.candidateId)covered.add(item.candidateId);
        if(item.candidateName)covered.add(item.candidateName.trim());
      });
      const extras:AssessmentRow[]=nextCandidates
        .filter(candidate=>!covered.has(candidate.id)&&!covered.has((candidate.name||"").trim()))
        .map(candidate=>({
          id:`talent-${candidate.id}`,
          candidateId:candidate.id,
          candidateName:candidate.name,
          jobTitle:"尚未评估",
          score:Number(candidate.projectScore)||0,
          matchLevel:candidate.stage||"待评估",
          createdAt:candidate.createdAt,
        }));
      const nextItems=[...extras,...nextAssessments];
      // #region agent log
      fetch("http://127.0.0.1:7548/ingest/0f81154d-2635-4ba1-9239-2cb0d67fe146",{method:"POST",headers:{"Content-Type":"application/json","X-Debug-Session-Id":"ac4de3"},body:JSON.stringify({sessionId:"ac4de3",runId:"post-fix",hypothesisId:"H2",location:"PlatformPages.tsx:AssessmentPage.load",message:"assessment page merge",data:{assessmentCount:nextAssessments.length,candidateCount:nextCandidates.length,extraCount:extras.length,names:nextItems.map(item=>item.candidateName||"")},timestamp:Date.now()})}).catch(()=>{});
      // #endregion
      setItems(nextItems);
      setCandidates(nextCandidates);
      setFavorites(hrData.favorites||[]);
      setSelectedId(current=>nextItems.some(item=>item.id===current)?current:nextItems[0]?.id||"");
    }catch{
      setItems([]);
      setNotice("评估记录暂时无法读取，请稍后刷新");
    }finally{
      setUpdated(timeText());
      setLoading(false);
    }
  };

  useEffect(()=>{load()},[]);
  useEffect(()=>{
    const target=sessionStorage.getItem("talentmatch-assessment-target");
    if(target==="average"){
      setScoreFilter("all");
      sessionStorage.removeItem("talentmatch-assessment-target");
    }
  },[]);
  useEffect(()=>{
    const requestedId=sessionStorage.getItem("talentmatch-assessment-candidate-id")||"";
    const requestedName=sessionStorage.getItem("talentmatch-assessment-candidate-name")||"";
    if((!requestedId&&!requestedName)||!items.length||!candidates.length)return;
    const candidate=candidates.find(item=>item.id===requestedId)||candidates.find(item=>item.name===requestedName);
    const target=candidate?items.find(item=>(item.candidateName?.trim()||"匿名候选人")===(candidate.name||"匿名候选人")):undefined;
    if(target)setSelectedId(target.id);
    if(requestedName)setQuery(requestedName);
    sessionStorage.removeItem("talentmatch-assessment-candidate-id");
    sessionStorage.removeItem("talentmatch-assessment-candidate-name");
  },[candidates,items]);

  const candidateFor=(item:AssessmentRow)=>candidates.find(candidate=>item.candidateId&&candidate.id===item.candidateId)||candidates.find(candidate=>(candidate.name||"匿名候选人")===(item.candidateName?.trim()||"匿名候选人"));
  const average=items.length?Math.round(items.reduce((sum,item)=>sum+item.score,0)/items.length):0;
  const filteredItems=items.filter(item=>{
    const haystack=`${item.candidateName||""}${item.jobTitle||""}${item.matchLevel||""}`.toLowerCase();
    const matchesQuery=haystack.includes(query.trim().toLowerCase());
    const matchesScore=scoreFilter==="excellent"?item.score>=85:scoreFilter==="review"?item.score<85:true;
    return matchesQuery&&matchesScore;
  });
  const selected=filteredItems.find(item=>item.id===selectedId)||filteredItems[0]||null;
  const selectedCandidate=selected?candidateFor(selected):undefined;
  const favorite=Boolean(selectedCandidate&&favorites.includes(selectedCandidate.id));
  const levelText=(selected?.matchLevel||"待复核").replace(/^样本\s*·\s*/,"");
  const sourceLabel=selected?.matchLevel?.includes("样本")?"样本记录":"真实评估";
  const recommendation=selected
    ?selected.score>=90?"建议优先进入技术面试":selected.score>=85?"建议尽快安排面试":selected.score>=75?"建议补充证据后推进":"建议复核岗位适配性"
    :"";
  const unified=selected?unifiedRadarValues(selected.matching,selected.score):[];
  const dimensions=selected?UNIFIED_RADAR_LABELS.map((label,index)=>[label,unified[index]] as [string,number]):[];
  const evidence=selected?[
    ...(selected.highlights||[]),
    `岗位对齐度 ${selected.experienceMatch?.alignment??selected.score} 分，核心经历与目标岗位要求基本一致`,
  ].slice(0,3):[];
  const gaps=(selected?.skillGaps||[]).slice(0,3);

  const showNotice=(message:string)=>{
    setNotice(message);
    window.setTimeout(()=>setNotice(""),2800);
  };
  const toggleFavorite=async()=>{
    if(!selectedCandidate){showNotice("该评估记录尚未关联候选人档案");return}
    const active=favorites.includes(selectedCandidate.id);
    try{
      await json(`/api/hr/favorites/${selectedCandidate.id}`,{method:active?"DELETE":"PUT"});
      setFavorites(rows=>active?rows.filter(id=>id!==selectedCandidate.id):[selectedCandidate.id,...rows]);
      showNotice(active?"已取消特别关注":"已加入特别关注");
    }catch{
      showNotice("关注状态更新失败，请稍后重试");
    }
  };
  const scheduleInterview=()=>{
    if(!selected||!selectedCandidate){showNotice("请先为该评估记录关联候选人档案");return}
    sessionStorage.setItem("talentmatch-schedule-candidate-id",selectedCandidate.id);
    sessionStorage.setItem("talentmatch-schedule-job-title",selected.jobTitle||"");
    onNavigate?.("interviews");
  };
  const createDevelopmentPlan=()=>{
    if(!selected||!selectedCandidate){showNotice("请先为该评估记录关联候选人档案");return}
    sessionStorage.setItem("talentmatch-development-candidate-id",selectedCandidate.id);
    sessionStorage.setItem("talentmatch-development-job-title",selected.jobTitle||"");
    onNavigate?.("development");
  };
  const downloadReport=async(url:string,options:RequestInit,fileName:string,loadingKey:string)=>{
    setExporting(loadingKey);
    try{
      const token=getToken();
      const headers=new Headers(options.headers||{});
      if(token)headers.set("Authorization",`Bearer ${token}`);
      const response=await fetch(url,{...options,headers,credentials:"include"});
      if(!response.ok){const error=await response.json().catch(()=>({}));throw new Error(error.error||"报告生成失败")}
      const blob=await response.blob();
      const href=URL.createObjectURL(blob);
      const anchor=document.createElement("a");
      anchor.href=href;anchor.download=fileName;document.body.appendChild(anchor);anchor.click();anchor.remove();
      URL.revokeObjectURL(href);
      showNotice(`报告已生成（${response.headers.get("X-Report-Generation-Ms")||"--"} ms，默认脱敏）`);
    }catch(error){showNotice(error instanceof Error?error.message:"报告生成失败")}
    finally{setExporting("")}
  };
  const exportSelected=(format:"pdf"|"docx")=>{
    if(!selected||String(selected.id).startsWith("talent-")){showNotice("该人才尚未生成评估报告");return}
    downloadReport(`/api/assessments/${encodeURIComponent(selected.id)}/report?format=${format}&privacy=redacted`,{},`TalentMatch_${selected.id}.${format}`,`single-${format}`);
  };
  const exportBatch=()=>{
    const ids=filteredItems.filter(item=>!String(item.id).startsWith("talent-")).slice(0,50).map(item=>item.id);
    if(!ids.length){showNotice("当前筛选结果中没有可导出的评估记录");return}
    downloadReport("/api/assessments/reports/batch",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({ids,format:"pdf",privacy:"redacted"})},`TalentMatch_评估报告_${ids.length}份.pdf`,"batch-pdf");
  };
  const deleteSelected=async()=>{
    if(!selected)return;
    const name=selected.candidateName?.trim()||"该候选人";
    const candidateId=selectedCandidate?.id||selected.candidateId||"";
    if(!window.confirm(`确定从评估结果中删除「${name}」？人才库档案和相关评估记录会一并移除。`))return;
    setDeleting(true);
    try{
      if(candidateId){
        await json(`/api/hr/candidates/${encodeURIComponent(candidateId)}`,{method:"DELETE"});
      }else if(!String(selected.id).startsWith("talent-")){
        await json(`/api/assessments/${encodeURIComponent(selected.id)}`,{method:"DELETE"});
      }else{
        throw new Error("无法定位该候选人档案");
      }
      // #region agent log
      fetch("http://127.0.0.1:7548/ingest/0f81154d-2635-4ba1-9239-2cb0d67fe146",{method:"POST",headers:{"Content-Type":"application/json","X-Debug-Session-Id":"ac4de3"},body:JSON.stringify({sessionId:"ac4de3",runId:"post-fix",hypothesisId:"D1",location:"PlatformPages.tsx:AssessmentPage.deleteSelected",message:"assessment person deleted",data:{name,candidateId,assessmentId:selected.id},timestamp:Date.now()})}).catch(()=>{});
      // #endregion
      showNotice(`已删除「${name}」`);
      await load();
    }catch(error){
      showNotice(error instanceof Error?error.message:"删除失败，请稍后重试");
    }finally{
      setDeleting(false);
    }
  };

  return <div className="assessment-workspace">
    <div className="assessment-workspace__actions">
      <span><Clock3/>更新时间：{updated}</span>
      <div className="assessment-workspace__actions-right">
        <div className="assessment-average" aria-label="平均匹配度">
          <span>平均匹配度</span>
          <b>{items.length?`${average}%`:"--"}</b>
          <small>所有候选人的平均得分</small>
        </div>
        <button onClick={exportBatch} disabled={Boolean(exporting)||!filteredItems.length} title="将当前筛选结果合并为脱敏 PDF（最多 50 份）"><Download/>{exporting==="batch-pdf"?"生成中…":"批量导出 PDF"}</button>
        <button onClick={load} disabled={loading}><RefreshCw className={loading?"spin":""}/>{loading?"刷新中…":"刷新数据"}</button>
      </div>
    </div>

    <section className="assessment-kpis" aria-label="评估结果概览">
      {[
        {key:"all" as const,label:"已评估候选人",value:items.length,help:"查看全部候选人及信息",tone:"primary"},
        {key:"excellent" as const,label:"优秀匹配",value:items.filter(item=>item.score>=85).length,help:"综合匹配度达到 85 分",tone:"success"},
        {key:"review" as const,label:"待复核",value:items.filter(item=>item.score<85).length,help:"需要补充证据或进一步核实",tone:"primary"},
      ].map(metric=>{
        const flipped=(kpiHover??scoreFilter)===metric.key;
        const face=(side:"front"|"top")=>(
          <span className={`assessment-kpi__face assessment-kpi__face--${side}`} aria-hidden={side==="top"?true:undefined}>
            <span className="assessment-kpi__label">{metric.label}</span>
            <b className="assessment-kpi__value">{metric.value}</b>
            <small className="assessment-kpi__help">{metric.help}</small>
          </span>
        );
        return <button
          key={metric.key}
          type="button"
          className={`assessment-kpi assessment-kpi--${metric.tone}${flipped?" is-flipped":""}${scoreFilter===metric.key?" is-active":""}`}
          aria-pressed={scoreFilter===metric.key}
          onClick={()=>setScoreFilter(metric.key)}
          onMouseEnter={()=>setKpiHover(metric.key)}
          onMouseLeave={()=>setKpiHover(null)}
          onFocus={()=>setKpiHover(metric.key)}
          onBlur={()=>setKpiHover(null)}
        >
          <span className="assessment-kpi__scene">
            <span className="assessment-kpi__cube">
              {face("front")}
              {face("top")}
            </span>
          </span>
        </button>;
      })}
    </section>

    {items.length?<section className="assessment-decision">
      <aside className="assessment-candidates" aria-label="候选人列表">
        <div className="assessment-candidates__head"><div><h3>候选人列表</h3><span>共 {filteredItems.length} 人</span></div>
          <label><Search/><input value={query} onChange={event=>setQuery(event.target.value)} placeholder="搜索候选人姓名或岗位"/></label>
          <div className="assessment-candidates__filter"><SlidersHorizontal/><select value={scoreFilter} onChange={event=>setScoreFilter(event.target.value as "all"|"excellent"|"review")} aria-label="匹配结果筛选"><option value="all">筛选</option><option value="excellent">优秀</option><option value="review">复核</option></select></div>
        </div>
        <div className="assessment-candidates__list">
          {filteredItems.map(item=>{
            const normalizedLevel=(item.matchLevel||"待复核").replace(/^样本\s*·\s*/,"");
            return <button key={item.id} className={item.id===selected?.id?"is-selected":""} onClick={()=>setSelectedId(item.id)} aria-pressed={item.id===selected?.id}>
              <CandidateAvatar className="assessment-candidates__avatar" name={item.candidateName} avatar={candidateFor(item)?.avatar}/>
              <span className="assessment-candidates__identity"><b>{item.candidateName?.trim()||"匿名候选人"}</b><small>{item.jobTitle||"未指定岗位"}</small><time>评估完成 · {timeText(new Date(item.createdAt))}</time></span>
              <span className={`assessment-candidates__score ${item.score>=85?"is-high":""}`}><b>{item.score}</b><small>{normalizedLevel}</small></span>
              <ChevronRight/>
            </button>
          })}
          {!filteredItems.length&&<div className="assessment-candidates__empty"><Search/><b>没有符合条件的候选人</b><span>调整关键词或筛选条件后重试</span></div>}
        </div>
        <div className="assessment-candidates__footer"><span>显示 {filteredItems.length} 条，共 {items.length} 条</span><span><button disabled aria-label="上一页">‹</button><b>1</b><button disabled aria-label="下一页">›</button></span></div>
      </aside>

      {selected&&<article className="assessment-detail" aria-label={`${selected.candidateName||"匿名候选人"}的评估详情`}>
        <header className="assessment-detail__header">
          <CandidateAvatar className="assessment-detail__avatar" name={selected.candidateName} avatar={selectedCandidate?.avatar}/>
          <div className="assessment-detail__identity"><div><h3>{selected.candidateName?.trim()||"匿名候选人"}</h3><span>{selected.jobTitle||"未指定岗位"}</span></div>
            <p>
              <span>{selectedCandidate?.experienceYears?`${selectedCandidate.experienceYears} 年经验`:"经验待补充"}</span>
              <span>{selectedCandidate?.education||"学历待补充"}</span>
              <span>{selectedCandidate?.stage||"待推进"}</span>
              <em>{sourceLabel}</em>
            </p>
            <small>评估完成 · {timeText(new Date(selected.createdAt))}</small>
          </div>
          <div className="assessment-detail__score"><b>{selected.score}</b><span>{levelText}</span></div>
          <div className="assessment-detail__recommendation"><span>推荐建议</span><b>{recommendation}</b><small>综合匹配度较高，建议结合缺口与风险说明推进。</small></div>
        </header>

        <div className="assessment-detail__footer" role="group" aria-label="候选人后续操作">
          <button className="assessment-secondary-action" onClick={()=>exportSelected("pdf")} disabled={Boolean(exporting)}><Download/>{exporting==="single-pdf"?"生成中…":"导出脱敏 PDF"}</button>
          <button className="assessment-secondary-action" onClick={()=>exportSelected("docx")} disabled={Boolean(exporting)}><FileText/>{exporting==="single-docx"?"生成中…":"导出脱敏 DOCX"}</button>
          <button className="assessment-primary-action" onClick={scheduleInterview}><CalendarPlus/>安排面试</button>
          <button className="assessment-secondary-action" onClick={createDevelopmentPlan}><Sparkles/>制定培养方案</button>
          <button className={`assessment-secondary-action ${favorite?"is-active":""}`} onClick={toggleFavorite}><Heart fill={favorite?"currentColor":"none"}/>{favorite?"已加入特别关注":"加入特别关注"}</button>
          <button className="assessment-secondary-action" onClick={()=>onOpenGraph?.(selected.candidateName?.trim()||"匿名候选人")}><Route/>查看完整能力图谱</button>
          <button className="assessment-danger-action" onClick={deleteSelected} disabled={deleting}><Trash2/>{deleting?"删除中…":"删除候选人"}</button>
        </div>

        <div className="assessment-detail__analysis">
          <section className="assessment-dimensions"><h4>匹配维度评分 <Info/></h4>
            <div>{dimensions.map(([label,value])=><p key={label}><span>{label}</span><i><b style={{width:`${Math.max(0,Math.min(100,value))}%`}}/></i><em>{value}</em></p>)}</div>
          </section>
          <section className="assessment-evidence"><h4>匹配依据 <span>（{evidence.length} 项）</span></h4>
            <div>{evidence.map((line,index)=><p key={`${line}-${index}`}><CheckCircle2/><span><b>{index===0?"核心技术栈匹配":index===1?"项目经验可验证":"岗位经历对齐"}</b><small>{line}</small></span></p>)}</div>
          </section>
          <section className="assessment-gaps"><h4>能力差距 <span>（{gaps.length} 项）</span></h4>
            <div>{gaps.length?gaps.map((gap,index)=><p key={gap}><CircleAlert/><span><b>{gap}</b><small>{index===0?"建议在技术面试中核实实际项目深度。":"可结合岗位优先级判断是否影响推进。"}</small><em>{index===0?"技术能力":"项目经验"}</em></span></p>):<p className="assessment-gaps__empty"><ShieldCheck/><span><b>未发现关键能力缺口</b><small>当前证据支持继续推进面试。</small></span></p>}</div>
          </section>
        </div>

        <section className="assessment-risk"><ShieldCheck/><div><span>风险与复核说明 <em>{selected.score>=85?"低风险":"需复核"}</em></span><p>{selected.score>=85?"评估过程稳定，关键信息与岗位要求一致；建议面试中重点核实能力差距项。":"当前记录仍存在能力或证据缺口，建议补充材料后再决定是否推进。"}</p></div><button onClick={()=>onOpenGraph?.(selected.candidateName?.trim()||"匿名候选人")}>查看能力图谱<ArrowUpRight/></button></section>
      </article>}
    </section>:<section className="assessment-workspace__empty"><UserRound/><h3>还没有候选人评估记录</h3><p>完成人岗匹配评估后，候选人姓名、目标岗位和匹配结果会显示在这里。</p><button onClick={()=>onNavigate?.("matching")}>开始人岗评估<ArrowUpRight/></button></section>}
    {notice&&<div className="assessment-workspace__notice" role="status">{notice}</div>}
  </div>
}

function AssessmentDialog({item,close}:{item:AssessmentRow;close:()=>void}){return <div className="modal-backdrop"><div className="dialog"><div className="dialog-head"><div><span>ASSESSMENT DETAIL</span><h3>{item.candidateName||"匿名候选人"}</h3></div><button onClick={close} aria-label="关闭"><X/></button></div><div className="result-hero"><span>{item.score}</span><div><b>{item.matchLevel}</b><small>{item.jobTitle}</small></div></div><section><h4>技能缺口</h4><div className="skill-tags">{(item.skillGaps||[]).map(x=><i key={x}>{x}</i>)}</div></section><section><h4>匹配亮点</h4>{(item.highlights||[]).map(x=><p className="highlight-line" key={x}><CheckCircle2/>{x}</p>)}</section></div></div>}

function FavoritesPage({onOpenGraph}:{onOpenGraph?:(name:string)=>void}){
  const [items,setItems]=useState<Array<CandidateRow&{latestAssessment?:AssessmentRow|null}>>([]);const [loading,setLoading]=useState(true);
  const load=()=>{setLoading(true);json("/api/hr/favorites").then(data=>setItems(data.items||[])).finally(()=>setLoading(false))};useEffect(load,[]);
  const remove=async(id:string)=>{await json(`/api/hr/favorites/${id}`,{method:"DELETE"});setItems(rows=>rows.filter(item=>item.id!==id))};
  return <>{loading?<section className="wide-panel">正在读取特别关注人才...</section>:items.length?<section className="favorite-grid">{items.map(candidate=><article key={candidate.id}><div className="favorite-head"><CandidateAvatar className="candidate-avatar" name={candidate.name} avatar={candidate.avatar}/><span><b>{candidate.name||"匿名候选人"}</b><small>{candidate.stage} · {candidate.education||"学历未填写"} · {candidate.experienceYears||0} 年经验</small></span><Heart fill="currentColor"/></div><div className="favorite-score"><span>最近匹配度<b>{candidate.latestAssessment?.score??"--"}{candidate.latestAssessment&&<small>分</small>}</b></span><span>目标岗位<b>{candidate.latestAssessment?.jobTitle||"尚未评估"}</b></span></div><div className="skill-tags">{(candidate.skills||[]).map(skill=><i key={skill}>{skill}</i>)}</div><div className="favorite-contact"><span><Mail/>{candidate.email||"未填写邮箱"}</span><span>{candidate.phone||"未填写手机"}</span></div><div className="candidate-card-actions"><button onClick={()=>onOpenGraph?.(candidate.name||"匿名候选人")}><Route/>进入人才能力图谱</button><button onClick={()=>remove(candidate.id)}><X/>取消关注</button></div></article>)}</section>:<section className="empty-records wide-panel"><Heart/><h3>还没有特别关注的人才</h3><p>可在人才能力图谱或评估结果中点击"特别关注"，重点候选人会集中显示在这里。</p></section>}</>
}

function GraphPage(){
  const [candidates,setCandidates]=useState<CandidateRow[]>([]);
  const [aId,setAId]=useState("");
  const [bId,setBId]=useState("");
  const [loading,setLoading]=useState(true);
  const [aiResult,setAiResult]=useState<any>(null);
  const [aiLoading,setAiLoading]=useState(false);
  const [aiError,setAiError]=useState("");
  const [showAiPanel,setShowAiPanel]=useState(false);

  useEffect(()=>{
    json("/api/hr/state").then(data=>{
      const rows:CandidateRow[]=data.candidates||[];
      setCandidates(rows);
      // 支持从图谱跳转时带入候选人
      const pref=sessionStorage.getItem("talentmatch-compare-candidate-a");
      const aFound=pref?rows.find(c=>c.id===pref||c.name===pref):null;
      setAId(aFound?.id||rows[0]?.id||"");
      setBId(rows[1]?.id||rows[0]?.id||"");
      sessionStorage.removeItem("talentmatch-compare-candidate-a");
    }).finally(()=>setLoading(false));
  },[]);

  const a=candidates.find(x=>x.id===aId);
  const b=candidates.find(x=>x.id===bId);

  const compareView=(c?:CandidateRow)=>{
    const d=candidateDimensions(c);
    const assessed=Boolean(c?.latestAssessment&&Number.isFinite(Number(c.latestAssessment.score)));
    const job=c?.latestAssessment?.jobTitle||"";
    return {
      overall:d.overall,
      rows:[
        {label:"技能覆盖",value:d.skills,detail:c?.skills?.length?(c.skills||[]).join("、"):assessed?"来自评估技能覆盖":"数据不足"},
        {label:"相关经验",value:d.experience,detail:assessed?(job?`对该岗匹配 ${d.experience} 分 · ${job}`:`岗位匹配 ${d.experience} 分`):c?.experienceYears?`${c.experienceYears} 年经验`:"数据不足"},
        {label:"学历背景",value:d.education,detail:c?.education||"数据不足"},
        {label:"项目经历",value:d.project,detail:assessed?"依据评估工程实践维度":c?.projectScore?"依据项目证据完整度":"数据不足"},
        {label:"协作能力",value:d.collaboration,detail:assessed?"依据评估协作维度":c?.collaborationScore?"依据团队与协作证据":"数据不足"},
      ],
    };
  };
  const av=compareView(a),bv=compareView(b);
  const am=av.rows,bm=bv.rows;

  const runAiCompare=async()=>{
    if(!a||!b){setAiError("请先选择两位候选人");return}
    setAiLoading(true);setAiError("");setAiResult(null);setShowAiPanel(true);
    try{
      const result=await json("/api/compare/ai",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({candidateA:{name:a.name,skills:a.skills,experienceYears:a.experienceYears,education:a.education,projectScore:a.projectScore,collaborationScore:a.collaborationScore,profileText:a.profileText,overallScore:av.overall,dimensions:{skills:av.rows[0].value,experience:av.rows[1].value,education:av.rows[2].value,project:av.rows[3].value,collaboration:av.rows[4].value},jobTitle:a.latestAssessment?.jobTitle},candidateB:{name:b.name,skills:b.skills,experienceYears:b.experienceYears,education:b.education,projectScore:b.projectScore,collaborationScore:b.collaborationScore,profileText:b.profileText,overallScore:bv.overall,dimensions:{skills:bv.rows[0].value,experience:bv.rows[1].value,education:bv.rows[2].value,project:bv.rows[3].value,collaboration:bv.rows[4].value},jobTitle:b.latestAssessment?.jobTitle}})});
      setAiResult(result);
    }catch(e:any){setAiError(e?.message||"AI 对比分析请求失败，请确认后端 AI 服务已启动")}
    finally{setAiLoading(false)}
  };

  if(loading)return <div className="wide-panel" aria-busy="true"><RefreshCw className="spin"/><p>正在加载候选人画像…</p></div>;
  if(!candidates.length)return <section className="compare-panel compare-empty"><div className="compare-empty__inner"><UserRound size={48} strokeWidth={1.2} style={{color:"var(--ent-text-muted)"}}/><h3>暂无候选人数据</h3><p>请先在"人岗匹配"中上传简历并完成评估，候选人将自动出现在这里。</p></div></section>;

  const dimLabels=["技能覆盖","相关经验","学历背景","项目经历","协作能力"];

  return <section className="compare-panel compare-panel--redesign">
    {/* ════ 顶栏 — 返回 + AI 对比按钮 ════ */}
    <div className="compare-top-bar">
      <span className="compare-top-bar__title"><GitCompareArrows size={18}/>候选人横向对比</span>
      <button className="compare-ai-btn spring-hover" onClick={runAiCompare} disabled={aiLoading||!a||!b}>
        <Sparkles size={15}/>{aiLoading?<>AI 分析中<RefreshCw className="spin" size={12}/></>:"AI 对比分析"}
      </button>
    </div>

    {/* ════ 候选人卡片 + 连线 ════ */}
    <div className="compare-cards-area">
      {/* 候选人 A 卡片 */}
      <div className="compare-candidate-card">
        <div className="compare-candidate-card__inner">
          <CandidateAvatar className="compare-candidate-card__avatar" name={a?.name||"A"} avatar={a?.avatar}/>
          <select className="compare-candidate-card__select" value={aId} onChange={e=>{setAId(e.target.value);setAiResult(null);setShowAiPanel(false)}} aria-label="选择候选人 A">
            {candidates.map(c=><option key={c.id} value={c.id} disabled={c.id===bId}>{c.name||"匿名候选人"}</option>)}
          </select>
          {a&&<div className="compare-candidate-card__info">
            <span className="compare-candidate-card__score">{av.overall}<small>分</small></span>
            <div className="compare-candidate-card__skills">{(a.skills||[]).slice(0,4).map(s=><i key={s}>{s}</i>)}</div>
            <div className="compare-candidate-card__meta">
              <span>{a.education||"学历未填"}</span>
              <span>{a.experienceYears||0} 年经验</span>
              {a.latestAssessment?.jobTitle&&<span>{a.latestAssessment.jobTitle}</span>}
            </div>
          </div>}
        </div>
      </div>

      {/* 连线 SVG */}
      <div className="compare-connection" aria-hidden="true">
        <svg viewBox="0 0 120 80" preserveAspectRatio="none" className="compare-connection__svg">
          <defs>
            <linearGradient id="compareLineGrad" x1="0" y1="0" x2="1" y2="0">
              <stop offset="0%" stopColor="var(--ent-accent)" stopOpacity="0.4"/>
              <stop offset="50%" stopColor="var(--ent-primary)" stopOpacity="0.7"/>
              <stop offset="100%" stopColor="var(--ent-accent)" stopOpacity="0.4"/>
            </linearGradient>
          </defs>
          <path
            d="M0,40 C40,10 80,70 120,40"
            fill="none"
            stroke="url(#compareLineGrad)"
            strokeWidth="2"
            strokeDasharray="6 4"
            className="compare-connection__path"
          />
          <circle cx="60" cy="40" r="14" fill="var(--ent-bg)" stroke="var(--ent-border)" strokeWidth="1"/>
          <text x="60" y="44" textAnchor="middle" fontSize="12" fontWeight="700" fill="var(--ent-accent)" fontFamily="JetBrains Mono, monospace">VS</text>
        </svg>
      </div>

      {/* 候选人 B 卡片 */}
      <div className="compare-candidate-card">
        <div className="compare-candidate-card__inner">
          <CandidateAvatar className="compare-candidate-card__avatar" name={b?.name||"B"} avatar={b?.avatar}/>
          <select className="compare-candidate-card__select" value={bId} onChange={e=>{setBId(e.target.value);setAiResult(null);setShowAiPanel(false)}} aria-label="选择候选人 B">
            {candidates.map(c=><option key={c.id} value={c.id} disabled={c.id===aId}>{c.name||"匿名候选人"}</option>)}
          </select>
          {b&&<div className="compare-candidate-card__info">
            <span className="compare-candidate-card__score">{bv.overall}<small>分</small></span>
            <div className="compare-candidate-card__skills">{(b.skills||[]).slice(0,4).map(s=><i key={s}>{s}</i>)}</div>
            <div className="compare-candidate-card__meta">
              <span>{b.education||"学历未填"}</span>
              <span>{b.experienceYears||0} 年经验</span>
              {b.latestAssessment?.jobTitle&&<span>{b.latestAssessment.jobTitle}</span>}
            </div>
          </div>}
        </div>
      </div>
    </div>

    {/* ════ 五维条形对比 ════ */}
    {a&&b&&<div className="bar-compare">
      <div className="bar-head"><span>{a.name}</span><span>能力维度（0–100 分）</span><span>{b.name}</span></div>
      {am.map((x,i)=><div className="compare-row" key={x.label}>
        <div className="left-bar"><em>{x.value?`${x.value}分`:"--"}</em><i style={{width:`${x.value}%`}}/></div>
        <span><b>{x.label}</b><small>{x.detail}<br/>{bm[i].detail}</small></span>
        <div className="right-bar"><i style={{width:`${bm[i].value}%`}}/><em>{bm[i].value?`${bm[i].value}分`:"--"}</em></div>
      </div>)}
    </div>}

    {/* ════ AI 分析结果面板 ════ */}
    {showAiPanel&&(aiLoading?<div className="compare-ai-panel compare-ai-panel--loading" aria-busy="true">
      <div className="compare-ai-panel__loader"><RefreshCw className="spin" size={20}/><span>AI 正在分析两位候选人的差异…</span></div>
    </div>:aiError?<div className="compare-ai-panel compare-ai-panel--error">
      <div className="compare-ai-panel__error-msg"><AlertTriangle size={16}/><span>{aiError}</span><button onClick={runAiCompare} className="spring-hover">重试</button></div>
    </div>:aiResult?<div className="compare-ai-panel">
      <div className="compare-ai-panel__head">
        <span><Sparkles size={15}/>AI 对比分析{aiResult.source==="ai"?"":"（本地计算）"}</span>
        <button onClick={()=>setShowAiPanel(false)} aria-label="收起 AI 分析面板"><X size={14}/></button>
      </div>
      <div className="compare-ai-panel__body">
        <div className="compare-ai-summary">
          <h4>综合对比结论</h4>
          <p>{aiResult.summary}</p>
        </div>
        <div className="compare-ai-recommendation">
          <h4>录用建议</h4>
          <p>{aiResult.recommendation}</p>
        </div>
        {aiResult.dimensionComparison&&<div className="compare-ai-dimensions">
          <h4>各维度对比</h4>
          <div className="compare-ai-dim-grid">
            {dimLabels.map(dim=>{
              const dc=aiResult.dimensionComparison?.[dim];
              if(!dc)return null;
              const aVal=dc.candidateA||0,bVal=dc.candidateB||0;
              return <div key={dim} className="compare-ai-dim-item">
                <span className="compare-ai-dim-item__label">{dim}</span>
                <div className="compare-ai-dim-item__bars">
                  <div className="compare-ai-dim-item__bar-wrap">
                    <span className="compare-ai-dim-item__name">{a?.name||"A"}</span>
                    <i className="compare-ai-dim-item__bar compare-ai-dim-item__bar--a" style={{width:`${Math.max(4,aVal)}%`}}/>
                    <em>{aVal}</em>
                  </div>
                  <div className="compare-ai-dim-item__bar-wrap">
                    <span className="compare-ai-dim-item__name">{b?.name||"B"}</span>
                    <i className="compare-ai-dim-item__bar compare-ai-dim-item__bar--b" style={{width:`${Math.max(4,bVal)}%`}}/>
                    <em>{bVal}</em>
                  </div>
                </div>
                {dc.comment&&<small className="compare-ai-dim-item__comment">{dc.comment}</small>}
              </div>;
            })}
          </div>
        </div>}
        {/* 优劣势对比 */}
        <div className="compare-ai-strengths-grid">
          <div>
            <h4>{(aiResult.strengths?.candidateA||[]).length>0?<>✅ {a?.name||"A"} 的优势</>:null}</h4>
            {(aiResult.strengths?.candidateA||[]).map((s:string,i:number)=><p key={`sa-${i}`}><CheckCircle2 size={12}/>{s}</p>)}
            {(aiResult.weaknesses?.candidateA||[]).length>0&&<>
              <h4 className="weak-title" style={{marginTop:12}}>⚠️ {a?.name||"A"} 的短板</h4>
              {(aiResult.weaknesses?.candidateA||[]).map((s:string,i:number)=><p key={`wa-${i}`} className="weak-line"><AlertTriangle size={12}/>{s}</p>)}
            </>}
          </div>
          <div>
            <h4>{(aiResult.strengths?.candidateB||[]).length>0?<>✅ {b?.name||"B"} 的优势</>:null}</h4>
            {(aiResult.strengths?.candidateB||[]).map((s:string,i:number)=><p key={`sb-${i}`}><CheckCircle2 size={12}/>{s}</p>)}
            {(aiResult.weaknesses?.candidateB||[]).length>0&&<>
              <h4 className="weak-title" style={{marginTop:12}}>⚠️ {b?.name||"B"} 的短板</h4>
              {(aiResult.weaknesses?.candidateB||[]).map((s:string,i:number)=><p key={`wb-${i}`} className="weak-line"><AlertTriangle size={12}/>{s}</p>)}
            </>}
          </div>
        </div>
      </div>
    </div>:null)}
  </section>;
}

function EvolutionPage(){const [role,setRole]=useState("java-backend-engineer");const [skill,setSkill]=useState("Java");const [months,setMonths]=useState(12);const [data,setData]=useState<any>(null);const [loading,setLoading]=useState(false);const [updated,setUpdated]=useState(timeText());const load=async()=>{setLoading(true);try{const evolution=await json(`/api/platform/java/api/evolution?jobId=${encodeURIComponent(role)}`);setData(evolution);const skills=Array.from(new Set((evolution.series||[]).map((x:any)=>x.skill))) as string[];if(!skills.includes(skill))setSkill(skills[0]||"");setUpdated(timeText())}finally{setLoading(false)}};useEffect(()=>{load()},[role]);const skills=Array.from(new Set((data?.series||[]).map((x:any)=>x.skill))) as string[];const all=(data?.series||[]).filter((x:any)=>x.skill===skill).sort((a:any,b:any)=>a.period.localeCompare(b.period));const rows=all.slice(-months);const max=Math.max(1,...rows.map((x:any)=>x.demand));const points=rows.map((x:any,i:number)=>`${20+i*(960/Math.max(1,rows.length-1))},${315-x.demand/max*280}`).join(" ");return <><div className="page-actions"><span><Clock3/>更新时间：{updated}</span><button className="ghost-action spring-hover" onClick={load} disabled={loading}><RefreshCw className={loading?"spin":""}/>{loading?"刷新中":"刷新数据"}</button></div><section className="evolution-panel market-chart"><div className="trend-filter"><label><span>特定岗位</span><select value={role} onChange={e=>setRole(e.target.value)}>{(data?.roleOptions||[]).map((x:any)=><option key={x.roleId} value={x.roleId}>{x.role}（{x.recordCount}）</option>)}</select></label><label><span>技能趋势</span><select value={skill} onChange={e=>setSkill(e.target.value)}>{skills.map(x=><option key={x}>{x}</option>)}</select></label><div><span>时间范围</span>{[[6,"6个月"],[12,"12个月"],[24,"24个月"]].map(([n,l])=><button className={months===n?"active":""} onClick={()=>setMonths(n as number)} key={n}>{l}</button>)}</div></div><div className="chart-title"><div><h3>{skill||"技能"} · {data?.title||"岗位需求趋势"}</h3><span>当前需求量 <b>{rows.at(-1)?.demand||0}</b> · 数据点 {rows.length} 个 · 来源证据 {rows.at(-1)?.sourceCount||0}</span></div></div><div className="market-canvas"><div className="axis-labels"><span>{max}</span><span>{Math.round(max*.66)}</span><span>{Math.round(max*.33)}</span><span>0</span></div><svg viewBox="0 0 1000 340" preserveAspectRatio="none"><defs><linearGradient id="marketArea" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#9bf2e9" stopOpacity=".35"/><stop offset="1" stopColor="#7c5cff" stopOpacity="0"/></linearGradient></defs><polygon points={`${points} 980,330 20,330`} fill="url(#marketArea)"/><polyline points={points} fill="none" stroke="#9bf2e9" strokeWidth="4"/>{rows.map((x:any,i:number)=><circle key={x.period} cx={20+i*(960/Math.max(1,rows.length-1))} cy={315-x.demand/max*280} r="5" fill="#131318" stroke="#cabeff" strokeWidth="3"/>)}</svg></div><div className="time-axis">{rows.map((x:any)=><span key={x.period}>{x.period}</span>)}</div></section></>}
