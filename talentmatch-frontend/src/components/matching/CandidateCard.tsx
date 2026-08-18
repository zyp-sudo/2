import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type PointerEvent as ReactPointerEvent,
  type KeyboardEvent as ReactKeyboardEvent,
} from "react";
import { motion, AnimatePresence } from "motion/react";
import {
  GripHorizontal,
  Loader2,
  Menu,
  Archive,
  Sparkles,
  Trash2,
  UserRound,
} from "lucide-react";
import type { AssessmentViewModel } from "../../types";
import type { ResumeEvidenceAudit, ResumeFieldEvidence } from "../../../resume-evidence";
import { CandidateAvatar } from "../common/CandidateAvatar";

/* ================================================================
   CardData — per-candidate card state
   ================================================================ */
export interface ResultPanelState {
  x: number;
  y: number;
  width: number;
  height: number;
  minimized: boolean;
}

export interface CardData {
  id: string;
  name: string;
  avatar?: string;
  skills: string;
  years: string;
  education: string;
  experience: string;
  resumeText: string;
  rawResumeText?: string;
  fieldEvidence?: ResumeFieldEvidence[];
  evidenceCoverage?: ResumeEvidenceAudit["coverage"];
  parseAudit?: {
    parser: string;
    pageCount: number;
    ocrApplied: boolean;
    ocrPages: number[];
    layout: string;
    qualityStatus: "ok" | "needs_review" | "failed";
    qualityScore?: number;
    warnings: string[];
  };
  sourceCandidateId?: string;
  targetJobId: string;
  targetJobTitle: string;
  x: number;
  y: number;
  result: AssessmentViewModel | null;
  evaluating: boolean;
  resultPanel?: ResultPanelState;
}

type JobOption = { id: string; name: string; description?: string };

const EVIDENCE_FIELD_LABELS: Record<ResumeFieldEvidence["field"], string> = {
  name: "姓名",
  skill: "技能",
  years: "工作年限",
  education: "教育背景",
  experience: "项目/工作经历",
  desiredJobTitle: "目标岗位",
};

/* ================================================================
   CandidateCard props
   ================================================================ */
interface CandidateCardProps {
  card: CardData;
  jobOptions: JobOption[];
  onUpdate: (id: string, patch: Partial<CardData>) => void;
  onDelete: (id: string) => void;
  onArchive?: (id: string) => void | Promise<void>;
  onOrganize?: (id: string) => void | Promise<void>;
  onEvaluate: (id: string) => void;
  onSelect: (id: string) => void;
  isSelected: boolean;
  isLinked?: boolean;
  highlighted?: boolean;
  onAutoFillJob?: (title: string) => Promise<JobOption | null>;
  zoom?: number;
}

/* ================================================================
   CandidateCard — self-contained draggable candidate input card
   ================================================================ */
export default function CandidateCard({
  card,
  jobOptions,
  onUpdate,
  onDelete,
  onArchive,
  onOrganize,
  onEvaluate,
  onSelect,
  isSelected,
  isLinked = false,
  highlighted = false,
  onAutoFillJob,
  zoom = 1,
}: CandidateCardProps) {
  const [expanded, setExpanded] = useState(false);
  const [archiving, setArchiving] = useState(false);
  const [organizing, setOrganizing] = useState(false);
  const cardRef = useRef<HTMLDivElement>(null);
  const dragRef = useRef({
    active: false,
    offsetX: 0,
    offsetY: 0,
    cardX: 0,
    cardY: 0,
  });
  const [deleting, setDeleting] = useState(false);

  /* ── Organize quick fields while preserving the original resume ── */
  const organizeResume = useCallback(() => {
    const structured = [
      `姓名：${card.name || "未填写"}`,
      `核心技能：${card.skills || "未填写"}`,
      `相关经验：${card.years || "未填写"}年`,
      `学历：${card.education}`,
      `项目/工作经历：${card.experience || "未填写"}`,
    ].join("\n");
    const original=(card.rawResumeText||card.resumeText).trim();
    const text=original?`${structured}\n\n原始简历：\n${original}`:structured;
    // #region agent log
    fetch("http://127.0.0.1:7548/ingest/0f81154d-2635-4ba1-9239-2cb0d67fe146",{method:"POST",headers:{"Content-Type":"application/json","X-Debug-Session-Id":"ac4de3"},body:JSON.stringify({sessionId:"ac4de3",runId:"eval-debug",hypothesisId:"O1",location:"CandidateCard.tsx:organizeResume",message:"organize clicked",data:{name:card.name||"",resumeLen:(card.resumeText||"").length,rawLen:(card.rawResumeText||"").length,experienceLen:(card.experience||"").length,outLen:text.length,nested:original.includes("原始简历：")},timestamp:Date.now()})}).catch(()=>{});
    // #endregion
    onUpdate(card.id, { resumeText: text, rawResumeText: original });
  }, [card, onUpdate]);

  /* ── Drag: pointerdown anywhere except interactive controls ── */
  const onCardPointerDown = useCallback(
    (e: ReactPointerEvent) => {
      if (!cardRef.current) return;
      const target=e.target as HTMLElement;
      if(target.closest("button,input,textarea,select,a,label,[contenteditable='true']"))return;
      e.preventDefault();
      if(card.result)onSelect(card.id);
      // Use the workspace (unscaled) as coordinate reference, not the
      // scaled canvas parent — avoids transform-offset issues.
      const ws = cardRef.current.closest('.match-workspace') as HTMLElement | null;
      const wsRect = ws?.getBoundingClientRect();
      const s = zoom || 1;
      const wsLeft = wsRect ? wsRect.left : 0;
      const wsTop = wsRect ? wsRect.top : 0;
      // Mouse delta from workspace origin in VISUAL pixels
      const dx = e.clientX - wsLeft;
      const dy = e.clientY - wsTop;
      // Convert visual pixels → logical (pre-scale) coordinates
      const logicalX = dx / s;
      const logicalY = dy / s;
      dragRef.current = {
        active: true,
        offsetX: logicalX - card.x,
        offsetY: logicalY - card.y,
        cardX: card.x,
        cardY: card.y,
      };
      cardRef.current.setPointerCapture(e.pointerId);
    },
    [card.id, card.result, card.x, card.y, onSelect, zoom],
  );

  /* ── Drag: pointermove (fires on the card due to capture) ── */
  const onPointerMove = useCallback((e: ReactPointerEvent) => {
    if (!dragRef.current.active) return;
    const el = cardRef.current;
    if (!el) return;
    const ws = el.closest('.match-workspace') as HTMLElement | null;
    const wsRect = ws?.getBoundingClientRect();
    const s = zoom || 1;
    const wsLeft = wsRect ? wsRect.left : 0;
    const wsTop = wsRect ? wsRect.top : 0;
    const dx = e.clientX - wsLeft;
    const dy = e.clientY - wsTop;
    const logicalX = dx / s;
    const logicalY = dy / s;
    const newX = logicalX - dragRef.current.offsetX;
    const newY = logicalY - dragRef.current.offsetY;
    el.style.left = `${newX}px`;
    el.style.top = `${newY}px`;
  }, [zoom]);

  /* ── Drag: pointerup — commit position to parent ── */
  const onPointerUp = useCallback(
    (e: ReactPointerEvent) => {
      if (!dragRef.current.active) return;
      dragRef.current.active = false;
      const el = cardRef.current;
      if (!el) return;
      el.releasePointerCapture(e.pointerId);
      // Read final DOM position back
      const left = parseFloat(el.style.left);
      const top = parseFloat(el.style.top);
      if (!isNaN(left) && !isNaN(top)) {
        // Only emit if position actually changed (avoid noise)
        if (Math.abs(left - card.x) > 1 || Math.abs(top - card.y) > 1) {
          onUpdate(card.id, { x: left, y: top });
        }
      }
    },
    [card, onUpdate],
  );

  /* ── Document-level pointerup safety net ── */
  useEffect(() => {
    const up = () => {
      if (!dragRef.current.active) return;
      dragRef.current.active = false;
      const el = cardRef.current;
      if (!el) return;
      const left = parseFloat(el.style.left);
      const top = parseFloat(el.style.top);
      if (!isNaN(left) && !isNaN(top)) {
        onUpdate(card.id, { x: left, y: top });
      }
    };
    document.addEventListener("pointerup", up);
    return () => document.removeEventListener("pointerup", up);
  }, [card.id, onUpdate]);

  /* ── Keyboard accessibility ── */
  const handleKeyDown = useCallback(
    (e: ReactKeyboardEvent) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        setExpanded((v) => !v);
      }
    },
    [],
  );

  /* ── Has the user filled anything in? ── */
  const hasContent =
    card.name || card.skills || card.years || card.experience || card.resumeText;

  /* ── Delete animation ── */
  const handleDelete = useCallback(() => {
    setDeleting(true);
    setTimeout(() => onDelete(card.id), 240);
  }, [card.id, onDelete]);

  /* ══════════════════════════════════════════════════════════════════════
     Candidate card — existing rendering
     ══════════════════════════════════════════════════════════════════════ */

  return (
    <AnimatePresence>
      {!deleting && (
        <motion.div
          ref={cardRef}
          data-card-id={card.id}
          data-optimal-talent={highlighted ? "true" : "false"}
          className={`candidate-card ${expanded ? "candidate-card--expanded" : ""} ${isSelected ? "candidate-card--selected" : ""} ${isLinked ? "candidate-card--linked" : ""} ${card.evaluating ? "candidate-card--evaluating" : ""} ${highlighted ? "candidate-card--highlighted" : ""}`}
          style={{ left: `${card.x}px`, top: `${card.y}px` }}
          role="region"
          aria-label={`候选人卡片：${card.name || "未命名"}${highlighted ? "（当前最优人选）" : ""}`}
          initial={{ opacity: 0, scale: 0.88, y: 12 }}
          animate={{ opacity: 1, scale: 1, y: 0 }}
          exit={{ opacity: 0, scale: 0.85, y: 10 }}
          transition={{ duration: 0.3, ease: [0.16, 1, 0.3, 1] }}
          onPointerDown={onCardPointerDown}
          onPointerMove={onPointerMove}
          onPointerUp={onPointerUp}
        >
          {highlighted && (
            <span className="candidate-card__optimal-badge" aria-hidden="true">
              <Sparkles size={12} />
              最优人选
            </span>
          )}
          {/* ── Header bar (drag handle) ── */}
          <div
            className="candidate-card__header"
          >
            <span
              className="candidate-card__grip"
              aria-hidden="true"
            >
              <GripHorizontal />
            </span>

            <div className="candidate-card__name">
              {card.evaluating ? (
                <Loader2 className="spin" />
              ) : card.avatar ? (
                <CandidateAvatar name={card.name} avatar={card.avatar} size={20} style={{ borderRadius: "50%" }} />
              ) : (
                <UserRound />
              )}
              <input
                className="candidate-card__name-input"
                value={card.name}
                onChange={(e) => onUpdate(card.id, { name: e.target.value })}
                placeholder="候选人姓名"
                aria-label="候选人姓名"
                onClick={(e) => e.stopPropagation()}
                onPointerDown={(e) => e.stopPropagation()}
              />
            </div>

            {/* ── Score badge (when evaluated) ── */}
            {card.result && (
              <span
                className={`candidate-card__badge ${card.result.score >= 80 ? "candidate-card__badge--high" : card.result.score >= 60 ? "candidate-card__badge--mid" : "candidate-card__badge--low"}`}
              >
                {card.result.score}分
              </span>
            )}

            <button
              className="candidate-card__toggle"
              onClick={(e) => {
                e.stopPropagation();
                onSelect(card.id);
                setExpanded((v) => !v);
              }}
              onPointerDown={(e) => e.stopPropagation()}
              aria-label={expanded ? "折叠卡片" : "展开候选人分析"}
              title={expanded ? "折叠" : "展开候选人分析"}
              tabIndex={0}
              onKeyDown={handleKeyDown}
            >
              <Menu />
            </button>
          </div>

          {/* ── Body (collapsible) ── */}
          <AnimatePresence initial={false}>
            {expanded && (
              <motion.div
                className="candidate-card__body"
                initial={{ height: 0, opacity: 0 }}
                animate={{ height: "auto", opacity: 1 }}
                exit={{ height: 0, opacity: 0 }}
                transition={{ duration: 0.3, ease: [0.16, 1, 0.3, 1] }}
              >
                <div className="candidate-card__fields">
                  {/* ── Per-card job selector ── */}
                  <label className="candidate-card__field">
                    <span>目标岗位</span>
                    <div className="candidate-card__job-picker">
                      <select
                        className="candidate-card__job-select"
                        value={jobOptions.some(j=>j.id===card.targetJobId)?card.targetJobId:"_custom"}
                        onChange={event=>{
                          const value=event.target.value;
                          const selected=jobOptions.find(item=>item.id===value);
                          if(selected){
                            onUpdate(card.id,{targetJobId:selected.id,targetJobTitle:selected.name});
                          }else{
                            onUpdate(card.id,{targetJobId:"_custom",targetJobTitle:""});
                          }
                        }}
                        onPointerDown={e=>e.stopPropagation()}
                        aria-label="候选人目标岗位"
                        style={{marginBottom:(card.targetJobId==="_custom"||!jobOptions.some(j=>j.id===card.targetJobId))?6:0}}
                      >
                        {jobOptions.map(item=><option key={item.id} value={item.id}>{item.name}</option>)}
                        <option value="_custom">✏️ 自定义岗位…</option>
                      </select>
                      {(card.targetJobId === "_custom" || (!jobOptions.some(j => j.id === card.targetJobId) && card.targetJobId)) && (
                        <div className="candidate-card__job-custom" style={{display:"flex",gap:6,alignItems:"center"}}>
                          <input
                            value={card.targetJobTitle}
                            onChange={e => {
                              onUpdate(card.id, { targetJobId: "_custom", targetJobTitle: e.target.value });
                            }}
                            placeholder="输入岗位名称，如：前端开发工程师"
                            onPointerDown={e => e.stopPropagation()}
                            style={{ flex: 1, minWidth: 0, marginTop: 0 }}
                          />
                          {onAutoFillJob && card.targetJobTitle && card.targetJobTitle.length >= 2 && (
                            <button
                              type="button"
                              className="candidate-card__autofill-btn"
                              onClick={async (e) => {
                                e.stopPropagation();
                                e.preventDefault();
                                const result = await onAutoFillJob(card.targetJobTitle);
                                if (result?.id && result.id !== "_custom") {
                                  onUpdate(card.id, { targetJobId: result.id, targetJobTitle: result.name });
                                }
                              }}
                              onPointerDown={e => e.stopPropagation()}
                              title="AI 自动补全岗位信息"
                              style={{flex:"none",border:"1px solid #EFF6FF",borderRadius:8,background:"#EFF6FF",color:"#075ECC",cursor:"pointer",padding:"6px 10px"}}
                            ><Sparkles size={12}/></button>
                          )}
                        </div>
                      )}
                    </div>
                  </label>
                  <label className="candidate-card__field">
                    <span>核心技能</span>
                    <input
                      value={card.skills}
                      onChange={(e) =>
                        onUpdate(card.id, { skills: e.target.value })
                      }
                      placeholder="Java, Python, 产品设计…"
                      onPointerDown={(e) => e.stopPropagation()}
                    />
                  </label>
                  <div className="candidate-card__row">
                    <label className="candidate-card__field">
                      <span>工作年限</span>
                      <input
                        value={card.years}
                        onChange={(e) =>
                          onUpdate(card.id, { years: e.target.value })
                        }
                        placeholder="如 3"
                        onPointerDown={(e) => e.stopPropagation()}
                      />
                    </label>
                    <label className="candidate-card__field">
                      <span>学历</span>
                      <select
                        value={card.education}
                        onChange={(e) =>
                          onUpdate(card.id, { education: e.target.value })
                        }
                        onPointerDown={(e) => e.stopPropagation()}
                      >
                        <option value="">未识别</option>
                        <option>本科</option>
                        <option>硕士</option>
                        <option>博士</option>
                        <option>专科</option>
                        <option>高中及以下</option>
                      </select>
                    </label>
                  </div>
                  <label className="candidate-card__field">
                    <span>项目/工作经历</span>
                    <textarea
                      value={card.experience}
                      onChange={(e) =>
                        onUpdate(card.id, { experience: e.target.value })
                      }
                      placeholder="简述项目背景、职责、成果…"
                      rows={3}
                      onPointerDown={(e) => e.stopPropagation()}
                    />
                  </label>
                  <label className="candidate-card__field">
                    <span>完整简历文本</span>
                    <textarea
                      value={card.resumeText}
                      onChange={(e) =>
                        onUpdate(card.id, { resumeText: e.target.value })
                      }
                      placeholder="粘贴完整简历，或点击下方「整理」生成结构化评估内容…"
                      rows={5}
                      onPointerDown={(e) => e.stopPropagation()}
                    />
                  </label>
                  {(card.parseAudit || Boolean(card.fieldEvidence?.length)) && (
                    <section className="candidate-card__evidence" aria-label="简历解析与抽取证据">
                      <div className="candidate-card__evidence-head">
                        <strong>解析与抽取证据</strong>
                        {card.evidenceCoverage && (
                          <span className={card.evidenceCoverage.status === "complete" ? "is-complete" : "needs-review"}>
                            已定位 {card.evidenceCoverage.supportedClaims}/{card.evidenceCoverage.totalClaims}
                          </span>
                        )}
                      </div>
                      {card.parseAudit && (
                        <p className="candidate-card__parse-audit">
                          {card.parseAudit.ocrApplied
                            ? `OCR 已处理第 ${card.parseAudit.ocrPages.join("、") || "1"} 页`
                            : "使用文档文本层"}
                          {` · 共 ${card.parseAudit.pageCount} 页 · ${card.parseAudit.layout}`}
                          {typeof card.parseAudit.qualityScore === "number" ? ` · 质量 ${Math.round(card.parseAudit.qualityScore * 100)}%` : ""}
                        </p>
                      )}
                      {Boolean(card.fieldEvidence?.length) && (
                        <ul className="candidate-card__evidence-list">
                          {card.fieldEvidence!.slice(0, 12).map((item, index) => (
                            <li key={`${item.field}-${item.value}-${index}`}>
                              <b>{EVIDENCE_FIELD_LABELS[item.field]}</b>
                              <span>{item.value}</span>
                              <small>第 {item.line} 行：{item.snippet}</small>
                            </li>
                          ))}
                        </ul>
                      )}
                      {card.evidenceCoverage?.status === "needs_review" && (
                        <p className="candidate-card__evidence-warning">未定位字段不会作为可靠证据，建议对照原文复核。</p>
                      )}
                    </section>
                  )}
                </div>

                  {/* ── Card actions inside expanded body ── */}
                  <div className="candidate-card__actions" style={{display:"flex",gap:8,paddingTop:4}}>
                    <button
                      className="candidate-card__generate"
                      disabled={organizing}
                      onClick={async(e)=>{
                        e.stopPropagation();
                        if(onOrganize){
                          setOrganizing(true);
                          try{await onOrganize(card.id)}finally{setOrganizing(false)}
                          return;
                        }
                        organizeResume();
                      }}
                      title="用 AI 从简历整理姓名、技能、经验和学历"
                      aria-label="整理评估内容"
                    >
                      <Sparkles/> {organizing?"整理中…":"整理"}
                    </button>
                    {onArchive&&(
                      <button
                        className="candidate-card__archive"
                        disabled={archiving}
                        onClick={async(e)=>{
                          e.stopPropagation();
                          setArchiving(true);
                          try{await onArchive(card.id)}finally{setArchiving(false)}
                        }}
                        aria-label="归档到人才库"
                        title="归档到人才库，供「添加已有」选用"
                      >
                        <Archive/> {archiving?"归档中…":"归档"}
                      </button>
                    )}
                    <button
                      className="candidate-card__delete"
                      onClick={(e)=>{e.stopPropagation();handleDelete()}}
                      aria-label="删除候选人卡片"
                      title="删除候选人卡片"
                    >
                      <Trash2/>
                    </button>
                </div>
              </motion.div>
            )}
          </AnimatePresence>

          {/* ── Footer: evaluate button, always visible ── */}
          <div className="candidate-card__footer">
            {/* quick summary when collapsed */}
            {!expanded && hasContent && (
              <span className="candidate-card__summary">
                {card.skills && `${card.skills}`}
                {card.years && ` · ${card.years}年`}
                {card.education && card.education !== "本科" && ` · ${card.education}`}
              </span>
            )}
            <button
              className="candidate-card__evaluate"
              onClick={(e) => {
                e.stopPropagation();
                onEvaluate(card.id);
              }}
              disabled={card.evaluating || card.resumeText.length < 30}
              aria-label="智能评估候选人"
            >
              {card.evaluating ? (
                <>
                  <Loader2 className="spin" /> 评估中…
                </>
              ) : (
                <>
                  <Sparkles /> 智能评估
                </>
              )}
            </button>
          </div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
