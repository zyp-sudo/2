import { useCallback, useEffect, useMemo, useState } from "react";
import type { Interview, InterviewCandidate, InterviewFilters, InterviewMember, InterviewStatus, InterviewTag } from "../types/interview";
import { STATUS_LABELS } from "../types/interview";
import InterviewCalendar from "../components/interviews/InterviewCalendar";
import InterviewList from "../components/interviews/InterviewList";
import InterviewEditor from "../components/interviews/InterviewEditor";
import InterviewDetail from "../components/interviews/InterviewDetail";
import InterviewFiltersBar from "../components/interviews/InterviewFilters";
import InterviewWorkbench from "../components/interviews/InterviewWorkbench";
import InterviewSettingsPanel from "../components/interviews/InterviewSettingsPanel";
import { authFetch } from "../auth";
import {
  CalendarDays,
  ChevronRight,
  ListChecks,
  Pin,
  Plus,
  RefreshCw,
  Search,
  Star,
  XCircle,
} from "lucide-react";
import "../interview-management.css";
import { CandidateAvatar } from "../components/common/CandidateAvatar";

type InterviewBranch = "workspace" | "schedule" | "pipeline" | "records" | "settings";
type RelatedDestination = "candidate" | "job" | "matching" | "assessment" | "capability" | "development";

interface Props {
  isLoggedIn: boolean;
  currentUserName?: string;
  onNavigate?: (page: string) => void;
  onFocusInterviewId?: () => string | undefined;
  activeBranch?: InterviewBranch;
  onBranchChange?: (branch: InterviewBranch) => void;
}

interface AssessmentSummary {
  id: string;
  candidateId?: string;
  candidateName?: string;
  jobTitle?: string;
  score: number;
  skillGaps?: string[];
}

const branchCopy: Record<InterviewBranch, { title: string; description: string }> = {
  workspace: { title: "面试工作台", description: "集中处理排期异常、责任分配和待反馈事项。" },
  schedule: { title: "排期中心", description: "在日历中统一安排面试时间，并快速查看面试官占用情况。" },
  pipeline: { title: "流程看板", description: "按面试状态推进候选人，避免流程停滞或责任遗漏。" },
  records: { title: "面试记录", description: "检索全部历史与进行中面试，查看状态、负责人和证据。" },
  settings: { title: "面试设置", description: "维护内部成员、标签、标准轮次和团队提醒规则。" },
};

function initialBranch(): InterviewBranch {
  const saved = sessionStorage.getItem("talentmatch-interview-branch");
  return ["workspace", "schedule", "pipeline", "records", "settings"].includes(saved || "")
    ? saved as InterviewBranch
    : "workspace";
}

export default function InterviewManagement({ isLoggedIn, currentUserName, onNavigate, activeBranch, onBranchChange }: Props) {
  const [interviews, setInterviews] = useState<Interview[]>([]);
  const [tags, setTags] = useState<InterviewTag[]>([]);
  const [candidates, setCandidates] = useState<InterviewCandidate[]>([]);
  const [members, setMembers] = useState<InterviewMember[]>([]);
  const [assessments, setAssessments] = useState<AssessmentSummary[]>([]);
  const [favorites, setFavorites] = useState<string[]>([]);
  const [jobs, setJobs] = useState<Array<{ id: string; name: string }>>([]);
  const [loading, setLoading] = useState(true);
  const [toast, setToast] = useState("");

  const [branchState, setBranchState] = useState<InterviewBranch>(activeBranch || initialBranch);
  const branch = activeBranch ?? branchState;
  const [scope, setScope] = useState<"mine" | "all">("all");
  const [jobFilter, setJobFilter] = useState("");
  const [filters, setFilters] = useState<InterviewFilters>({
    search: "",
    status: "",
    round: "",
    priority: "",
    owner: "",
    tagId: "",
    dateFrom: "",
    dateTo: "",
    isPinned: false,
    onlyFavorites: false,
    view: "list",
  });
  const [selectedInterview, setSelectedInterview] = useState<Interview | null>(null);
  const [detailOpen, setDetailOpen] = useState(false);
  const [editingInterview, setEditingInterview] = useState<Interview | null>(null);
  const [showEditor, setShowEditor] = useState(false);
  const [schedulePrefill, setSchedulePrefill] = useState({ candidateId: "", jobId: "" });
  const [saving, setSaving] = useState(false);

  const notify = (message: string) => {
    setToast(message);
    window.setTimeout(() => setToast(""), 3000);
  };

  const setBranch = (next: InterviewBranch) => {
    setBranchState(next);
    sessionStorage.setItem("talentmatch-interview-branch", next);
    onBranchChange?.(next);
    setDetailOpen(false);
  };

  useEffect(() => {
    if (activeBranch && activeBranch !== branchState) setBranchState(activeBranch);
  }, [activeBranch]);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [ivRes, tagRes, hrRes, memberRes, assessmentRes] = await Promise.all([
        authFetch("/api/hr/interviews?pageSize=200").then((response) => response.json()),
        authFetch("/api/hr/interview-tags").then((response) => response.json()),
        authFetch("/api/hr/state").then((response) => response.json()),
        authFetch("/api/auth/members").then((response) => {
          if (!response.ok) throw new Error("负责人账号加载失败");
          return response.json();
        }),
        authFetch("/api/assessments")
          .then((response) => response.ok ? response.json() : { items: [] })
          .catch(() => ({ items: [] })),
      ]);
      const rows = (ivRes.items || []) as Interview[];
      setInterviews(rows);
      setTags(tagRes.items || []);
      setCandidates(hrRes.candidates || []);
      setMembers(memberRes.items || []);
      setFavorites(hrRes.favorites || []);
      setAssessments(assessmentRes.items || []);

      const knownJobs = new Map<string, { id: string; name: string }>();
      [...(hrRes.jobs || []), ...rows.map((item) => ({ id: item.jobId, name: item.jobTitle })), ...[
        { id: "backend", name: "高级后端工程师" },
        { id: "ai", name: "AI 算法工程师" },
        { id: "frontend", name: "资深前端工程师" },
        { id: "product", name: "高级产品经理" },
      ]].forEach((job) => {
        if (job?.id && job?.name) knownJobs.set(job.id, job);
      });
      setJobs(Array.from(knownJobs.values()));
      setSelectedInterview((current) => rows.find((item) => item.id === current?.id) || rows[0] || null);
    } catch {
      notify("数据加载失败，请检查后端服务");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (isLoggedIn) load();
  }, [isLoggedIn, load]);

  useEffect(() => {
    const focusId = sessionStorage.getItem("talentmatch-focus-interview");
    if (!focusId || !interviews.length) return;
    const interview = interviews.find((item) => item.id === focusId);
    if (interview) {
      setSelectedInterview(interview);
      setBranch("workspace");
      sessionStorage.removeItem("talentmatch-focus-interview");
    }
  }, [interviews]);

  useEffect(() => {
    if (loading || candidates.length === 0) return;
    const candidateId = sessionStorage.getItem("talentmatch-schedule-candidate-id") || "";
    if (!candidateId) return;
    const jobTitle = sessionStorage.getItem("talentmatch-schedule-job-title") || "";
    const jobId = jobs.find((job) => job.name === jobTitle)?.id || jobs[0]?.id || "";
    setSchedulePrefill({ candidateId, jobId });
    setEditingInterview(null);
    setShowEditor(true);
    sessionStorage.removeItem("talentmatch-schedule-candidate-id");
    sessionStorage.removeItem("talentmatch-schedule-job-title");
  }, [loading, candidates, jobs]);

  const filteredInterviews = useMemo(() => {
    let list = [...interviews];
    if (filters.search) {
      const search = filters.search.toLowerCase();
      list = list.filter((interview) =>
        `${interview.candidateName}${interview.jobTitle}${interview.recruiterOwner || ""}${interview.coordinator || ""}${(interview.interviewers || []).join(" ")}${interview.title}`
          .toLowerCase()
          .includes(search),
      );
    }
    if (filters.status) list = list.filter((item) => item.status === filters.status);
    if (filters.round) list = list.filter((item) => item.round === filters.round || item.customRound === filters.round);
    if (filters.priority) list = list.filter((item) => item.priority === filters.priority || item.customPriority === filters.priority);
    if (filters.owner) list = list.filter((item) => item.recruiterOwner === filters.owner);
    if (jobFilter) list = list.filter((item) => item.jobId === jobFilter);
    if (scope === "mine" && currentUserName) {
      list = list.filter((item) =>
        item.recruiterOwner === currentUserName
        || item.coordinator === currentUserName
        || (item.interviewers || []).includes(currentUserName),
      );
    }
    if (filters.tagId) list = list.filter((item) => (item.tagIds || []).includes(filters.tagId));
    if (filters.dateFrom) list = list.filter((item) => new Date(item.startsAt) >= new Date(filters.dateFrom));
    if (filters.dateTo) list = list.filter((item) => new Date(item.startsAt) <= new Date(filters.dateTo));
    if (filters.isPinned) list = list.filter((item) => Boolean(item.isPinned));
    if (filters.onlyFavorites) list = list.filter((item) => favorites.includes(item.candidateId));
    list.sort((a, b) => {
      if (a.isPinned !== b.isPinned) return a.isPinned ? -1 : 1;
      return new Date(a.startsAt).getTime() - new Date(b.startsAt).getTime();
    });
    return list;
  }, [interviews, filters, favorites, jobFilter, scope, currentUserName]);

  const availableRounds = useMemo(() => {
    const values = new Set<string>();
    interviews.forEach((item) => {
      if (item.round) values.add(item.customRound || item.round);
    });
    return Array.from(values).sort((a, b) => a.localeCompare(b, "zh-CN"));
  }, [interviews]);

  const availableOwners = useMemo(() => {
    const values = new Set<string>();
    interviews.forEach((item) => {
      if (item.recruiterOwner) values.add(item.recruiterOwner);
    });
    return Array.from(values).sort((a, b) => a.localeCompare(b, "zh-CN"));
  }, [interviews]);

  const pendingCount = interviews.filter((item) => item.status === "pending").length;
  const feedbackCount = interviews.filter((item) => item.status === "completed" && !item.internalNotes).length;

  const handleSave = async (data: Partial<Interview>) => {
    if (saving) return;
    setSaving(true);
    try {
      const isEdit = Boolean(editingInterview);
      const url = isEdit ? `/api/hr/interviews/${editingInterview!.id}` : "/api/hr/interviews";
      const method = isEdit ? "PATCH" : "POST";
      const response = await authFetch(url, {
        method,
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(data),
      });
      if (!response.ok) {
        const error = await response.json();
        throw new Error(error.error || "保存失败");
      }
      notify(isEdit ? "面试已更新" : "面试已创建");
      setShowEditor(false);
      setEditingInterview(null);
      setSchedulePrefill({ candidateId: "", jobId: "" });
      await load();
    } catch (reason) {
      notify(reason instanceof Error ? reason.message : "保存失败");
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (id: string) => {
    try {
      const response = await authFetch(`/api/hr/interviews/${id}`, { method: "DELETE" });
      if (!response.ok) throw new Error("删除失败");
      setDetailOpen(false);
      setSelectedInterview(null);
      notify("面试已删除");
      await load();
    } catch (reason) {
      notify(reason instanceof Error ? reason.message : "删除失败");
    }
  };

  const handleStatusChange = async (id: string, status: string) => {
    try {
      const response = await authFetch(`/api/hr/interviews/${id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status }),
      });
      if (!response.ok) throw new Error("状态更新失败");
      setSelectedInterview((current) => current?.id === id ? { ...current, status: status as InterviewStatus } : current);
      await load();
    } catch {
      notify("状态更新失败");
    }
  };

  const handleTogglePin = async (id: string) => {
    const interview = interviews.find((item) => item.id === id);
    if (!interview) return;
    try {
      const response = await authFetch(`/api/hr/interviews/${id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ isPinned: !interview.isPinned }),
      });
      if (!response.ok) throw new Error("操作失败");
      await load();
    } catch {
      notify("操作失败");
    }
  };

  const handleToggleFavorite = async (candidateId: string) => {
    const isFavorite = favorites.includes(candidateId);
    try {
      await authFetch(`/api/hr/favorites/${candidateId}`, { method: isFavorite ? "DELETE" : "PUT" });
      setFavorites((current) => isFavorite
        ? current.filter((id) => id !== candidateId)
        : [candidateId, ...current]);
      notify(isFavorite ? "已取消关注" : "已添加关注");
    } catch {
      notify("操作失败");
    }
  };

  const handleTagCreate = async (name: string, color: string): Promise<InterviewTag> => {
    const response = await authFetch("/api/hr/interview-tags", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, color }),
    });
    if (!response.ok) {
      const error = await response.json();
      throw new Error(error.error || "创建标签失败");
    }
    const tag = await response.json();
    setTags((current) => [...current, tag]);
    notify("标签已创建");
    return tag;
  };

  const handleTagDelete = async (id: string) => {
    try {
      const response = await authFetch(`/api/hr/interview-tags/${id}`, { method: "DELETE" });
      if (!response.ok) {
        const error = await response.json();
        throw new Error(error.error || "删除标签失败");
      }
      setTags((current) => current.filter((tag) => tag.id !== id));
      notify("标签已删除");
    } catch (reason) {
      notify(reason instanceof Error ? reason.message : "删除标签失败");
    }
  };

  const openCreate = () => {
    setEditingInterview(null);
    setSchedulePrefill({ candidateId: "", jobId: "" });
    setShowEditor(true);
  };

  const openEdit = (interview: Interview | null = selectedInterview) => {
    if (!interview) return;
    setEditingInterview(interview);
    setDetailOpen(false);
    setShowEditor(true);
  };

  const openDetail = (interview: Interview) => {
    setSelectedInterview(interview);
    setDetailOpen(true);
  };

  const openRelated = (destination: RelatedDestination, interview: Interview) => {
    setSelectedInterview(interview);
    if (destination === "candidate") {
      sessionStorage.setItem("talentmatch-open-hr-panel", "candidates");
      sessionStorage.setItem("talentmatch-focus-candidate-id", interview.candidateId);
      onNavigate?.("jobs");
      return;
    }
    if (destination === "job") {
      sessionStorage.setItem("talentmatch-focus-job-id", interview.jobId);
      sessionStorage.setItem("talentmatch-focus-job-title", interview.jobTitle);
      onNavigate?.("jobs");
      return;
    }
    if (destination === "matching") {
      sessionStorage.setItem("talentmatch-matching-candidate-id", interview.candidateId);
      sessionStorage.setItem("talentmatch-matching-job-id", interview.jobId);
      sessionStorage.setItem("talentmatch-matching-job-title", interview.jobTitle);
      onNavigate?.("matching");
      return;
    }
    if (destination === "assessment") {
      sessionStorage.setItem("talentmatch-assessment-candidate-id", interview.candidateId);
      sessionStorage.setItem("talentmatch-assessment-candidate-name", interview.candidateName);
      onNavigate?.("unified");
      return;
    }
    if (destination === "capability") {
      sessionStorage.setItem("talentmatch-capability-job-title", interview.jobTitle);
      onNavigate?.("capability");
      return;
    }
    sessionStorage.setItem("talentmatch-development-candidate-id", interview.candidateId);
    sessionStorage.setItem("talentmatch-development-job-title", interview.jobTitle);
    onNavigate?.("development");
  };

  const kanbanColumns = useMemo(() => {
    const statuses: InterviewStatus[] = ["pending", "scheduled", "in_progress", "completed", "cancelled"];
    return statuses.map((status) => ({
      status,
      label: STATUS_LABELS[status],
      items: filteredInterviews.filter((item) => item.status === status),
      color: {
        pending: "#F59E0B",
        scheduled: "#075ECC",
        in_progress: "#4F46E5",
        completed: "#16A34A",
        cancelled: "#98A2B3",
      }[status],
    }));
  }, [filteredInterviews]);

  const candidateForInterview = (interview: Interview) =>
    candidates.find((candidate) => candidate.id === interview.candidateId) || null;
  const candidateAvatars = useMemo(
    () => Object.fromEntries(candidates.map((candidate) => [candidate.id, candidate.avatar])),
    [candidates],
  );

  const copy = branchCopy[branch];

  return (
    <main className="platform-main iv-management">
      {branch === "workspace" && (
        <nav className="iv-subnav iv-subnav--actions-only" aria-label="面试工作台操作">
          <span className="iv-subnav-actions">
            <button className="iv-subnav-create" onClick={openCreate}><Plus />新建面试</button>
            <button className="iv-icon-button" onClick={load} disabled={loading} aria-label="刷新面试数据">
              <RefreshCw className={loading ? "spin" : ""} />
            </button>
          </span>
        </nav>
      )}

      {branch !== "workspace" && (
        <header className="iv-module-heading">
          <div>
            <span>INTERVIEW MANAGEMENT</span>
            <div><h1>{copy.title}</h1></div>
            <p>{copy.description}</p>
          </div>
          <div className="iv-module-actions">
            <button className="iv-icon-button" onClick={load} disabled={loading} aria-label="刷新面试数据">
              <RefreshCw className={loading ? "spin" : ""} />
            </button>
            {branch !== "settings" && <button className="iv-primary-action" onClick={openCreate}><Plus />新建面试</button>}
          </div>
        </header>
      )}

      {branch !== "settings" && branch !== "workspace" && (
        <section className="iv-module-toolbar">
          <label className="iv-toolbar-search">
            <Search />
            <input
              value={filters.search}
              onChange={(event) => setFilters((current) => ({ ...current, search: event.target.value }))}
              placeholder="搜索候选人、岗位、负责人或面试官"
            />
          </label>
          <label>
            <span>招聘负责人</span>
            <select value={filters.owner} onChange={(event) => setFilters((current) => ({ ...current, owner: event.target.value }))}>
              <option value="">全部</option>
              {availableOwners.map((owner) => <option value={owner} key={owner}>{owner}</option>)}
            </select>
          </label>
          <label>
            <span>岗位</span>
            <select
              value={jobFilter}
              onChange={(event) => setJobFilter(event.target.value)}
              aria-label="岗位筛选"
            >
              <option value="">全部</option>
              {jobs.map((job) => <option value={job.id} key={job.id}>{job.name}</option>)}
            </select>
          </label>
          <label className="iv-toolbar-date">
            <CalendarDays />
            <input
              type="date"
              value={filters.dateFrom}
              onChange={(event) => setFilters((current) => ({ ...current, dateFrom: event.target.value }))}
              aria-label="开始日期"
            />
          </label>
        </section>
      )}

      {branch === "workspace" && (
        <InterviewWorkbench
          interviews={filteredInterviews}
          candidateAvatars={candidateAvatars}
          favorites={favorites}
          assessments={assessments}
          selected={selectedInterview}
          loading={loading}
          scope={scope}
          onScopeChange={setScope}
          onSelect={setSelectedInterview}
          onEdit={openEdit}
          onOpenBranch={setBranch}
          onOpenRelated={openRelated}
          onOpenFavoriteList={() => onNavigate?.("favorites")}
          onCreateInterview={openCreate}
          onGoMatching={() => onNavigate?.("matching")}
        />
      )}

      {branch === "schedule" && (
        <section className="iv-branch-surface">
          <div className="iv-branch-summary">
            <span><CalendarDays /><b>{pendingCount}</b><small>待排期</small></span>
            <p>点击日历日期可直接新建面试，选择日程可查看或编辑责任分工。</p>
          </div>
          <InterviewCalendar
            interviews={filteredInterviews}
            tags={tags}
            onSelect={openDetail}
            onCreate={openCreate}
          />
        </section>
      )}

      {branch === "pipeline" && (
        <section className="iv-branch-surface">
          <div className="iv-kanban">
            {kanbanColumns.map((column) => (
              <div key={column.status} className="iv-kanban__col">
                <div className="iv-kanban__col-head" style={{ borderColor: column.color }}>
                  <span className="iv-kanban__col-dot" style={{ background: column.color }} />
                  <b>{column.label}</b>
                  <em>{column.items.length}</em>
                </div>
                <div className="iv-kanban__col-body">
                  {column.items.map((interview) => {
                    const interviewTags = tags.filter((tag) => (interview.tagIds || []).includes(tag.id));
                    const isFavorite = favorites.includes(interview.candidateId);
                    return (
                      <button
                        key={interview.id}
                        className={`iv-kanban__card ${interview.isPinned ? "iv-kanban__card--pinned" : ""}`}
                        onClick={() => openDetail(interview)}
                      >
                        <div className="iv-kanban__card-head">
                          <CandidateAvatar className="iv-kanban__card-avatar" name={interview.candidateName} avatar={candidateAvatars[interview.candidateId]}/>
                          <span>
                            <b>{interview.candidateName}{isFavorite && <Star fill="currentColor" className="iv-list__fav-star" />}</b>
                            <small>{interview.jobTitle}</small>
                          </span>
                          {interview.isPinned && <Pin className="iv-kanban__card-pin" />}
                        </div>
                        <div className="iv-kanban__card-next"><ListChecks />下一步：{interview.status === "pending" ? "确认排期" : interview.status === "completed" ? "整理反馈" : "跟进面试"}</div>
                        <div className="iv-kanban__card-time">
                          {new Date(interview.startsAt).toLocaleString("zh-CN", { month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hour12: false })}
                        </div>
                        <div className="iv-kanban__card-owner">
                          <span>{(interview.recruiterOwner || "待").slice(0, 1)}</span>
                          {interview.recruiterOwner || "负责人待分配"}
                        </div>
                        {interviewTags.length > 0 && (
                          <div className="iv-kanban__card-tags">
                            {interviewTags.slice(0, 2).map((tag) => <span key={tag.id}>{tag.name}</span>)}
                          </div>
                        )}
                        <ChevronRight className="iv-kanban__card-arrow" />
                      </button>
                    );
                  })}
                  {!column.items.length && <p className="iv-kanban__col-empty">暂无候选人</p>}
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      {branch === "records" && (
        <section className="iv-records">
          <InterviewFiltersBar
            filters={filters}
            onChange={(patch) => setFilters((current) => ({ ...current, ...patch }))}
            tags={tags}
            rounds={availableRounds}
            owners={availableOwners}
            availableStatuses={["pending", "scheduled", "in_progress", "completed", "cancelled"]}
          />
          <div className="iv-records-heading"><strong>全部记录</strong><span>共 {filteredInterviews.length} 条</span></div>
          <InterviewList
            interviews={filteredInterviews}
            candidateAvatars={candidateAvatars}
            tags={tags}
            favorites={favorites}
            onSelect={openDetail}
            onTogglePin={handleTogglePin}
            onStatusChange={handleStatusChange}
          />
        </section>
      )}

      {branch === "settings" && (
        <InterviewSettingsPanel tags={tags} members={members} onCreateTag={handleTagCreate} onDeleteTag={handleTagDelete} />
      )}

      {detailOpen && selectedInterview && (
        <div className="modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) setDetailOpen(false); }}>
          <div className="dialog iv-detail-dialog">
            <InterviewDetail
              interview={selectedInterview}
              tags={tags}
              candidate={candidateForInterview(selectedInterview)}
              favorites={favorites}
              onEdit={() => openEdit(selectedInterview)}
              onDelete={() => handleDelete(selectedInterview.id)}
              onClose={() => setDetailOpen(false)}
              onToggleFavorite={handleToggleFavorite}
              onTogglePin={handleTogglePin}
              onStatusChange={handleStatusChange}
            />
          </div>
        </div>
      )}

      {showEditor && (
        <div className="modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) { setShowEditor(false); setEditingInterview(null); } }}>
          <div className="dialog iv-editor-dialog">
            <InterviewEditor
              interview={editingInterview}
              candidates={candidates}
              jobs={jobs}
              members={members}
              existingInterviews={interviews}
              currentUserId={members.find((member) => member.name === currentUserName)?.id}
              defaultCandidateId={schedulePrefill.candidateId}
              defaultJobId={schedulePrefill.jobId}
              tags={tags}
              onSave={handleSave}
              onClose={() => {
                setShowEditor(false);
                setEditingInterview(null);
                setSchedulePrefill({ candidateId: "", jobId: "" });
              }}
              onTagCreate={handleTagCreate}
            />
          </div>
        </div>
      )}

      {toast && <div className="toast"><span>{toast}</span><button onClick={() => setToast("")}><XCircle /></button></div>}
    </main>
  );
}
