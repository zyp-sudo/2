import { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  Bot,
  Check,
  Clock,
  Loader2,
  RefreshCw,
  Sparkles,
  XCircle,
} from "lucide-react";
import type { CompanyAgentHealth, CompanyAgentResult } from "../../types";
import {
  evaluateWithAgent,
  fetchAgentHealth,
  type EvaluateResult,
  type HealthCheckResult,
} from "../../utils/companyAgent";

/* ── Props ─────────────────────────────────────────────────────────── */

interface Props {
  candidateName: string;
  resumeText: string;
  jobId: string;
  jobTitle: string;
  jobDescription?: string;
  requiredSkills?: string[];
  localScore: number;
  localDimensions?: Record<string, number>;
}

/* ── Panel state machine ──────────────────────────────────────────────
 *
 *  checking    — health request is in-flight (not yet resolved)
 *  disabled    — health returned; enabled=false or configured=false
 *  unavailable — health request failed (network, non-JSON, HTML, etc.)
 *  ready       — enabled=true, configured=true, ready to evaluate
 *  loading     — evaluating
 *  success     — agent returned a valid score
 *  failed      — agent call returned failed / validation error
 * ──────────────────────────────────────────────────────────────────── */

type PanelState =
  | "checking"
  | "disabled"
  | "unavailable"
  | "ready"
  | "loading"
  | "success"
  | "failed";

/* ── Component ──────────────────────────────────────────────────────── */

export default function CompanyAgentPanel({
  candidateName,
  resumeText,
  jobId,
  jobTitle,
  jobDescription,
  requiredSkills,
  localScore,
  localDimensions,
}: Props) {
  const [state, setState] = useState<PanelState>("checking");
  const [health, setHealth] = useState<CompanyAgentHealth | null>(null);
  const [result, setResult] = useState<CompanyAgentResult | null>(null);
  const [errorMsg, setErrorMsg] = useState("");
  const lastEvalKeyRef = useRef<string>("");
  const evalSeqRef = useRef<number>(0);

  // ── health check on mount ──────────────────────────────────────────

  useEffect(() => {
    let cancelled = false;
    setState("checking");

    fetchAgentHealth().then((h: HealthCheckResult) => {
      if (cancelled) return;
      // #region agent log
      fetch("http://127.0.0.1:7548/ingest/0f81154d-2635-4ba1-9239-2cb0d67fe146",{method:"POST",headers:{"Content-Type":"application/json","X-Debug-Session-Id":"ac4de3"},body:JSON.stringify({sessionId:"ac4de3",runId:"post-fix",hypothesisId:"A4",location:"CompanyAgentPanel.tsx:healthEffect",message:"health result received",data:{state:h.state,reason:h.state==="unavailable"?h.reason:"",enabled:h.state==="ok"?h.health.enabled:null,configured:h.state==="ok"?h.health.configured:null,status:h.state==="ok"?h.health.status:""},timestamp:Date.now()})}).catch(()=>{});
      // #endregion

      if (h.state === "unavailable") {
        setState("unavailable");
        setHealth(null);
        setErrorMsg(h.reason);
        return;
      }

      // h.state === "ok"
      setHealth(h.health);
      if (!h.health.enabled || !h.health.configured) {
        setState("disabled");
      } else {
        setState("ready");
      }
    });

    return () => {
      cancelled = true;
    };
  }, [candidateName, jobId, jobTitle]);

  // ── evaluate ───────────────────────────────────────────────────────

  const evaluate = useCallback(async () => {
    if (!resumeText || resumeText.trim().length < 30) return;
    const evalKey = `${candidateName}::${jobId}::${jobTitle}::${resumeText.trim().slice(0, 80)}`;
    if (lastEvalKeyRef.current === evalKey && state === "loading") return;
    lastEvalKeyRef.current = evalKey;
    const seq = ++evalSeqRef.current;
    const t0 = Date.now();
    console.log("[CompanyAgentPanel] evaluate start", {
      seq,
      candidateName,
      jobId,
      jobTitle,
      localScore,
      resumeLen: resumeText.length,
    });
    setState("loading");
    setErrorMsg("");
    setResult(null);

    const res: EvaluateResult = await evaluateWithAgent({
      candidateName,
      resumeText,
      jobId,
      jobTitle,
      jobDescription,
      requiredSkills,
      localScore,
      localDimensions,
    });

    if (res.status === "disabled") {
      setState("disabled");
      return;
    }

    if (res.status === "failed") {
      setState("failed");
      setErrorMsg(res.summary);
      return;
    }

    // res.status === "success"
    setResult(res.data);
    setState("success");
    console.log("[CompanyAgentPanel] evaluate end", {
      seq,
      status: res.status,
      durationMs: Date.now() - t0,
    });
  }, [
    candidateName,
    resumeText,
    jobId,
    jobTitle,
    jobDescription,
    requiredSkills,
    localScore,
    localDimensions,
    state,
  ]);

  // ── auto-evaluate when ready ────────────────────────────────────────

  useEffect(() => {
    // #region agent log
    fetch("http://127.0.0.1:7548/ingest/0f81154d-2635-4ba1-9239-2cb0d67fe146",{method:"POST",headers:{"Content-Type":"application/json","X-Debug-Session-Id":"ac4de3"},body:JSON.stringify({sessionId:"ac4de3",runId:"post-fix",hypothesisId:"A4",location:"CompanyAgentPanel.tsx:renderStateEffect",message:"panel state updated",data:{state,resumeLen:resumeText?.trim().length||0,jobId,jobTitle,hasResult:Boolean(result)},timestamp:Date.now()})}).catch(()=>{});
    // #endregion
    if (state === "ready" && resumeText && resumeText.trim().length >= 30) {
      console.log("[CompanyAgentPanel] auto-evaluate trigger", {
        state,
        candidateName,
        jobId,
        jobTitle,
        resumeLen: resumeText.length,
      });
      evaluate();
    }
  }, [state, resumeText, jobId, jobTitle]);

  /* ═══════════════════════════════════════════════════════════════════
     RENDER: checking
     ═══════════════════════════════════════════════════════════════════ */

  if (state === "checking") {
    return null;
  }

  /* ═══════════════════════════════════════════════════════════════════
     RENDER: disabled (configured=false or enabled=false)
     ═══════════════════════════════════════════════════════════════════ */

  if (state === "disabled") {
    return null;
  }

  /* ═══════════════════════════════════════════════════════════════════
     RENDER: unavailable (health check failed — network, HTML, etc.)
     ═══════════════════════════════════════════════════════════════════ */

  if (state === "unavailable") {
    return null;
  }

  /* ═══════════════════════════════════════════════════════════════════
     RENDER: loading
     ═══════════════════════════════════════════════════════════════════ */

  if (state === "loading") {
    return (
      <div className="company-agent-panel company-agent-panel--loading">
        <div className="company-agent-panel__head">
          <Sparkles className="company-agent-panel__icon" />
          <span>智能体增强评分</span>
          <span className="company-agent-badge company-agent-badge--active">
            <Loader2 className="spin-icon" />
            正在评分
          </span>
        </div>
        <div className="company-agent-row">
          <span className="company-agent-row__label">本地评分</span>
          <span className="company-agent-row__value">{localScore} 分</span>
        </div>
        <div className="company-agent-row">
          <span className="company-agent-row__label">智能体评分</span>
          <span className="company-agent-row__value--muted">
            <Loader2 className="spin-icon" style={{ width: 13 }} /> 评估中…
          </span>
        </div>
        <div className="company-agent-loading-bar">
          <div className="company-agent-loading-bar__track" />
        </div>
      </div>
    );
  }

  /* ═══════════════════════════════════════════════════════════════════
     RENDER: failed
     ═══════════════════════════════════════════════════════════════════ */

  if (state === "failed") {
    return null;
  }

  /* ═══════════════════════════════════════════════════════════════════
     RENDER: success
     ═══════════════════════════════════════════════════════════════════ */

  if (state === "success" && result) {
    return (
      <div className="company-agent-panel company-agent-panel--success">
        <div className="company-agent-panel__head">
          <Sparkles className="company-agent-panel__icon" />
          <span>智能体增强评分</span>
          <span className="company-agent-badge company-agent-badge--success">
            <Bot />
            公司智能体评分
          </span>
        </div>

        <div className="company-agent-score-grid">
          <div className="company-agent-score-card company-agent-score-card--local">
            <div className="company-agent-score-card__label">本地规则评分</div>
            <div className="company-agent-score-card__value">{localScore}</div>
            <div className="company-agent-score-card__unit">分</div>
          </div>
          <div className="company-agent-score-card company-agent-score-card--agent">
            <div className="company-agent-score-card__label">
              <Sparkles /> 智能体评分
            </div>
            <div className="company-agent-score-card__value">
              {result.agent_score ?? "—"}
            </div>
            <div className="company-agent-score-card__unit">分</div>
          </div>
        </div>

        {result.recommendation && (
          <div className="company-agent-recommendation">
            <div className="company-agent-recommendation__label">推荐结论</div>
            <div className="company-agent-recommendation__text">
              {result.recommendation}
            </div>
          </div>
        )}

        {result.summary && (
          <div className="company-agent-summary">
            <div className="company-agent-summary__label">评估摘要</div>
            <p>{result.summary}</p>
          </div>
        )}

        {result.strengths.length > 0 && (
          <div className="company-agent-list-section">
            <div className="company-agent-list-section__label">核心优势</div>
            <ul>
              {result.strengths.map((s, i) => (
                <li key={i}>
                  <Check /> {s}
                </li>
              ))}
            </ul>
          </div>
        )}

        {(result.risks.length > 0 || result.skill_gaps.length > 0) && (
          <div className="company-agent-list-section">
            <div className="company-agent-list-section__label">
              风险与能力缺口
            </div>
            {result.risks.length > 0 && (
              <ul className="company-agent-list--risks">
                {result.risks.map((r, i) => (
                  <li key={i}>
                    <AlertTriangle /> {r}
                  </li>
                ))}
              </ul>
            )}
            {result.skill_gaps.length > 0 && (
              <div className="company-agent-tags">
                {result.skill_gaps.map((g) => (
                  <span key={g} className="company-agent-tag company-agent-tag--gap">
                    {g}
                  </span>
                ))}
              </div>
            )}
          </div>
        )}

        {result.evidence.length > 0 && (
          <div className="company-agent-list-section">
            <div className="company-agent-list-section__label">评分依据</div>
            <ul className="company-agent-list--evidence">
              {result.evidence.map((e, i) => (
                <li key={i}>
                  <span className="company-agent-evidence-type">{e.type}</span>
                  <span>{e.description}</span>
                </li>
              ))}
            </ul>
          </div>
        )}

        <div className="company-agent-meta">
          <span>
            <Clock /> {result.latency_ms}ms
          </span>
          {result.model && <span>模型：{result.model}</span>}
          <span className="company-agent-badge company-agent-badge--agent">
            公司智能体评分
          </span>
        </div>
      </div>
    );
  }

  /* ═══════════════════════════════════════════════════════════════════
     RENDER: ready (shouldn't happen long — auto-evaluates)
     ═══════════════════════════════════════════════════════════════════ */

  return (
    null
  );
}
