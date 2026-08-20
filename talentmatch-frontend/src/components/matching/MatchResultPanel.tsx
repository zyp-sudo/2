import { useCallback, type CSSProperties, type PointerEvent as ReactPointerEvent, type RefObject } from "react";
import { ArrowUpRight, Check, GripHorizontal, Maximize2, Minimize2, UserRound, X } from "lucide-react";
import { MatchMetricBar } from "./TalentMatchCard";
import CompanyAgentPanel from "./CompanyAgentPanel";
import type { CardData, ResultPanelState } from "./CandidateCard";
import { radarFieldsFromCoverage, evaluateRequiredSkillCoverage, roleRequirementsFor, UNIFIED_RADAR_LABELS, unifiedRadarValues } from "../../../match-engine";

export const PANEL_MINI_W = 228;
export const PANEL_MINI_H = 56;
export const PANEL_DEFAULT_W = 300;
export const PANEL_DEFAULT_H = 420;

function Radar({ values }: { values: number[] }) {
  const n = 5;
  const radius = 104;
  const point = (i: number, scale: number) => {
    const a = -Math.PI / 2 + (i * Math.PI * 2) / n;
    return [150 + Math.cos(a) * radius * scale, 145 + Math.sin(a) * radius * scale] as const;
  };
  return (
    <div className="radar-wrap">
      <svg viewBox="0 0 300 290" role="img" aria-label="候选人能力雷达图，标度 0 到 100">
        {[1, 0.66, 0.33].map((s) => (
          <polygon key={s} points={UNIFIED_RADAR_LABELS.map((_, i) => point(i, s).join(",")).join(" ")} className="radar-grid" />
        ))}
        {UNIFIED_RADAR_LABELS.map((_, i) => {
          const [x2, y2] = point(i, 1);
          return <line key={i} x1="150" y1="145" x2={x2} y2={y2} className="radar-line" />;
        })}
        <polygon points={values.map((v, i) => point(i, Math.max(0, Math.min(100, Number(v) || 0)) / 100).join(",")).join(" ")} className="radar-value" />
        {[0.33, 0.66, 1].map((s) => {
          const [x, y] = point(0, s);
          return (
            <text key={s} x={x + 6} y={y + 3} className="radar-scale" fontSize="9">
              {Math.round(s * 100)}
            </text>
          );
        })}
        {UNIFIED_RADAR_LABELS.map((label, i) => {
          const [x, y] = point(i, 1.24);
          return (
            <text key={label} x={x} y={y} textAnchor="middle" dominantBaseline="middle">
              {label}
            </text>
          );
        })}
      </svg>
    </div>
  );
}

const adviceForLevel = (level: string) => {
  if (level === "卓越匹配") return "核心能力与岗位高度契合，建议优先安排面试。";
  if (level === "优秀匹配") return "关键技能覆盖充分，建议尽快推进面试。";
  if (level === "良好匹配") return "基础能力具备，建议重点考察学习与成长潜力。";
  if (level === "待观察") return "与目标岗位仍有差距，可同时关注更高匹配人选。";
  return "能力模型与岗位要求差距明显，建议暂缓或调整岗位要求。";
};

interface MatchResultPanelProps {
  card: CardData;
  panel: ResultPanelState;
  linked: boolean;
  workspaceRef: RefObject<HTMLDivElement | null>;
  onActivate: () => void;
  onUpdatePanel: (patch: Partial<ResultPanelState>) => void;
  onClose: () => void;
  onOpenGraph: (candidateName: string) => void;
  jobId: string;
  jobTitle: string;
}

export default function MatchResultPanel({
  card,
  panel,
  linked,
  workspaceRef,
  onActivate,
  onUpdatePanel,
  onClose,
  onOpenGraph,
  jobId,
  jobTitle,
}: MatchResultPanelProps) {
  const result = card.result;
  if (!result) return null;

  const resumeText = (card.resumeText || "").trim();
  const liveCoverage = resumeText.length >= 20
    ? evaluateRequiredSkillCoverage(roleRequirementsFor(card.targetJobId || jobId, card.targetJobTitle || jobTitle), resumeText)
    : null;
  const coverage = liveCoverage?.configurationValid ? liveCoverage : result.matching;
  const radarValues = unifiedRadarValues(coverage, result.score);
  const groupedRadar = coverage ? radarFieldsFromCoverage(coverage, result.score) : null;

  const minimized = panel.minimized;
  const width = minimized ? PANEL_MINI_W : panel.width;
  const height = minimized ? PANEL_MINI_H : panel.height;

  const startDrag = useCallback(
    (event: ReactPointerEvent<HTMLDivElement>) => {
      if ((event.target as HTMLElement).closest("button")) return;
      const workspace = workspaceRef.current;
      if (!workspace) return;
      event.preventDefault();
      onActivate();
      const start = { x: event.clientX, y: event.clientY, left: panel.x, top: panel.y };
      let last = { x: panel.x, y: panel.y };
      const onMove = (next: PointerEvent) => {
        const maxX = Math.max(8, workspace.clientWidth - width - 8);
        const maxY = Math.max(8, workspace.clientHeight - height - 8);
        last = {
          x: Math.max(8, Math.min(maxX, start.left + next.clientX - start.x)),
          y: Math.max(8, Math.min(maxY, start.top + next.clientY - start.y)),
        };
        onUpdatePanel(last);
      };
      const onUp = () => {
        document.removeEventListener("pointermove", onMove);
        document.removeEventListener("pointerup", onUp);
        onUpdatePanel(last);
      };
      document.addEventListener("pointermove", onMove);
      document.addEventListener("pointerup", onUp);
    },
    [height, onActivate, onUpdatePanel, panel.x, panel.y, width, workspaceRef],
  );

  const startResize = useCallback(
    (event: ReactPointerEvent<HTMLButtonElement>) => {
      if (minimized) return;
      const workspace = workspaceRef.current;
      if (!workspace) return;
      event.preventDefault();
      event.stopPropagation();
      onActivate();
      const start = { x: event.clientX, y: event.clientY, width: panel.width, height: panel.height };
      let last = { width: panel.width, height: panel.height };
      const onMove = (next: PointerEvent) => {
        const availableWidth = Math.max(260, workspace.clientWidth - panel.x - 8);
        const availableHeight = Math.max(320, workspace.clientHeight - panel.y - 8);
        last = {
          width: Math.max(260, Math.min(availableWidth, start.width + next.clientX - start.x)),
          height: Math.max(320, Math.min(availableHeight, start.height + next.clientY - start.y)),
        };
        onUpdatePanel(last);
      };
      const onUp = () => {
        document.removeEventListener("pointermove", onMove);
        document.removeEventListener("pointerup", onUp);
        onUpdatePanel(last);
      };
      document.addEventListener("pointermove", onMove);
      document.addEventListener("pointerup", onUp);
    },
    [minimized, onActivate, onUpdatePanel, panel.height, panel.width, panel.x, panel.y, workspaceRef],
  );

  return (
    <div
      data-result-panel-id={card.id}
      className={`match-result-panel match-result-panel--floating match-result-panel--lite${minimized ? " match-result-panel--mini" : ""}${linked ? " is-linked" : ""}`}
      style={{ left: panel.x, top: panel.y, width, height }}
      onPointerDownCapture={onActivate}
    >
      {minimized ? (
        <div className="match-result-panel__mini" onPointerDown={startDrag}>
          <span className="match-result-panel__mini-grip" aria-hidden="true">
            <GripHorizontal />
          </span>
          <span className="match-result-panel__score-chip">{result.score}</span>
          <div className="match-result-panel__identity">
            <h2>{card.name || "匿名候选人"}</h2>
            <small>{result.level} · 拖动可移动</small>
          </div>
          <button
            type="button"
            className="match-result-panel__min-btn"
            onClick={() => {
              onActivate();
              onUpdatePanel({ minimized: false });
            }}
            aria-label="展开结果框"
            title="展开"
          >
            <Maximize2 />
          </button>
          <button
            type="button"
            className="match-result-panel__close"
            onClick={() => {
              onActivate();
              onClose();
            }}
            aria-label="删除评估结果框"
            title="删除评估结果框"
          >
            <X />
          </button>
        </div>
      ) : (
        <>
          <div className="match-result-panel__header" onPointerDown={startDrag}>
            <div className="match-result-panel__title">
              <span className="match-result-panel__score-chip">{result.score}</span>
              <div className="match-result-panel__identity">
                <h2>{card.name || "匿名候选人"}</h2>
                <small>
                  {result.level} · {card.targetJobTitle || "目标岗位"}
                </small>
              </div>
            </div>
            <div className="match-result-panel__window-actions">
              <button
                className="match-result-panel__min-btn"
                onClick={() => {
                  onActivate();
                  onUpdatePanel({ minimized: true });
                }}
                aria-label="缩小结果框"
                title="缩小结果框"
              >
                <Minimize2 />
              </button>
              <button
                type="button"
                className="match-result-panel__close"
                onClick={() => {
                  onActivate();
                  onClose();
                }}
                aria-label="删除评估结果框"
                title="删除评估结果框"
              >
                <X />
              </button>
            </div>
          </div>
          <div className="match-result-panel__body">
            <div className="match-result-panel__score">
              <div className="match-result-panel__score-block">
                <div className="score-ring score-ring--compact" style={{ "--score": `${result.score * 3.6}deg` } as CSSProperties}>
                  <div>
                    <span>{result.score}</span>
                    <small>{result.level}</small>
                  </div>
                </div>
                <div className="match-result-panel__metrics">
                  <p className="match-result-panel__score-meaning">
                    {result.matching?.scoreMeaning || "当前规则配置下的岗位覆盖分，不代表录用概率。"}
                  </p>
                  {result.matching && typeof result.matching.requiredScore === "number" ? (
                    <p className="match-result-panel__score-meaning">
                      必备项 {result.matching.requiredScore} 分 · 加分项 {result.matching.preferredBonus || 0} 分
                    </p>
                  ) : null}
                  <MatchMetricBar
                    label="行业相关性"
                    value={result.industry}
                    tone={result.industry >= 85 ? "mint" : result.industry >= 70 ? "cyan" : "purple"}
                  />
                  <MatchMetricBar
                    label="职级对标"
                    value={result.title}
                    tone={result.title >= 85 ? "mint" : result.title >= 70 ? "cyan" : "purple"}
                  />
                </div>
              </div>
              <div className="match-result-panel__radar">
                <h3>能力项匹配度</h3>
                <p className="match-result-panel__score-meaning">五轴共用 0–100 标度，按岗位能力覆盖映射</p>
                <Radar values={radarValues} />
              </div>
            </div>
            <div className="match-result-panel__details">
              <section>
                <h3>技能缺口</h3>
                {result.matching && !result.matching.configurationValid ? (
                  <p className="match-result-panel__config-error">{result.matching.configurationError}</p>
                ) : null}
                <div className="match-result-panel__tags">
                  {result.gaps.map((g) => {
                    const detail=result.matching?.missingSkills.find(item=>item.skill===g);
                    return <span key={g} className="match-result-panel__tag gap" title={detail?`${detail.dimension} · 权重 ${detail.weight} · 来源：${detail.requirementEvidence.sourceJobTitle} / ${detail.requirementEvidence.sourceRequirement}`:undefined}>
                      {g}
                    </span>;
                  })}
                </div>
              </section>
              <section>
                <h3>命中技能与证据</h3>
                {(result.matching?.matchedSkills || []).map((item) => (
                  <p key={item.skill} className="match-result-panel__highlight match-result-panel__evidence">
                    <Check />
                    <span>
                      <b>{item.kind === "preferred" ? `加分项 · ${item.skill}` : `必备项 · ${item.skill}`}</b>
                      <small>{item.evidence.field} · 第 {item.evidence.line} 行：{item.evidence.snippet}</small>
                      <em>{item.requirementEvidence.sourceJobTitle} · {item.requirementEvidence.relationLabel || `岗位需要技能（${item.requirementEvidence.relation}）`} · {item.requirementEvidence.sourceRequirement}</em>
                    </span>
                  </p>
                ))}
                {!result.matching?.matchedSkills.length ? result.strengths.map((s) => (
                  <p key={s} className="match-result-panel__highlight"><Check /><span>{s}</span></p>
                )) : null}
              </section>
              <section className="match-result-panel__advice">
                <h3>评估建议</h3>
                <p>{result.recommendation || adviceForLevel(result.level)}</p>
              </section>
            </div>
            <CompanyAgentPanel
              candidateName={card.name || "匿名候选人"}
              resumeText={card.resumeText || ""}
              jobId={jobId}
              jobTitle={jobTitle}
              localScore={result.score}
              localDimensions={{
                技术能力: groupedRadar?.technical ?? result.radar[0],
                项目经验: groupedRadar?.experience ?? result.radar[1],
                团队协作: groupedRadar?.collaboration ?? result.radar[2],
                教育背景: groupedRadar?.education ?? result.radar[3],
                软技能: groupedRadar?.softSkills ?? result.radar[4],
              }}
            />
            <button
              className="match-result-panel__graph"
              onClick={() => onOpenGraph(card.name.trim() || "匿名候选人")}
            >
              <UserRound /> 查看人才能力图谱 <ArrowUpRight />
            </button>
          </div>
          <button
            type="button"
            className="match-result-panel__resize-handle"
            onPointerDown={startResize}
            aria-label="拖动调整结果框大小"
            title="拖动调整结果框大小"
          />
        </>
      )}
    </div>
  );
}
