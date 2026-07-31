import { useEffect, useMemo, useState } from "react";
import {
  ArrowRight,
  BookOpenCheck,
  CalendarClock,
  Check,
  ChevronDown,
  Circle,
  ClipboardCheck,
  Clock3,
  Plus,
  RefreshCw,
  Sparkles,
  Target,
  UserRoundCheck,
  X,
} from "lucide-react";
import { authFetch } from "../auth";
import { CandidateAvatar } from "../components/common/CandidateAvatar";
import "../development-plans.css";

type Candidate = {
  id: string;
  name: string;
  stage?: string;
  education?: string;
  experienceYears?: number;
  skills?: string[];
  avatar?: string;
};

type PlanTask = {
  id: string;
  phase: string;
  title: string;
  description: string;
  metric: string;
  owner: string;
  dueDay: number;
  status: "pending" | "in_progress" | "completed";
  completedAt?: string | null;
};

type DevelopmentPlan = {
  id: string;
  candidateId: string;
  candidateName: string;
  targetJob: string;
  baselineScore: number;
  targetScore: number;
  skillGaps: string[];
  owner: string;
  mentor?: string;
  status: "draft" | "active" | "paused" | "completed";
  durationDays: number;
  startDate: string;
  reviewDate: string;
  summary: string;
  tasks: PlanTask[];
  progress: number;
  updatedAt: string;
  candidate?: (Candidate & { avatar?: string }) | null;
};

const statusLabels: Record<DevelopmentPlan["status"], string> = {
  draft: "草稿",
  active: "培养中",
  paused: "已暂停",
  completed: "已完成",
};

async function requestJson(url: string, init?: RequestInit) {
  const response = await authFetch(url, init);
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || data.detail || "请求失败");
  return data;
}

export default function DevelopmentPlans() {
  const [plans, setPlans] = useState<DevelopmentPlan[]>([]);
  const [candidates, setCandidates] = useState<Candidate[]>([]);
  const [selectedId, setSelectedId] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [createOpen, setCreateOpen] = useState(false);
  const [candidateId, setCandidateId] = useState("");
  const [targetJob, setTargetJob] = useState("");
  const [owner, setOwner] = useState("HR 负责人");
  const [mentor, setMentor] = useState("");
  const [durationDays, setDurationDays] = useState(90);
  const [updatedAt, setUpdatedAt] = useState("");

  const selected = plans.find((plan) => plan.id === selectedId) || plans[0] || null;
  const activeCount = plans.filter((plan) => plan.status === "active").length;
  const reviewSoon = plans.filter((plan) => {
    const days = (new Date(plan.reviewDate).getTime() - Date.now()) / 86400000;
    return plan.status !== "completed" && days >= 0 && days <= 14;
  }).length;
  const averageProgress = plans.length
    ? Math.round(plans.reduce((sum, plan) => sum + plan.progress, 0) / plans.length)
    : 0;

  const availableCandidates = useMemo(
    () => candidates.filter((candidate) => !plans.some((plan) => plan.candidateId === candidate.id && plan.status !== "completed")),
    [candidates, plans],
  );

  const avatarFor = (plan: DevelopmentPlan) =>
    plan.candidate?.avatar || candidates.find((row) => row.id === plan.candidateId)?.avatar;

  const load = async () => {
    setLoading(true);
    setError("");
    try {
      const [planData, stateData] = await Promise.all([
        requestJson("/api/hr/development-plans"),
        requestJson("/api/hr/state"),
      ]);
      const rows = (planData.items || []) as DevelopmentPlan[];
      setPlans(rows);
      const candidateRows = (stateData.candidates || []) as Candidate[];
      setCandidates(candidateRows);
      setUpdatedAt(new Date().toLocaleString("zh-CN", { hour12: false }));
      setSelectedId((current) => rows.some((plan) => plan.id === current) ? current : rows[0]?.id || "");
      const requestedCandidateId = sessionStorage.getItem("talentmatch-development-candidate-id");
      if (requestedCandidateId && candidateRows.some((candidate) => candidate.id === requestedCandidateId)) {
        setCandidateId(requestedCandidateId);
        setTargetJob(sessionStorage.getItem("talentmatch-development-job-title") || "");
        setCreateOpen(true);
        sessionStorage.removeItem("talentmatch-development-candidate-id");
        sessionStorage.removeItem("talentmatch-development-job-title");
      }
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "无法读取培养方案");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const createPlan = async () => {
    if (!candidateId) {
      setError("请先选择人才");
      return;
    }
    setSaving(true);
    setError("");
    try {
      const plan = await requestJson("/api/hr/development-plans", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ candidateId, targetJob, owner, mentor, durationDays }),
      }) as DevelopmentPlan;
      setPlans((rows) => [plan, ...rows]);
      setSelectedId(plan.id);
      setCreateOpen(false);
      setCandidateId("");
      setTargetJob("");
      setMentor("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "创建培养方案失败");
    } finally {
      setSaving(false);
    }
  };

  const updatePlan = async (planId: string, body: Record<string, unknown>) => {
    setSaving(true);
    setError("");
    try {
      const updated = await requestJson(`/api/hr/development-plans/${planId}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      }) as DevelopmentPlan;
      setPlans((rows) => rows.map((plan) => plan.id === planId ? { ...plan, ...updated } : plan));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "更新培养方案失败");
    } finally {
      setSaving(false);
    }
  };

  const advanceTask = (task: PlanTask) => {
    if (!selected) return;
    const nextStatus = task.status === "pending" ? "in_progress" : task.status === "in_progress" ? "completed" : "pending";
    updatePlan(selected.id, { tasks: [{ id: task.id, status: nextStatus }] });
  };

  return (
    <main className="development-page">
      <header className="development-hero">
        <div>
          <span className="development-eyebrow">TALENT DEVELOPMENT</span>
          <h1>把人才差距，转化为可执行的培养计划</h1>
          <p>从人岗评估和面试证据出发，由 HR 设定阶段目标、负责人和复评节点。</p>
        </div>
        <div className="development-actions">
          {updatedAt && (
            <span className="development-updated">
              <Clock3 size={15} />
              更新时间：{updatedAt}
            </span>
          )}
          <button className="development-refresh" onClick={load} disabled={loading} aria-label="刷新培养方案">
            <RefreshCw className={loading ? "spin" : ""} size={17} />
            刷新
          </button>
          <button className="development-create" onClick={() => setCreateOpen(true)}>
            <Plus size={18} />
            新建培养方案
          </button>
        </div>
      </header>

      {error && (
        <div className="development-error" role="alert">
          <span>{error}</span>
          <button onClick={() => setError("")} aria-label="关闭提示"><X size={16} /></button>
        </div>
      )}

      <section className="development-metrics" aria-label="培养计划概览">
        <article>
          <span className="metric-icon violet"><UserRoundCheck /></span>
          <div><small>培养中人才</small><strong>{activeCount}</strong><p>当前正在执行的方案</p></div>
        </article>
        <article>
          <span className="metric-icon cyan"><CalendarClock /></span>
          <div><small>两周内复评</small><strong>{reviewSoon}</strong><p>需要 HR 提前准备证据</p></div>
        </article>
        <article>
          <span className="metric-icon green"><Target /></span>
          <div><small>平均完成度</small><strong>{averageProgress}<i>%</i></strong><p>全部培养任务的总体进度</p></div>
        </article>
      </section>

      {loading ? (
        <section className="development-empty"><RefreshCw className="spin" /><h2>正在读取培养方案</h2></section>
      ) : plans.length === 0 ? (
        <section className="development-empty">
          <span><BookOpenCheck /></span>
          <h2>还没有人才培养方案</h2>
          <p>从候选人库选择一位有潜力的人才，系统会结合最近一次人岗评估生成 30/60/90 天计划。</p>
          <button onClick={() => setCreateOpen(true)}><Plus size={18} />创建第一份方案</button>
        </section>
      ) : (
        <section className="development-workspace">
          <aside className="development-plan-list" aria-label="培养方案列表">
            <div className="plan-list-heading">
              <div><span>人才方案</span><strong>{plans.length}</strong></div>
              <small>按最近更新排序</small>
            </div>
            <div className="plan-list-scroll">
              {plans.map((plan) => (
                <button
                  key={plan.id}
                  type="button"
                  className={plan.id === selected?.id ? "active" : ""}
                  onClick={() => setSelectedId(plan.id)}
                >
                  <CandidateAvatar className="plan-avatar" name={plan.candidateName} avatar={avatarFor(plan)} />
                  <span className="plan-list-copy">
                    <strong>{plan.candidateName}</strong>
                    <small>{plan.targetJob}</small>
                    <span className="plan-mini-progress"><i style={{ width: `${plan.progress}%` }} /></span>
                  </span>
                  <span className={`plan-status ${plan.status}`}>{statusLabels[plan.status]}</span>
                </button>
              ))}
            </div>
          </aside>

          {selected && (
            <div className="development-detail">
              <header className="development-detail-head">
                <div className="detail-person">
                  <CandidateAvatar className="detail-avatar" name={selected.candidateName} avatar={avatarFor(selected)} />
                  <div>
                    <small>培养对象</small>
                    <h2>{selected.candidateName}</h2>
                    <p>{selected.candidate?.education || "学历待补充"} · {selected.candidate?.experienceYears || 0} 年经验</p>
                  </div>
                </div>
                <label>
                  <span>方案状态</span>
                  <select value={selected.status} onChange={(event) => updatePlan(selected.id, { status: event.target.value })} disabled={saving}>
                    <option value="draft">草稿</option>
                    <option value="active">培养中</option>
                    <option value="paused">暂停</option>
                    <option value="completed">已完成</option>
                  </select>
                  <ChevronDown size={15} />
                </label>
              </header>

              <section className="development-goal">
                <div>
                  <span className="goal-icon"><Target /></span>
                  <div><small>目标岗位</small><h3>{selected.targetJob}</h3><p>{selected.summary}</p></div>
                </div>
                <div className="score-journey" aria-label={`匹配度从 ${selected.baselineScore} 提升到 ${selected.targetScore}`}>
                  <span><small>当前</small><strong>{selected.baselineScore || "—"}</strong></span>
                  <ArrowRight />
                  <span className="target"><small>目标</small><strong>{selected.targetScore}</strong></span>
                </div>
              </section>

              <section className="development-gaps">
                <div className="section-title"><div><Sparkles /><span><strong>重点能力差距</strong><small>来自最近一次评估，可作为复评证据标准</small></span></div></div>
                <div>{selected.skillGaps.map((gap) => <span key={gap}>{gap}</span>)}</div>
              </section>

              <section className="development-timeline">
                <div className="section-title">
                  <div><ClipboardCheck /><span><strong>阶段任务</strong><small>点击任务状态可依次切换“待开始—进行中—已完成”</small></span></div>
                  <b>{selected.progress}%</b>
                </div>
                <div className="timeline-progress"><i style={{ width: `${selected.progress}%` }} /></div>
                <div className="timeline-list">
                  {selected.tasks.map((task) => (
                    <article key={task.id} className={task.status}>
                      <button onClick={() => advanceTask(task)} disabled={saving} aria-label={`更新任务状态：${task.title}`}>
                        {task.status === "completed" ? <Check /> : task.status === "in_progress" ? <Circle fill="currentColor" /> : <Circle />}
                      </button>
                      <div className="timeline-copy">
                        <header><span>{task.phase}</span><strong>{task.title}</strong></header>
                        <p>{task.description}</p>
                        <footer><span>验收标准：{task.metric}</span><span>负责人：{task.owner}</span></footer>
                      </div>
                    </article>
                  ))}
                </div>
              </section>

              <footer className="development-review">
                <span><CalendarClock /><div><small>阶段复评</small><strong>{selected.reviewDate}</strong></div></span>
                <span><UserRoundCheck /><div><small>方案负责人</small><strong>{selected.owner}</strong></div></span>
                <span><BookOpenCheck /><div><small>培养周期</small><strong>{selected.durationDays} 天</strong></div></span>
              </footer>
            </div>
          )}
        </section>
      )}

      {createOpen && (
        <div className="development-modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) setCreateOpen(false); }}>
          <section className="development-modal" role="dialog" aria-modal="true" aria-labelledby="development-modal-title">
            <header>
              <div><span>NEW DEVELOPMENT PLAN</span><h2 id="development-modal-title">创建人才培养方案</h2></div>
              <button onClick={() => setCreateOpen(false)} aria-label="关闭"><X /></button>
            </header>
            <p>系统会读取该人才最近一次评估的岗位、分数和能力差距，生成阶段任务。</p>
            <label>
              <span>培养对象</span>
              <select value={candidateId} onChange={(event) => setCandidateId(event.target.value)}>
                <option value="">请选择人才</option>
                {availableCandidates.map((candidate) => (
                  <option key={candidate.id} value={candidate.id}>{candidate.name} · {candidate.stage || "待评估"}</option>
                ))}
              </select>
            </label>
            <label>
              <span>目标岗位</span>
              <input value={targetJob} onChange={(event) => setTargetJob(event.target.value)} placeholder="留空则使用最近一次评估岗位" />
            </label>
            <div className="development-form-grid">
              <label><span>HR 负责人</span><input value={owner} onChange={(event) => setOwner(event.target.value)} /></label>
              <label><span>业务导师</span><input value={mentor} onChange={(event) => setMentor(event.target.value)} placeholder="选填" /></label>
            </div>
            <label>
              <span>培养周期</span>
              <div className="duration-options">
                {[30, 60, 90, 120].map((days) => (
                  <button type="button" className={durationDays === days ? "active" : ""} onClick={() => setDurationDays(days)} key={days}>{days} 天</button>
                ))}
              </div>
            </label>
            <footer>
              <button className="secondary" onClick={() => setCreateOpen(false)}>取消</button>
              <button className="primary" onClick={createPlan} disabled={saving || !candidateId}>
                {saving ? <RefreshCw className="spin" /> : <Sparkles />}
                生成培养方案
              </button>
            </footer>
          </section>
        </div>
      )}
    </main>
  );
}
