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
  Check,
  ChevronDown,
  GripHorizontal,
  Loader2,
  Menu,
  Sparkles,
  Trash2,
  UserRound,
} from "lucide-react";
import type { AssessmentViewModel } from "../types";

/* ================================================================
   CardData — per-candidate card state
   ================================================================ */
export interface CardData {
  id: string;
  name: string;
  skills: string;
  years: string;
  education: string;
  experience: string;
  resumeText: string;
  targetJobId: string;
  targetJobTitle: string;
  x: number;
  y: number;
  result: AssessmentViewModel | null;
  evaluating: boolean;
}

type JobOption = { id: string; name: string; description?: string };

/* ================================================================
   CandidateCard props
   ================================================================ */
interface CandidateCardProps {
  card: CardData;
  jobOptions: JobOption[];
  onUpdate: (id: string, patch: Partial<CardData>) => void;
  onDelete: (id: string) => void;
  onEvaluate: (id: string) => void;
  onSelect: (id: string) => void;
  isSelected: boolean;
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
  onEvaluate,
  onSelect,
  isSelected,
  highlighted = false,
  onAutoFillJob,
  zoom = 1,
}: CandidateCardProps) {
  const [expanded, setExpanded] = useState(false);
  const [jobPickerOpen, setJobPickerOpen] = useState(false);
  const [customJobTitle, setCustomJobTitle] = useState("");
  const jobPickerRef = useRef<HTMLDivElement>(null);
  const cardRef = useRef<HTMLDivElement>(null);
  const dragRef = useRef({
    active: false,
    offsetX: 0,
    offsetY: 0,
    cardX: 0,
    cardY: 0,
  });
  const [deleting, setDeleting] = useState(false);

  /* ── Generate resume text from quick-fill fields ── */
  const generateResume = useCallback(() => {
    const text = [
      `姓名：${card.name || "未填写"}`,
      `核心技能：${card.skills || "未填写"}`,
      `相关经验：${card.years || "未填写"}年`,
      `学历：${card.education}`,
      `项目/工作经历：${card.experience || "未填写"}`,
    ].join("\n");
    onUpdate(card.id, { resumeText: text });
  }, [card, onUpdate]);

  /* ── Drag: pointerdown on header ── */
  const onHeaderPointerDown = useCallback(
    (e: ReactPointerEvent) => {
      if (!cardRef.current) return;
      e.preventDefault();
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
    [card.x, card.y, zoom],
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
          className={`candidate-card ${expanded ? "candidate-card--expanded" : ""} ${isSelected ? "candidate-card--selected" : ""} ${card.evaluating ? "candidate-card--evaluating" : ""} ${highlighted && card.result ? "candidate-card--highlighted" : ""}`}
          style={{ left: `${card.x}px`, top: `${card.y}px` }}
          role="region"
          aria-label={`候选人卡片：${card.name || "未命名"}`}
          initial={{ opacity: 0, scale: 0.88, y: 12 }}
          animate={{ opacity: 1, scale: 1, y: 0 }}
          exit={{ opacity: 0, scale: 0.85, y: 10 }}
          transition={{ duration: 0.3, ease: [0.16, 1, 0.3, 1] }}
          onPointerMove={onPointerMove}
          onPointerUp={onPointerUp}
        >
          {/* ── Header bar (drag handle) ── */}
          <div
            className="candidate-card__header"
            onPointerDown={onHeaderPointerDown}
          >
            <button
              className="candidate-card__grip"
              aria-label="拖拽移动卡片"
              tabIndex={-1}
            >
              <GripHorizontal />
            </button>

            <div className="candidate-card__name">
              {card.evaluating ? (
                <Loader2 className="spin" />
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
                    <div className="candidate-card__job-picker" ref={jobPickerRef}>
                      <div className="candidate-card__job-row">
                        <button
                          type="button"
                          className="candidate-card__job-trigger"
                          onClick={() => setJobPickerOpen(prev => !prev)}
                          onBlur={() => setTimeout(() => setJobPickerOpen(false), 150)}
                          onPointerDown={e => e.stopPropagation()}
                        >
                          <span>
                            {card.targetJobId === "_custom"
                              ? (card.targetJobTitle || "自定义岗位…")
                              : (jobOptions.find(j => j.id === card.targetJobId)?.name || "选择岗位…")}
                          </span>
                          <ChevronDown size={12} />
                        </button>
                        {jobPickerOpen && (
                          <div className="candidate-card__job-menu">
                            {jobOptions.map(j => (
                              <button
                                key={j.id}
                                type="button"
                                className={`candidate-card__job-menu-item${card.targetJobId === j.id ? " active" : ""}`}
                                onPointerDown={e => e.stopPropagation()}
                                onClick={() => {
                                  onUpdate(card.id, { targetJobId: j.id, targetJobTitle: j.name });
                                  setJobPickerOpen(false);
                                }}
                              >
                                {j.name}
                                {card.targetJobId === j.id && <Check size={11} />}
                              </button>
                            ))}
                            <div className="candidate-card__job-menu-divider" />
                            <button
                              type="button"
                              className={`candidate-card__job-menu-item${card.targetJobId === "_custom" ? " active" : ""}`}
                              onPointerDown={e => e.stopPropagation()}
                              onClick={() => {
                                onUpdate(card.id, { targetJobId: "_custom", targetJobTitle: "" });
                                setCustomJobTitle("");
                                setJobPickerOpen(false);
                              }}
                            >
                              ＋ 自定义岗位…
                            </button>
                          </div>
                        )}
                      </div>
                      {(card.targetJobId === "_custom" || (!jobOptions.some(j => j.id === card.targetJobId) && card.targetJobId)) && (
                        <div className="candidate-card__job-custom">
                          <input
                            value={card.targetJobId === "_custom" ? (card.targetJobTitle || customJobTitle) : card.targetJobTitle}
                            onChange={e => {
                              setCustomJobTitle(e.target.value);
                              onUpdate(card.id, { targetJobId: "_custom", targetJobTitle: e.target.value });
                            }}
                            placeholder="输入岗位名称，如：算法工程师"
                            onPointerDown={e => e.stopPropagation()}
                            style={{ flex: 1 }}
                          />
                          {onAutoFillJob && card.targetJobId === "_custom" && card.targetJobTitle && card.targetJobTitle.length >= 2 && (
                            <button
                              className="candidate-card__autofill-btn"
                              onClick={async (e) => {
                                e.stopPropagation();
                                const result = await onAutoFillJob(card.targetJobTitle);
                                if (result?.id) {
                                  onUpdate(card.id, { targetJobId: result.id, targetJobTitle: result.name });
                                }
                              }}
                              title="AI 自动补全岗位信息"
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
                      placeholder="粘贴完整简历，或点击上方「生成评估内容」从快捷字段生成…"
                      rows={5}
                      onPointerDown={(e) => e.stopPropagation()}
                    />
                  </label>
                </div>

                <div className="candidate-card__actions">
                  <button
                    className="candidate-card__generate"
                    onClick={(e) => {
                      e.stopPropagation();
                      generateResume();
                    }}
                  >
                    <Sparkles />
                    生成评估内容
                  </button>
                  <button
                    className="candidate-card__delete"
                    onClick={(e) => {
                      e.stopPropagation();
                      handleDelete();
                    }}
                  >
                    <Trash2 />
                  </button>
                </div>
              </motion.div>
            )}
          </AnimatePresence>

          {/* ── Footer: evaluate button ── */}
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
