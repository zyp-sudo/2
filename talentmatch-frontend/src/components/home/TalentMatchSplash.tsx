import { useEffect, useRef, useState, type CSSProperties } from "react";
import { createPortal } from "react-dom";

const SPLASH_SEEN_KEY = "talentmatch-splash-seen";

function isAuthenticatedClient(): boolean {
  try {
    return Boolean(localStorage.getItem("talentmatch_token"));
  } catch {
    return false;
  }
}

function hasSeenSplash(): boolean {
  try {
    // Already signed in → never replay intro (bug: sessionStorage was wiped on new tab/session).
    if (isAuthenticatedClient()) return true;
    if (localStorage.getItem(SPLASH_SEEN_KEY) === "1") return true;
    // Migrate prior session-only flag so this browser keeps the skip.
    if (sessionStorage.getItem(SPLASH_SEEN_KEY) === "1") {
      localStorage.setItem(SPLASH_SEEN_KEY, "1");
      return true;
    }
    return false;
  } catch {
    return false;
  }
}

function markSplashSeen(): void {
  try {
    localStorage.setItem(SPLASH_SEEN_KEY, "1");
    sessionStorage.setItem(SPLASH_SEEN_KEY, "1");
  } catch {}
}

function notifySplashDone(): void {
  window.dispatchEvent(new CustomEvent("talentmatch:splash-done"));
}

function notifyHomeReady(): void {
  window.dispatchEvent(new CustomEvent("talentmatch:home-ready"));
}

export function signalHomeReady(): void {
  notifyHomeReady();
}

export function isHomeSplashPending(): boolean {
  if (typeof window === "undefined") return false;
  if (window.matchMedia("(max-width: 900px)").matches) return false;
  return !hasSeenSplash();
}

export default function TalentMatchSplash(){
  const titleRef=useRef<HTMLHeadingElement|null>(null);
  const splashRef=useRef<HTMLDivElement|null>(null);
  const exitGuardRef=useRef(false);
  const [isDesktop,setIsDesktop]=useState(()=>window.matchMedia("(min-width: 901px)").matches);
  const [closing,setClosing]=useState(false);
  const [visible,setVisible]=useState(()=>!hasSeenSplash());

  useEffect(()=>{
    if(!visible){
      markSplashSeen();
      notifySplashDone();
      notifyHomeReady();
    }
  },[]);

  useEffect(()=>{
    const media=window.matchMedia("(min-width: 901px)");
    const update=()=>setIsDesktop(media.matches);
    media.addEventListener("change",update);
    return()=>media.removeEventListener("change",update);
  },[]);

  useEffect(()=>{
    if(!isDesktop||!visible)return;
    document.body.classList.add("talent-splash-active");
    const previousOverflow=document.body.style.overflow;
    document.body.style.overflow="hidden";
    return()=>{
      document.body.classList.remove("talent-splash-active");
      document.body.style.overflow=previousOverflow;
    };
  },[isDesktop,visible]);

  if(!visible||!isDesktop)return null;
  const enter=()=>{
    if(closing||exitGuardRef.current)return;
    const title=titleRef.current;
    const target=document.querySelector<HTMLElement>(".brand-logo__text strong");
    const splash=splashRef.current;
    if(title&&target&&splash){
      const titleBox=title.getBoundingClientRect();
      const targetBox=target.getBoundingClientRect();
      const dockX=targetBox.left+targetBox.width/2-(titleBox.left+titleBox.width/2);
      const dockY=targetBox.top+targetBox.height/2-(titleBox.top+titleBox.height/2);
      const dockScale=Math.max(.08,Math.min(.34,targetBox.width/titleBox.width));
      splash.style.setProperty("--dock-x",`${dockX}px`);
      splash.style.setProperty("--dock-y",`${dockY}px`);
      splash.style.setProperty("--dock-scale",String(dockScale));
    }
    markSplashSeen();
    setClosing(true);
    // Start homepage fetch during the exit animation; keep splash up until home is ready.
    notifySplashDone();

    let animDone=false;
    let homeReady=false;
    const t0=Date.now();
    const finishExit=()=>{
      if(exitGuardRef.current||!animDone||!homeReady)return;
      exitGuardRef.current=true;
      const splash=splashRef.current;
      const home=document.querySelector<HTMLElement>(".home-editorial-page");
      const right=splash?.querySelector<HTMLElement>(".talent-splash__panel--right");
      // #region agent log
      fetch('http://127.0.0.1:7548/ingest/0f81154d-2635-4ba1-9239-2cb0d67fe146',{method:'POST',headers:{'Content-Type':'application/json','X-Debug-Session-Id':'acfb03'},body:JSON.stringify({sessionId:'acfb03',runId:'g1-exit',hypothesisId:'G1',location:'TalentMatchSplash.tsx:finishExit',message:'splash exit unmount',data:{elapsedMs:Date.now()-t0,splashOpacity:splash?getComputedStyle(splash).opacity:null,homeVis:home?getComputedStyle(home).visibility:null,awaiting:!!home?.classList.contains('is-awaiting-data'),rightX:right?Math.round(right.getBoundingClientRect().left):null},timestamp:Date.now()})}).catch(()=>{});
      // #endregion
      setVisible(false);
    };
    const onHomeReady=()=>{
      homeReady=true;
      // #region agent log
      fetch('http://127.0.0.1:7548/ingest/0f81154d-2635-4ba1-9239-2cb0d67fe146',{method:'POST',headers:{'Content-Type':'application/json','X-Debug-Session-Id':'acfb03'},body:JSON.stringify({sessionId:'acfb03',runId:'g1-exit',hypothesisId:'G1',location:'TalentMatchSplash.tsx:onHomeReady',message:'home-ready received',data:{elapsedMs:Date.now()-t0,animDone},timestamp:Date.now()})}).catch(()=>{});
      // #endregion
      finishExit();
    };
    window.addEventListener("talentmatch:home-ready",onHomeReady);
    window.setTimeout(()=>{
      animDone=true;
      const splash=splashRef.current;
      const right=splash?.querySelector<HTMLElement>(".talent-splash__panel--right");
      // #region agent log
      fetch('http://127.0.0.1:7548/ingest/0f81154d-2635-4ba1-9239-2cb0d67fe146',{method:'POST',headers:{'Content-Type':'application/json','X-Debug-Session-Id':'acfb03'},body:JSON.stringify({sessionId:'acfb03',runId:'g1-exit',hypothesisId:'G1',location:'TalentMatchSplash.tsx:animDone',message:'exit anim mark done',data:{elapsedMs:Date.now()-t0,homeReady,splashOpacity:splash?getComputedStyle(splash).opacity:null,rightX:right?Math.round(right.getBoundingClientRect().left):null,rightTx:right?getComputedStyle(right).transform:null},timestamp:Date.now()})}).catch(()=>{});
      // #endregion
      finishExit();
    },1080);
    // Safety: never trap users if homepage load hangs.
    window.setTimeout(()=>{
      animDone=true;
      homeReady=true;
      window.removeEventListener("talentmatch:home-ready",onHomeReady);
      finishExit();
    },4200);
  };

  return createPortal(<div ref={splashRef} className={`talent-splash${closing?" is-closing":""}`} role="dialog" aria-modal="true" aria-label="TalentMatch 网站入口">
    <div className="talent-splash__panel talent-splash__panel--left" aria-hidden="true"/>
    <div className="talent-splash__panel talent-splash__panel--right" aria-hidden="true"/>
    <div className="talent-splash__shade" aria-hidden="true"/>

    <div className="talent-splash__topline">
      <span>TM / 2026</span>
      <span>INTELLIGENT TALENT ENGINE</span>
    </div>

    <div className="talent-splash__content">
      <p className="talent-splash__eyebrow">CONNECTING POTENTIAL WITH OPPORTUNITY</p>
      <h1 ref={titleRef} aria-label="TalentMatch">
        {"TALENTMATCH".split("").map((letter,index)=><span key={`${letter}-${index}`} style={{"--letter-index":index} as CSSProperties}>{letter}</span>)}
      </h1>
      <div className="talent-splash__slogans" aria-label="让人才被看见，让岗位找到答案">
        <span>让人才被看见</span>
        <i aria-hidden="true"/>
        <span>让岗位找到答案</span>
      </div>
      <button className="talent-splash__enter" onClick={enter} type="button">
        <span>开始探索</span>
        <i aria-hidden="true">↗</i>
      </button>
    </div>

    <div className="talent-splash__progress" aria-hidden="true"><span/></div>
    <p className="talent-splash__hint">CLICK TO ENTER · TALENTMATCH</p>
  </div>,document.body);
}
