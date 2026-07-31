import { useEffect, useMemo, useRef, useState } from "react";
import type { Interview } from "../../types/interview";
import { CandidateAvatar } from "../common/CandidateAvatar";
import {
  AlertCircle,
  ArrowUpRight,
  BarChart3,
  BriefcaseBusiness,
  CalendarClock,
  CheckCircle2,
  ChevronRight,
  CircleUserRound,
  Clock3,
  FileCheck2,
  FileText,
  Heart,
  ListChecks,
  Plus,
  RefreshCw,
  Route,
  Sparkles,
  Star,
  UserRoundCheck,
} from "lucide-react";

type WorkbenchTab = "todo" | "today" | "feedback";
type RelatedDestination = "candidate" | "job" | "matching" | "assessment" | "capability" | "development";

interface AssessmentSummary {
  id: string;
  candidateId?: string;
  candidateName?: string;
  jobTitle?: string;
  score: number;
  skillGaps?: string[];
}

interface Props {
  interviews: Interview[];
  candidateAvatars: Record<string, string | undefined>;
  favorites: string[];
  assessments: AssessmentSummary[];
  selected: Interview | null;
  loading: boolean;
  scope: "mine" | "all";
  onScopeChange: (scope: "mine" | "all") => void;
  onSelect: (interview: Interview) => void;
  onEdit: (interview: Interview) => void;
  onOpenBranch: (branch: "schedule" | "pipeline" | "records") => void;
  onOpenRelated: (destination: RelatedDestination, interview: Interview) => void;
  onOpenFavoriteList: () => void;
  onCreateInterview?: () => void;
  onRefresh?: () => void;
  onGoMatching?: () => void;
}

const palette = ["#075ECC", "#F79009", "#12A167", "#775CD8"];

const isUnassigned = (interview: Interview) =>
  !interview.recruiterOwner || interview.recruiterOwner === "待分配";

function issueFor(interview: Interview) {
  if (isUnassigned(interview)) {
    return { text: "待分配负责人", detail: "请选择招聘负责人", tone: "danger", urgent: true, action: "分配负责人" };
  }
  if (interview.status === "pending") {
    return { text: "确认面试时间", detail: "确认面试官可用时间", tone: "warning", urgent: true, action: "确认时间" };
  }
  if (interview.status === "completed" && !interview.internalNotes) {
    return { text: "收集面试反馈", detail: "面试结论尚未补全", tone: "warning", urgent: true, action: "收集反馈" };
  }
  if (interview.status === "scheduled" && new Date(interview.startsAt).getTime() < Date.now()) {
    return { text: "更新面试状态", detail: "计划时间已过", tone: "danger", urgent: true, action: "更新状态" };
  }
  if (interview.status === "scheduled") {
    return { text: "面试准备", detail: "检查材料与参会人", tone: "info", urgent: false, action: "查看准备" };
  }
  if (interview.status === "in_progress") {
    return { text: "记录面试结论", detail: "面试正在进行", tone: "info", urgent: false, action: "记录结论" };
  }
  if (interview.status === "completed") {
    return { text: "进入招聘决策", detail: "面试反馈已完成", tone: "success", urgent: false, action: "查看结论" };
  }
  return { text: "面试已取消", detail: "无需继续推进", tone: "muted", urgent: false, action: "查看记录" };
}

function formatDeadline(iso: string) {
  const value = new Date(iso);
  if (Number.isNaN(value.getTime())) return "时间待定";
  const today = new Date();
  const sameDay = value.toDateString() === today.toDateString();
  if (sameDay) {
    return `今天 ${value.toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit", hour12: false })}`;
  }
  const tomorrow = new Date(today);
  tomorrow.setDate(today.getDate() + 1);
  if (value.toDateString() === tomorrow.toDateString()) {
    return `明天 ${value.toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit", hour12: false })}`;
  }
  return value.toLocaleString("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
}

function formatFullTime(iso: string) {
  const value = new Date(iso);
  if (Number.isNaN(value.getTime())) return "时间待定";
  return value.toLocaleString("zh-CN", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    weekday: "short",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
}

function durationMinutes(interview: Interview) {
  const duration = Math.round(
    (new Date(interview.endsAt).getTime() - new Date(interview.startsAt).getTime()) / 60000,
  );
  return Number.isFinite(duration) && duration >= 15 && duration <= 480 ? duration : 60;
}

function InterviewAvatar({ name, avatar, small = false }: { name: string; avatar?: string; small?: boolean }) {
  return <CandidateAvatar className={`iv-person-avatar${small ? " small" : ""}`} name={name} avatar={avatar}/>;
}

function DonutChart({ values, labels }: { values: number[]; labels: string[] }) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const total = values.reduce((sum, value) => sum + value, 0);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const draw = () => {
      const rect = canvas.getBoundingClientRect();
      const ratio = window.devicePixelRatio || 1;
      canvas.width = Math.max(1, Math.round(rect.width * ratio));
      canvas.height = Math.max(1, Math.round(rect.height * ratio));
      const context = canvas.getContext("2d");
      if (!context) return;
      context.setTransform(ratio, 0, 0, ratio, 0, 0);
      context.clearRect(0, 0, rect.width, rect.height);
      const centerX = rect.width / 2;
      const centerY = rect.height / 2;
      const radius = Math.max(34, Math.min(rect.width, rect.height) * 0.34);
      const lineWidth = Math.max(14, radius * 0.32);
      context.lineWidth = lineWidth;
      context.lineCap = "butt";
      if (!total) {
        context.beginPath();
        context.strokeStyle = "#E8EEF6";
        context.arc(centerX, centerY, radius, 0, Math.PI * 2);
        context.stroke();
      } else {
        let start = -Math.PI / 2;
        values.forEach((value, index) => {
          if (!value) return;
          const portion = value / total;
          const end = start + portion * Math.PI * 2;
          context.beginPath();
          context.strokeStyle = palette[index];
          context.arc(centerX, centerY, radius, start, end);
          context.stroke();
          start = end;
        });
      }
      context.fillStyle = "#102A4C";
      context.textAlign = "center";
      context.textBaseline = "middle";
      context.font = "700 27px 'Noto Sans SC', 'Microsoft YaHei', sans-serif";
      context.fillText(String(total), centerX, centerY - 5);
      context.fillStyle = "#667085";
      context.font = "500 11px 'Noto Sans SC', 'Microsoft YaHei', sans-serif";
      context.fillText("项", centerX, centerY + 20);
    };
    draw();
    const observer = new ResizeObserver(draw);
    observer.observe(canvas);
    return () => observer.disconnect();
  }, [total, values]);

  return (
    <div className="iv-donut-wrap">
      <canvas
        ref={canvasRef}
        className="iv-donut-canvas"
        role="img"
        aria-label={`待办构成共 ${total} 项；${labels.map((label, index) => `${label} ${values[index]} 项`).join("；")}`}
      />
    </div>
  );
}

function TrendChart({ values, labels }: { values: number[]; labels: string[] }) {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const draw = () => {
      const rect = canvas.getBoundingClientRect();
      const ratio = window.devicePixelRatio || 1;
      canvas.width = Math.max(1, Math.round(rect.width * ratio));
      canvas.height = Math.max(1, Math.round(rect.height * ratio));
      const context = canvas.getContext("2d");
      if (!context) return;
      context.setTransform(ratio, 0, 0, ratio, 0, 0);
      context.clearRect(0, 0, rect.width, rect.height);

      const padding = { top: 24, right: 12, bottom: 28, left: 24 };
      const chartWidth = Math.max(1, rect.width - padding.left - padding.right);
      const chartHeight = Math.max(1, rect.height - padding.top - padding.bottom);
      const maxValue = Math.max(1, ...values);

      context.strokeStyle = "#E8EEF6";
      context.lineWidth = 1;
      [0, 0.5, 1].forEach((part) => {
        const y = padding.top + chartHeight * part;
        context.beginPath();
        context.moveTo(padding.left, y);
        context.lineTo(padding.left + chartWidth, y);
        context.stroke();
      });

      const points = values.map((value, index) => ({
        x: padding.left + (chartWidth * index) / Math.max(1, values.length - 1),
        y: padding.top + chartHeight - (value / maxValue) * chartHeight,
      }));

      context.strokeStyle = "#075ECC";
      context.lineWidth = 2.5;
      context.beginPath();
      points.forEach((point, index) => {
        if (index === 0) context.moveTo(point.x, point.y);
        else context.lineTo(point.x, point.y);
      });
      context.stroke();

      points.forEach((point, index) => {
        context.beginPath();
        context.fillStyle = "#FFFFFF";
        context.strokeStyle = "#075ECC";
        context.lineWidth = 2;
        context.arc(point.x, point.y, 3.5, 0, Math.PI * 2);
        context.fill();
        context.stroke();
        context.fillStyle = "#526079";
        context.textAlign = "center";
        context.font = "600 10px 'Noto Sans SC', 'Microsoft YaHei', sans-serif";
        context.fillText(String(values[index]), point.x, Math.max(12, point.y - 10));
        context.fillStyle = "#7A8699";
        context.font = "500 9px 'Noto Sans SC', 'Microsoft YaHei', sans-serif";
        context.fillText(labels[index], point.x, rect.height - 8);
      });
    };
    draw();
    const observer = new ResizeObserver(draw);
    observer.observe(canvas);
    return () => observer.disconnect();
  }, [labels, values]);

  return (
    <canvas
      ref={canvasRef}
      className="iv-trend-canvas"
      role="img"
      aria-label={`近七日未完成事项：${labels.map((label, index) => `${label} ${values[index]} 项`).join("；")}`}
    />
  );
}

function interviewValue(interview: Interview, matchScore?: number) {
  const raw = (interview.customPriority || interview.priority || "").trim();
  const highByPriority = raw === "重要" || raw === "紧急" || raw === "高" || /高|优先|核心/.test(raw);
  const midByPriority = raw === "中" || raw === "关注";
  const highByScore = typeof matchScore === "number" && matchScore >= 85;
  const midByScore = typeof matchScore === "number" && matchScore >= 75;
  if (highByPriority || highByScore) {
    return {
      label: "高",
      tone: "success",
      title: highByScore ? `匹配度 ${matchScore}% · 值得优先面试` : "高价值候选人，建议优先安排面试",
    };
  }
  if (midByPriority || midByScore) {
    return {
      label: "中",
      tone: "warning",
      title: midByScore ? `匹配度 ${matchScore}% · 面试价值中等` : "面试价值中等",
    };
  }
  return { label: "常规", tone: "", title: "常规面试价值" };
}

function TaskRow({
  interview,
  avatar,
  matchScore,
  active,
  onSelect,
  onEdit,
  onOpenBranch,
  onOpenRelated,
}: {
  interview: Interview;
  avatar?: string;
  matchScore?: number;
  active: boolean;
  onSelect: () => void;
  onEdit: () => void;
  onOpenBranch: (branch: "records") => void;
  onOpenRelated: (destination: RelatedDestination, interview: Interview) => void;
}) {
  const issue = issueFor(interview);
  const value = interviewValue(interview, matchScore);
  return (
    <article className={`iv-task-row ${active ? "active" : ""}`}>
      <button className="iv-task-main" onClick={onSelect} aria-label={`查看 ${interview.candidateName} 的面试待办`}>
        <span className={`iv-task-priority ${value.tone}`} title={value.title}><AlertCircle />{value.label}</span>
        <span className="iv-task-person">
          <InterviewAvatar name={interview.candidateName} avatar={avatar}/>
          <span><strong>{interview.candidateName}</strong><small>{interview.jobTitle}</small></span>
        </span>
        <span className="iv-task-round">{interview.customRound || interview.round}</span>
        <span className={`iv-task-issue ${issue.tone}`}><strong>{issue.text}</strong><small>{issue.detail}</small></span>
        <time className={issue.urgent ? "urgent" : ""}>{formatDeadline(interview.startsAt)}</time>
        <span className="iv-task-action" onClick={(event) => { event.stopPropagation(); onEdit(); }}>{issue.action}<ChevronRight /></span>
      </button>
      <div className="iv-task-links" aria-label={`${interview.candidateName} 关联信息`}>
        <button onClick={() => onOpenRelated("candidate", interview)}><CircleUserRound />候选人档案</button>
        <button onClick={() => onOpenRelated("job", interview)}><BriefcaseBusiness />岗位详情</button>
        <button onClick={() => onOpenRelated("matching", interview)}><BarChart3 />人岗评估</button>
        <button onClick={() => onOpenBranch("records")}><FileText />面试记录</button>
      </div>
    </article>
  );
}

export default function InterviewWorkbench({
  interviews,
  candidateAvatars,
  favorites,
  assessments,
  selected,
  loading,
  scope,
  onScopeChange,
  onSelect,
  onEdit,
  onOpenBranch,
  onOpenRelated,
  onOpenFavoriteList,
  onCreateInterview,
  onRefresh,
  onGoMatching,
}: Props) {
  const [tab, setTab] = useState<WorkbenchTab>("todo");

  const unfinished = useMemo(
    () => interviews.filter((interview) => (
      interview.status !== "cancelled"
      && (interview.status !== "completed" || !interview.internalNotes)
    )),
    [interviews],
  );

  const todayInterviews = useMemo(() => {
    const today = new Date().toDateString();
    return interviews.filter((interview) => new Date(interview.startsAt).toDateString() === today);
  }, [interviews]);

  const feedbackInterviews = useMemo(
    () => interviews.filter((interview) => interview.status === "completed" && !interview.internalNotes),
    [interviews],
  );

  const todoComposition = useMemo(() => {
    const waitingSchedule = interviews.filter((interview) => interview.status === "pending").length;
    const waitingOwner = interviews.filter(isUnassigned).length;
    const waitingFeedback = feedbackInterviews.length;
    const waitingDecision = interviews.filter((interview) => interview.status === "in_progress").length;
    return {
      labels: ["待排期", "待分配负责人", "待收集反馈", "待决策"],
      values: [waitingSchedule, waitingOwner, waitingFeedback, waitingDecision],
    };
  }, [feedbackInterviews.length, interviews]);

  const trend = useMemo(() => {
    const now = new Date();
    const days = Array.from({ length: 7 }, (_, index) => {
      const day = new Date(now);
      day.setHours(23, 59, 59, 999);
      day.setDate(now.getDate() - (6 - index));
      return day;
    });
    return {
      labels: days.map((day) => day.toLocaleDateString("zh-CN", { month: "2-digit", day: "2-digit" })),
      values: days.map((day) => unfinished.filter((interview) => new Date(interview.createdAt).getTime() <= day.getTime()).length),
    };
  }, [unfinished]);

  const overdue = useMemo(
    () => unfinished.filter((interview) => new Date(interview.startsAt).getTime() < Date.now()).length,
    [unfinished],
  );

  const favoriteInterviews = useMemo(
    () => interviews
      .filter((interview) => favorites.includes(interview.candidateId))
      .sort((a, b) => new Date(a.startsAt).getTime() - new Date(b.startsAt).getTime())
      .slice(0, 3),
    [favorites, interviews],
  );

  const rows = tab === "today" ? todayInterviews : tab === "feedback" ? feedbackInterviews : unfinished;
  const current = selected && interviews.some((item) => item.id === selected.id)
    ? selected
    : rows[0] || interviews[0] || null;
  const currentIssue = current ? issueFor(current) : null;
  const currentAssessment = current
    ? assessments.find((item) => item.candidateId && item.candidateId === current.candidateId)
      || assessments.find((item) => (
        item.candidateName?.trim() === current.candidateName.trim()
        && (!item.jobTitle || item.jobTitle.trim() === current.jobTitle.trim())
      ))
      || assessments.find((item) => item.candidateName?.trim() === current.candidateName.trim())
    : undefined;

  if (loading && interviews.length === 0) {
    return <div className="iv-branch-empty"><RefreshCw className="spin" /><span>正在加载面试工作台…</span></div>;
  }

  if (!interviews.length) {
    return (
      <div className="iv-branch-empty">
        <CalendarClock />
        <h3>还没有面试任务</h3>
        <p>可先在人岗评估中完成匹配，再回到这里安排面试；也可以直接新建一场面试。</p>
        <div className="iv-branch-empty__actions">
          {onGoMatching && (
            <button type="button" className="iv-branch-empty__primary" onClick={onGoMatching}>
              <BarChart3 />
              去人岗评估
            </button>
          )}
          {onCreateInterview && (
            <button type="button" className="iv-branch-empty__secondary" onClick={onCreateInterview}>
              新建面试
            </button>
          )}
        </div>
      </div>
    );
  }

  return (
    <section className="iv-dashboard">
      <div className="iv-dashboard-overview">
        <div className="iv-overview-area">
          <header className="iv-section-title">
            <div><span>INTERVIEW OPERATIONS</span><h2>未完成情况</h2></div>
            <div className="iv-section-title__actions">
              {onCreateInterview && (
                <button type="button" className="iv-subnav-create" onClick={onCreateInterview}>
                  <Plus />新建面试
                </button>
              )}
              {onRefresh && (
                <button type="button" className="iv-icon-button" onClick={onRefresh} disabled={loading} aria-label="刷新面试数据">
                  <RefreshCw className={loading ? "spin" : ""} />
                </button>
              )}
              <button type="button" className="iv-section-title__link" onClick={() => onOpenBranch("pipeline")}>
                查看流程看板 <ArrowUpRight />
              </button>
            </div>
          </header>
          <div className="iv-overview-metrics">
            <article className="iv-chart-card iv-chart-card--donut">
              <header><strong>待办构成</strong><b>{todoComposition.values.reduce((sum, value) => sum + value, 0)}</b></header>
              <div className="iv-donut-layout">
                <DonutChart values={todoComposition.values} labels={todoComposition.labels} />
                <ul>
                  {todoComposition.labels.map((label, index) => (
                    <li key={label}><i style={{ background: palette[index] }} /><span>{label}</span><b>{todoComposition.values[index]}</b></li>
                  ))}
                </ul>
              </div>
            </article>
            <article className="iv-chart-card iv-chart-card--trend">
              <header><strong>未完成事项趋势</strong><small>近 7 日</small></header>
              <TrendChart values={trend.values} labels={trend.labels} />
            </article>
            <article className="iv-overdue-card">
              <span>超时</span>
              <strong>{overdue}</strong>
              <small>项</small>
              <button onClick={() => setTab("todo")}>查看超时事项 <ChevronRight /></button>
            </article>
          </div>
        </div>

        <aside className="iv-focus-quick">
                  <header><span><Star fill="currentColor" />特别关注 · 面试快捷入口</span><button onClick={onOpenFavoriteList}>查看全部 <ChevronRight /></button></header>
          <div className="iv-focus-head"><span>候选人</span><span>岗位</span><span>轮次</span><span>时间</span><span>面试官</span><span>操作</span></div>
          <div className="iv-focus-body">
          {favoriteInterviews.length ? favoriteInterviews.map((interview) => (
              <div className="iv-focus-row" key={interview.id}>
                <span className="iv-focus-person"><InterviewAvatar name={interview.candidateName} avatar={candidateAvatars[interview.candidateId]} small /><b>{interview.candidateName}</b></span>
                <span>{interview.jobTitle}</span>
                <span>{interview.customRound || interview.round}</span>
                <time>{formatDeadline(interview.startsAt)}</time>
                <span className="iv-focus-interviewer">{(interview.interviewers || []).slice(0, 2).map((name) => <i key={name}>{name.slice(0, 1)}</i>)}</span>
                <button
                  className="primary"
                  onClick={() => {
                    onSelect(interview);
                    onEdit(interview);
                  }}
                >
                  安排面试
                </button>
              </div>
            )) : (
            <div className="iv-focus-empty">
              <Heart />
              <span><strong>暂无特别关注对象的面试</strong><small>可在候选人档案或评估结果中添加特别关注。</small></span>
              <button onClick={onOpenFavoriteList}>管理特别关注</button>
            </div>
          )}
          </div>
        </aside>
      </div>

      <div className="iv-dashboard-main">
        <div className="iv-task-surface">
          <div className="iv-task-toolbar">
            <div className="iv-action-tabs" role="tablist" aria-label="工作台任务范围">
              <button className={tab === "todo" ? "active" : ""} onClick={() => setTab("todo")}>待处理 <b>{unfinished.length}</b></button>
              <button className={tab === "today" ? "active" : ""} onClick={() => setTab("today")}>今日面试 <b>{todayInterviews.length}</b></button>
              <button className={tab === "feedback" ? "active" : ""} onClick={() => setTab("feedback")}>待反馈 <b>{feedbackInterviews.length}</b></button>
            </div>
            <div className="iv-scope-toggle" aria-label="负责人范围">
              <button className={scope === "mine" ? "active" : ""} onClick={() => onScopeChange("mine")}>我的负责</button>
              <button className={scope === "all" ? "active" : ""} onClick={() => onScopeChange("all")}>全部</button>
            </div>
          </div>
          <div className="iv-task-table-head">
            <span>价值</span><span>候选人 / 岗位</span><span>面试轮次</span><span>当前待办</span><span>截止时间</span><span>下一步动作</span>
          </div>
          {rows.length ? rows.map((interview) => {
            const match = assessments.find((item) => item.candidateId && item.candidateId === interview.candidateId)
              || assessments.find((item) => item.candidateName?.trim() === interview.candidateName.trim());
            return (
            <TaskRow
              key={interview.id}
              interview={interview}
              avatar={candidateAvatars[interview.candidateId]}
              matchScore={match?.score}
              active={current?.id === interview.id}
              onSelect={() => onSelect(interview)}
              onEdit={() => onEdit(interview)}
              onOpenBranch={(branch) => onOpenBranch(branch)}
              onOpenRelated={onOpenRelated}
            />
            );
          }) : (
            <div className="iv-action-empty"><CheckCircle2 /><strong>当前没有这类任务</strong><span>可以切换其他分组继续查看。</span></div>
          )}
        </div>

        {current && currentIssue && (
          <aside className="iv-next-panel">
            <header>
              <div><span>下一步建议</span></div>
              <div className="iv-next-candidate">
                <InterviewAvatar name={current.candidateName} avatar={candidateAvatars[current.candidateId]}/>
                <span><strong>{current.candidateName} · {current.jobTitle} · {current.customRound || current.round}</strong><small>{currentIssue.detail}，建议尽快完成当前动作。</small></span>
              </div>
            </header>

            <section className="iv-next-details">
              <dl>
                <div><dt><Clock3 />推荐时间</dt><dd>{formatFullTime(current.startsAt)} · {durationMinutes(current)} 分钟</dd></div>
                <div><dt><UserRoundCheck />相关负责人</dt><dd>招聘负责人：{current.recruiterOwner || "待分配"}　面试官：{(current.interviewers || []).join("、") || "待分配"}</dd></div>
                <div><dt><ListChecks />下一步动作</dt><dd>{currentIssue.text}</dd></div>
              </dl>
              <button className="iv-next-primary" onClick={() => onEdit(current)}>{currentIssue.action}</button>
            </section>

            <section className="iv-related-recommendations">
              <h3>关联推荐</h3>
              <button onClick={() => onOpenRelated("matching", current)}>
                <span><i className="blue"><BarChart3 /></i><b>查看人岗匹配依据<small>{currentAssessment ? `当前匹配度 ${currentAssessment.score}%` : "补充匹配评估，降低面试判断风险"}</small></b></span>
                <em>人岗匹配</em><ChevronRight />
              </button>
              <button onClick={() => onOpenRelated("capability", current)}>
                <span><i className="green"><Route /></i><b>核对岗位能力要求<small>{current.focusAreas.length || 2} 项面试重点待验证</small></b></span>
                <em>岗位能力图谱</em><ChevronRight />
              </button>
              <button onClick={() => onOpenRelated("development", current)}>
                <span><i className="purple"><Sparkles /></i><b>基于面试结论生成培养建议<small>将能力差距转化为 HR 可跟踪的培养方案</small></b></span>
                <em>人才培养</em><ChevronRight />
              </button>
              <button onClick={() => onOpenRelated("assessment", current)}>
                <span><i className="blue"><FileCheck2 /></i><b>查看评估结果<small>对照历史评估与面试结论</small></b></span>
                <em>评估结果</em><ChevronRight />
              </button>
            </section>
          </aside>
        )}
      </div>
    </section>
  );
}
