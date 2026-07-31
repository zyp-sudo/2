import { useMemo, useState } from "react";
import type {
  ContactStatus,
  Interview,
  InterviewCandidate,
  InterviewMember,
  InterviewStatus,
  InterviewTag,
} from "../../types/interview";
import {
  CONTACT_STATUS_LABELS,
  INTERVIEW_FORMATS,
  INTERVIEW_PRIORITIES,
  INTERVIEW_ROUNDS,
} from "../../types/interview";
import {
  CalendarClock,
  Check,
  ChevronLeft,
  ChevronRight,
  CircleCheck,
  Loader2,
  Plus,
  RefreshCw,
  Save,
  Sparkles,
  UserRound,
  UsersRound,
  X,
} from "lucide-react";
import { CandidateAvatar } from "../common/CandidateAvatar";

interface Props {
  interview?: Interview | null;
  candidates: InterviewCandidate[];
  jobs: Array<{ id: string; name: string }>;
  members: InterviewMember[];
  existingInterviews: Interview[];
  currentUserId?: number;
  defaultCandidateId?: string;
  defaultJobId?: string;
  tags: InterviewTag[];
  onSave: (data: Partial<Interview>) => Promise<void>;
  onClose: () => void;
  onTagCreate: (name: string, color: string) => Promise<InterviewTag>;
}

interface FormData {
  candidateId: string;
  jobId: string;
  title: string;
  startsAt: string;
  endsAt: string;
  timezone: string;
  format: string;
  customFormat: string;
  location: string;
  meetingUrl: string;
  recruiterOwnerId: string;
  coordinatorId: string;
  interviewerIds: number[];
  round: string;
  customRound: string;
  status: InterviewStatus;
  priority: string;
  customPriority: string;
  tagIds: string[];
  focusAreasText: string;
  questionsText: string;
  internalNotes: string;
  candidateNotes: string;
  contactStatus: ContactStatus;
  reminderMinutes: number;
  isPinned: boolean;
}

const roundSequence = ["初试", "技术一面", "技术二面", "HR面", "终面"];

function toLocalDatetime(iso: string): string {
  if (!iso) return "";
  const value = new Date(iso);
  if (Number.isNaN(value.getTime())) return "";
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${value.getFullYear()}-${pad(value.getMonth() + 1)}-${pad(value.getDate())}T${pad(value.getHours())}:${pad(value.getMinutes())}`;
}

function nextWorkingSlot() {
  const start = new Date();
  start.setDate(start.getDate() + 1);
  start.setHours(10, 0, 0, 0);
  while (start.getDay() === 0 || start.getDay() === 6) start.setDate(start.getDate() + 1);
  const end = new Date(start.getTime() + 60 * 60000);
  return { startsAt: toLocalDatetime(start.toISOString()), endsAt: toLocalDatetime(end.toISOString()) };
}

function templateForJob(jobTitle: string) {
  const title = jobTitle.toLowerCase();
  if (/ai|算法|模型|数据/.test(title)) {
    return {
      focusAreasText: "项目深度、模型效果、工程落地",
      questionsText: "请介绍最有代表性的算法项目与个人贡献\n如何评估模型效果并定位问题\n如何把实验方案稳定落地到生产环境",
    };
  }
  if (/前端|ui|ux/.test(title)) {
    return {
      focusAreasText: "前端架构、性能优化、协作能力",
      questionsText: "请介绍复杂前端项目中的架构取舍\n如何定位并改善页面性能\n如何与产品、设计和后端协作推进交付",
    };
  }
  if (/后端|java|go|架构|devops|sre/.test(title)) {
    return {
      focusAreasText: "系统设计、稳定性、项目深度",
      questionsText: "请介绍一个高并发或高可用系统的设计\n如何定位线上性能或稳定性问题\n请说明关键项目中的技术决策与个人贡献",
    };
  }
  if (/产品|运营/.test(title)) {
    return {
      focusAreasText: "业务判断、需求拆解、跨团队协作",
      questionsText: "请介绍一个从需求到上线的完整项目\n如何判断需求优先级\n遇到跨团队分歧时如何推进",
    };
  }
  return {
    focusAreasText: "岗位能力、项目证据、协作方式",
    questionsText: "请介绍与目标岗位最相关的项目经历\n在项目中承担了什么职责\n遇到困难时如何分析并解决",
  };
}

function nextRoundFor(candidateId: string, jobId: string, interviews: Interview[]) {
  const related = interviews
    .filter((item) => item.candidateId === candidateId && (!jobId || item.jobId === jobId) && item.status !== "cancelled")
    .sort((a, b) => new Date(b.startsAt).getTime() - new Date(a.startsAt).getTime());
  if (!related.length) return "初试";
  const latestRound = related[0].customRound || related[0].round;
  const currentIndex = roundSequence.indexOf(latestRound);
  return currentIndex >= 0 ? roundSequence[Math.min(currentIndex + 1, roundSequence.length - 1)] : "技术一面";
}

function memberIdByName(members: InterviewMember[], name?: string) {
  return members.find((member) => member.name === name)?.id;
}

function buildRecommendation({
  candidateId,
  preferredJobId,
  candidates,
  jobs,
  members,
  existingInterviews,
  currentUserId,
}: {
  candidateId: string;
  preferredJobId?: string;
  candidates: InterviewCandidate[];
  jobs: Array<{ id: string; name: string }>;
  members: InterviewMember[];
  existingInterviews: Interview[];
  currentUserId?: number;
}): Partial<FormData> {
  const candidate = candidates.find((item) => item.id === candidateId);
  const candidateHistory = existingInterviews
    .filter((item) => item.candidateId === candidateId)
    .sort((a, b) => new Date(b.updatedAt).getTime() - new Date(a.updatedAt).getTime());
  const historyJobId = candidateHistory.find((item) => jobs.some((job) => job.id === item.jobId))?.jobId;
  const jobId = preferredJobId || historyJobId || jobs[0]?.id || "";
  const job = jobs.find((item) => item.id === jobId);
  const sameJobHistory = existingInterviews
    .filter((item) => item.jobId === jobId)
    .sort((a, b) => new Date(b.updatedAt).getTime() - new Date(a.updatedAt).getTime());
  const previous = candidateHistory.find((item) => item.jobId === jobId) || sameJobHistory[0];
  const round = nextRoundFor(candidateId, jobId, existingInterviews);
  const ownerId = previous?.recruiterOwnerId
    || memberIdByName(members, previous?.recruiterOwner)
    || currentUserId
    || members[0]?.id;
  const coordinatorId = previous?.coordinatorId
    || memberIdByName(members, previous?.coordinator)
    || currentUserId
    || members[0]?.id;
  const previousInterviewerIds = previous?.interviewerIds?.length
    ? previous.interviewerIds
    : (previous?.interviewers || [])
      .map((name) => memberIdByName(members, name))
      .filter((id): id is number => Boolean(id));
  const suggestedInterviewers = previousInterviewerIds.length
    ? previousInterviewerIds
    : members
      .filter((member) => member.id !== ownerId && (member.name.includes("面试") || !member.name.includes("HR")))
      .slice(0, 2)
      .map((member) => member.id);
  const times = nextWorkingSlot();
  const template = templateForJob(job?.name || "");

  return {
    candidateId,
    jobId,
    round,
    title: `${candidate?.name || "候选人"} · ${round}`,
    recruiterOwnerId: ownerId ? String(ownerId) : "",
    coordinatorId: coordinatorId ? String(coordinatorId) : "",
    interviewerIds: suggestedInterviewers,
    priority: candidate?.stage === "待面试" ? "重要" : "普通",
    format: "视频",
    status: "scheduled",
    reminderMinutes: 30,
    ...times,
    ...template,
  };
}

function LabeledField({ label, children, error, hint }: {
  label: string;
  children: React.ReactNode;
  error?: string;
  hint?: string;
}) {
  return (
    <label className="iv-editor__field">
      <span>{label}{hint && <small>{hint}</small>}</span>
      {children}
      {error && <small className="iv-editor__error">{error}</small>}
    </label>
  );
}

export default function InterviewEditor({
  interview,
  candidates,
  jobs,
  members,
  existingInterviews,
  currentUserId,
  defaultCandidateId,
  defaultJobId,
  tags,
  onSave,
  onClose,
  onTagCreate,
}: Props) {
  const isEdit = Boolean(interview);
  const initialCandidateId = interview?.candidateId || defaultCandidateId || candidates[0]?.id || "";
  const recommendation = buildRecommendation({
    candidateId: initialCandidateId,
    preferredJobId: interview?.jobId || defaultJobId,
    candidates,
    jobs,
    members,
    existingInterviews,
    currentUserId,
  });

  const [step, setStep] = useState(0);
  const [saving, setSaving] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [showNewTag, setShowNewTag] = useState(false);
  const [newTagName, setNewTagName] = useState("");
  const [newTagColor, setNewTagColor] = useState("#075ECC");
  const [autoSummary, setAutoSummary] = useState(isEdit ? "已读取现有面试信息" : "已根据候选人、岗位和登录成员完成建议");
  const [form, setForm] = useState<FormData>(() => ({
    candidateId: interview?.candidateId || recommendation.candidateId || "",
    jobId: interview?.jobId || recommendation.jobId || "",
    title: interview?.title || recommendation.title || "",
    startsAt: toLocalDatetime(interview?.startsAt || "") || recommendation.startsAt || "",
    endsAt: toLocalDatetime(interview?.endsAt || "") || recommendation.endsAt || "",
    timezone: interview?.timezone || "Asia/Shanghai",
    format: interview?.format || recommendation.format || "视频",
    customFormat: interview?.customFormat || "",
    location: interview?.location || "",
    meetingUrl: interview?.meetingUrl || "",
    recruiterOwnerId: String(
      interview?.recruiterOwnerId
      || memberIdByName(members, interview?.recruiterOwner)
      || recommendation.recruiterOwnerId
      || "",
    ),
    coordinatorId: String(
      interview?.coordinatorId
      || memberIdByName(members, interview?.coordinator)
      || recommendation.coordinatorId
      || "",
    ),
    interviewerIds: interview
      ? interview.interviewerIds?.length
        ? interview.interviewerIds
        : interview.interviewers
          .map((name) => memberIdByName(members, name))
          .filter((id): id is number => Boolean(id))
      : recommendation.interviewerIds || [],
    round: interview?.round || recommendation.round || "初试",
    customRound: interview?.customRound || "",
    status: interview?.status || recommendation.status || "scheduled",
    priority: interview?.priority || recommendation.priority || "普通",
    customPriority: interview?.customPriority || "",
    tagIds: interview?.tagIds || [],
    focusAreasText: interview?.focusAreas.join("、") || recommendation.focusAreasText || "",
    questionsText: interview?.questions.join("\n") || recommendation.questionsText || "",
    internalNotes: interview?.internalNotes || "",
    candidateNotes: interview?.candidateNotes || "",
    contactStatus: interview?.contactStatus || "not_contacted",
    reminderMinutes: interview?.reminderMinutes ?? recommendation.reminderMinutes ?? 30,
    isPinned: interview?.isPinned || false,
  }));

  const selectedCandidate = useMemo(
    () => candidates.find((candidate) => candidate.id === form.candidateId),
    [candidates, form.candidateId],
  );
  const selectedJob = useMemo(
    () => jobs.find((job) => job.id === form.jobId),
    [jobs, form.jobId],
  );

  const set = (patch: Partial<FormData>) => {
    setForm((current) => ({ ...current, ...patch }));
    setErrors({});
  };

  const applyRecommendation = (candidateId = form.candidateId, jobId = form.jobId) => {
    const next = buildRecommendation({
      candidateId,
      preferredJobId: jobId,
      candidates,
      jobs,
      members,
      existingInterviews,
      currentUserId,
    });
    setForm((current) => ({ ...current, ...next }));
    setErrors({});
    setAutoSummary("已重新根据候选人履历、岗位和历史面试带出建议");
  };

  const changeCandidate = (candidateId: string) => {
    const next = buildRecommendation({
      candidateId,
      candidates,
      jobs,
      members,
      existingInterviews,
      currentUserId,
    });
    setForm((current) => ({ ...current, ...next }));
    setErrors({});
    setAutoSummary("候选人已变更，岗位、轮次、时间与责任人已同步更新");
  };

  const changeJob = (jobId: string) => {
    const next = buildRecommendation({
      candidateId: form.candidateId,
      preferredJobId: jobId,
      candidates,
      jobs,
      members,
      existingInterviews,
      currentUserId,
    });
    setForm((current) => ({ ...current, ...next, jobId }));
    setErrors({});
    setAutoSummary("岗位已变更，面试重点、问题和责任分工已同步更新");
  };

  const changeRound = (round: string) => {
    const candidateName = selectedCandidate?.name || "候选人";
    set({ round, title: `${candidateName} · ${round}` });
    setAutoSummary("轮次已变更，面试标题已同步更新");
  };

  const changeStart = (startsAt: string) => {
    const start = new Date(startsAt);
    const endsAt = Number.isNaN(start.getTime())
      ? form.endsAt
      : toLocalDatetime(new Date(start.getTime() + 60 * 60000).toISOString());
    set({ startsAt, endsAt });
    setAutoSummary("开始时间已变更，结束时间按 60 分钟自动顺延");
  };

  const toggleInterviewer = (memberId: number) => {
    set({
      interviewerIds: form.interviewerIds.includes(memberId)
        ? form.interviewerIds.filter((id) => id !== memberId)
        : [...form.interviewerIds, memberId],
    });
  };

  const toggleTag = (tagId: string) => {
    set({
      tagIds: form.tagIds.includes(tagId)
        ? form.tagIds.filter((id) => id !== tagId)
        : [...form.tagIds, tagId],
    });
  };

  const createTag = async () => {
    const name = newTagName.trim();
    if (!name) return;
    try {
      await onTagCreate(name, newTagColor);
      setNewTagName("");
      setNewTagColor("#075ECC");
      setShowNewTag(false);
    } catch {
      // Parent displays the API error.
    }
  };

  const validateStep = (targetStep = step) => {
    const nextErrors: Record<string, string> = {};
    if (targetStep === 0) {
      if (!form.candidateId) nextErrors.candidateId = "请选择候选人";
      if (!form.jobId) nextErrors.jobId = "请选择目标岗位";
    }
    if (targetStep === 1) {
      if (!form.startsAt) nextErrors.startsAt = "请设置开始时间";
      if (!form.endsAt) nextErrors.endsAt = "请设置结束时间";
      if (form.startsAt && form.endsAt && new Date(form.endsAt) <= new Date(form.startsAt)) {
        nextErrors.endsAt = "结束时间必须晚于开始时间";
      }
    }
    if (targetStep === 2 && !form.recruiterOwnerId) {
      nextErrors.recruiterOwnerId = members.length ? "请选择招聘负责人" : "请先注册内部成员账号";
    }
    setErrors(nextErrors);
    return Object.keys(nextErrors).length === 0;
  };

  const goNext = () => {
    if (!validateStep()) return;
    setStep((current) => Math.min(2, current + 1));
  };

  const submit = async () => {
    if (!validateStep(0) || !validateStep(1) || !validateStep(2)) return;
    setSaving(true);
    try {
      await onSave({
        candidateId: form.candidateId,
        jobId: form.jobId,
        jobTitle: selectedJob?.name || interview?.jobTitle || "待定岗位",
        title: form.title,
        startsAt: new Date(form.startsAt).toISOString(),
        endsAt: new Date(form.endsAt).toISOString(),
        timezone: form.timezone,
        format: form.format === "自定义" ? form.customFormat : form.format,
        customFormat: form.customFormat,
        location: form.location,
        meetingUrl: form.meetingUrl,
        recruiterOwnerId: Number(form.recruiterOwnerId),
        coordinatorId: form.coordinatorId ? Number(form.coordinatorId) : null,
        interviewerIds: form.interviewerIds,
        round: form.round === "自定义" ? form.customRound : form.round,
        customRound: form.customRound,
        status: form.status,
        priority: form.priority === "自定义" ? form.customPriority : form.priority,
        customPriority: form.customPriority,
        tagIds: form.tagIds,
        focusAreas: form.focusAreasText.split(/[,，、]/).map((item) => item.trim()).filter(Boolean),
        questions: form.questionsText.split("\n").map((item) => item.trim()).filter(Boolean),
        internalNotes: form.internalNotes,
        candidateNotes: form.candidateNotes,
        contactStatus: form.contactStatus,
        reminderMinutes: form.reminderMinutes,
        isPinned: form.isPinned,
      });
    } finally {
      setSaving(false);
    }
  };

  const steps = [
    { label: "候选人与岗位", icon: UserRound },
    { label: "面试安排", icon: CalendarClock },
    { label: "责任人与确认", icon: UsersRound },
  ];

  return (
    <div className="iv-editor iv-editor--flow">
      <div className="iv-editor__head">
        <div>
          <h2>{isEdit ? "调整面试流程" : "创建面试流程"}</h2>
          <p>系统先根据已有数据带出建议，所有内容都可以修改。</p>
        </div>
        <button onClick={onClose} disabled={saving} aria-label="关闭"><X /></button>
      </div>

      <div className="iv-flow-steps" aria-label="创建面试步骤">
        {steps.map((item, index) => {
          const Icon = item.icon;
          return (
            <button
              key={item.label}
              className={index === step ? "active" : index < step ? "done" : ""}
              onClick={() => { if (index <= step || validateStep()) setStep(index); }}
            >
              <i>{index < step ? <Check /> : <Icon />}</i>
              <span><small>步骤 {index + 1}</small><b>{item.label}</b></span>
            </button>
          );
        })}
      </div>

      <div className="iv-auto-banner">
        <Sparkles />
        <span><strong>自动带出已开启</strong><small>{autoSummary}</small></span>
        <button onClick={() => applyRecommendation()}><RefreshCw />重新带出</button>
      </div>

      <div className="iv-editor__body">
        {step === 0 && (
          <section className="iv-flow-panel">
            <header><h3>先确定面试对象</h3><p>候选人是招聘业务数据，不需要注册账号。</p></header>
            <div className="iv-editor__row">
              <LabeledField label="候选人" error={errors.candidateId} hint="业务数据">
                <select value={form.candidateId} onChange={(event) => changeCandidate(event.target.value)}>
                  <option value="">请选择候选人</option>
                  {candidates.map((candidate) => (
                    <option key={candidate.id} value={candidate.id}>{candidate.name || "匿名候选人"}</option>
                  ))}
                </select>
              </LabeledField>
              <LabeledField label="目标岗位" error={errors.jobId} hint="自动推荐">
                <select value={form.jobId} onChange={(event) => changeJob(event.target.value)}>
                  <option value="">请选择岗位</option>
                  {jobs.map((job) => <option key={job.id} value={job.id}>{job.name}</option>)}
                </select>
              </LabeledField>
            </div>

            {selectedCandidate && (
              <div className="iv-candidate-context">
                <CandidateAvatar className="iv-person-avatar" name={selectedCandidate.name} avatar={selectedCandidate.avatar}/>
                <div>
                  <strong>{selectedCandidate.name}</strong>
                  <small>{selectedCandidate.stage || "阶段待确认"} · {selectedCandidate.experienceYears || 0} 年经验 · {selectedCandidate.education || "学历待补充"}</small>
                </div>
                <div className="iv-candidate-skills">
                  {(selectedCandidate.skills || []).slice(0, 5).map((skill) => <span key={skill}>{skill}</span>)}
                </div>
              </div>
            )}

            <LabeledField label="面试标题" hint="自动生成，可修改">
              <input value={form.title} onChange={(event) => set({ title: event.target.value })} placeholder="候选人 · 面试轮次" />
            </LabeledField>
          </section>
        )}

        {step === 1 && (
          <section className="iv-flow-panel">
            <header><h3>确认面试安排</h3><p>系统根据历史轮次推荐下一轮，并安排下一个工作日上午。</p></header>
            <div className="iv-editor__row">
              <LabeledField label="面试轮次" hint="按历史面试推进">
                <div className="iv-editor__combo">
                  <select value={form.round} onChange={(event) => changeRound(event.target.value)}>
                    {INTERVIEW_ROUNDS.map((round) => <option key={round} value={round}>{round}</option>)}
                    <option value="自定义">自定义</option>
                  </select>
                  {form.round === "自定义" && (
                    <input value={form.customRound} onChange={(event) => set({ customRound: event.target.value })} placeholder="自定义轮次" />
                  )}
                </div>
              </LabeledField>
              <LabeledField label="优先级" hint="根据候选人阶段">
                <div className="iv-editor__combo">
                  <select value={form.priority} onChange={(event) => set({ priority: event.target.value })}>
                    {INTERVIEW_PRIORITIES.map((priority) => <option key={priority} value={priority}>{priority}</option>)}
                    <option value="自定义">自定义</option>
                  </select>
                  {form.priority === "自定义" && (
                    <input value={form.customPriority} onChange={(event) => set({ customPriority: event.target.value })} placeholder="自定义优先级" />
                  )}
                </div>
              </LabeledField>
            </div>

            <div className="iv-editor__row">
              <LabeledField label="开始时间" error={errors.startsAt} hint="下一个工作日">
                <input type="datetime-local" value={form.startsAt} onChange={(event) => changeStart(event.target.value)} />
              </LabeledField>
              <LabeledField label="结束时间" error={errors.endsAt} hint="默认 60 分钟">
                <input type="datetime-local" value={form.endsAt} onChange={(event) => set({ endsAt: event.target.value })} />
              </LabeledField>
            </div>

            <div className="iv-editor__row">
              <LabeledField label="面试形式">
                <div className="iv-editor__combo">
                  <select value={form.format} onChange={(event) => set({ format: event.target.value })}>
                    {INTERVIEW_FORMATS.map((format) => <option key={format} value={format}>{format}</option>)}
                    <option value="自定义">自定义</option>
                  </select>
                  {form.format === "自定义" && (
                    <input value={form.customFormat} onChange={(event) => set({ customFormat: event.target.value })} placeholder="自定义形式" />
                  )}
                </div>
              </LabeledField>
              <LabeledField label="提醒">
                <select value={String(form.reminderMinutes)} onChange={(event) => set({ reminderMinutes: Number(event.target.value) })}>
                  <option value="0">不提醒</option>
                  <option value="15">15 分钟前</option>
                  <option value="30">30 分钟前</option>
                  <option value="60">1 小时前</option>
                  <option value="1440">1 天前</option>
                </select>
              </LabeledField>
            </div>

            <div className="iv-editor__row">
              <LabeledField label={form.format === "现场" ? "面试地点" : "备用地点"}>
                <input value={form.location} onChange={(event) => set({ location: event.target.value })} placeholder="会议室或地址，可选" />
              </LabeledField>
              <LabeledField label="视频会议链接" hint="可后补">
                <input value={form.meetingUrl} onChange={(event) => set({ meetingUrl: event.target.value })} placeholder="视频面试时填写" />
              </LabeledField>
            </div>
          </section>
        )}

        {step === 2 && (
          <section className="iv-flow-panel">
            <header><h3>分配内部成员并确认</h3><p>只有已注册且启用的内部账号才能被设为负责人、协调人或面试官。</p></header>

            {!members.length && (
              <div className="iv-member-empty">
                <UsersRound />
                <span><strong>暂无可分配账号</strong><small>请先让 HR 或面试官完成账号注册。</small></span>
              </div>
            )}

            <div className="iv-editor__row">
              <LabeledField label="招聘负责人" error={errors.recruiterOwnerId} hint="必选账号">
                <select value={form.recruiterOwnerId} onChange={(event) => set({ recruiterOwnerId: event.target.value })}>
                  <option value="">请选择已注册账号</option>
                  {members.map((member) => <option key={member.id} value={member.id}>{member.name} · {member.email}</option>)}
                </select>
              </LabeledField>
              <LabeledField label="面试协调人" hint="可调整">
                <select value={form.coordinatorId} onChange={(event) => set({ coordinatorId: event.target.value })}>
                  <option value="">暂不分配</option>
                  {members.map((member) => <option key={member.id} value={member.id}>{member.name} · {member.email}</option>)}
                </select>
              </LabeledField>
            </div>

            <div className="iv-editor__field">
              <span>面试官<small>可多选已注册账号</small></span>
              <div className="iv-member-options">
                {members.map((member) => (
                  <button
                    key={member.id}
                    type="button"
                    className={form.interviewerIds.includes(member.id) ? "active" : ""}
                    onClick={() => toggleInterviewer(member.id)}
                  >
                    <i>{member.name.slice(0, 1)}</i>
                    <span><b>{member.name}</b><small>{member.email}</small></span>
                    {form.interviewerIds.includes(member.id) && <CircleCheck />}
                  </button>
                ))}
              </div>
            </div>

            <div className="iv-editor__row">
              <LabeledField label="面试重点" hint="按岗位生成">
                <input value={form.focusAreasText} onChange={(event) => set({ focusAreasText: event.target.value })} placeholder="多个重点用逗号或顿号分隔" />
              </LabeledField>
              <LabeledField label="联系状态">
                <select value={form.contactStatus} onChange={(event) => set({ contactStatus: event.target.value as ContactStatus })}>
                  {Object.entries(CONTACT_STATUS_LABELS).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
                </select>
              </LabeledField>
            </div>

            <LabeledField label="面试问题" hint="按岗位生成，可修改">
              <textarea rows={4} value={form.questionsText} onChange={(event) => set({ questionsText: event.target.value })} placeholder="每行一个问题" />
            </LabeledField>

            <div className="iv-editor__field">
              <span>标签</span>
              <div className="iv-editor__tags">
                {tags.map((tag) => (
                  <button
                    key={tag.id}
                    className={`iv-tag-chip ${form.tagIds.includes(tag.id) ? "iv-tag-chip--active" : ""}`}
                    style={{
                      borderColor: form.tagIds.includes(tag.id) ? tag.color : undefined,
                      background: form.tagIds.includes(tag.id) ? `${tag.color}22` : undefined,
                    }}
                    onClick={() => toggleTag(tag.id)}
                    type="button"
                  >
                    <span className="iv-tag-chip__dot" style={{ background: tag.color }} />
                    {tag.name}
                  </button>
                ))}
                <button className="iv-tag-chip iv-tag-chip--add" onClick={() => setShowNewTag(!showNewTag)} type="button">
                  <Plus />新增
                </button>
              </div>
              {showNewTag && (
                <div className="iv-editor__new-tag">
                  <input value={newTagName} onChange={(event) => setNewTagName(event.target.value)} placeholder="标签名称" />
                  <input type="color" value={newTagColor} onChange={(event) => setNewTagColor(event.target.value)} aria-label="新标签颜色" />
                  <button onClick={createTag} disabled={!newTagName.trim()} type="button">创建</button>
                </div>
              )}
            </div>

            <details className="iv-editor__advanced">
              <summary>更多设置与备注</summary>
              <div className="iv-editor__row">
                <LabeledField label="时区">
                  <select value={form.timezone} onChange={(event) => set({ timezone: event.target.value })}>
                    <option value="Asia/Shanghai">Asia/Shanghai (UTC+8)</option>
                    <option value="Asia/Tokyo">Asia/Tokyo (UTC+9)</option>
                    <option value="America/New_York">America/New_York (UTC-5)</option>
                    <option value="America/Los_Angeles">America/Los_Angeles (UTC-8)</option>
                    <option value="Europe/London">Europe/London (UTC+0)</option>
                  </select>
                </LabeledField>
                <LabeledField label="流程状态">
                  <select value={form.status} onChange={(event) => set({ status: event.target.value as InterviewStatus })}>
                    <option value="pending">待安排</option>
                    <option value="scheduled">已安排</option>
                    <option value="in_progress">进行中</option>
                    <option value="completed">已完成</option>
                    <option value="cancelled">已取消</option>
                  </select>
                </LabeledField>
              </div>
              <LabeledField label="内部备注">
                <textarea rows={2} value={form.internalNotes} onChange={(event) => set({ internalNotes: event.target.value })} placeholder="仅招聘团队可见" />
              </LabeledField>
              <LabeledField label="候选人备注">
                <textarea rows={2} value={form.candidateNotes} onChange={(event) => set({ candidateNotes: event.target.value })} placeholder="对候选人可见" />
              </LabeledField>
              <label className="iv-editor__checkbox">
                <input type="checkbox" checked={form.isPinned} onChange={(event) => set({ isPinned: event.target.checked })} />
                <span>置顶此面试</span>
              </label>
            </details>

            <div className="iv-flow-review">
              <CircleCheck />
              <span>
                <strong>{selectedCandidate?.name || "候选人"} · {selectedJob?.name || "岗位待定"} · {form.round}</strong>
                <small>
                  {members.find((member) => String(member.id) === form.recruiterOwnerId)?.name || "负责人待分配"}
                  {" 负责推进 · "}
                  {form.interviewerIds.length} 位面试官
                </small>
              </span>
            </div>
          </section>
        )}
      </div>

      <div className="iv-editor__footer">
        <div>
          {step > 0 && <button className="iv-btn iv-btn--ghost" onClick={() => setStep((current) => current - 1)}><ChevronLeft />上一步</button>}
        </div>
        <div>
          <button className="iv-btn iv-btn--ghost" onClick={onClose} disabled={saving}>取消</button>
          {step < 2 ? (
            <button className="iv-btn iv-btn--primary" onClick={goNext}>下一步<ChevronRight /></button>
          ) : (
            <button className="iv-btn iv-btn--primary" onClick={submit} disabled={saving || !members.length}>
              {saving ? <><Loader2 className="spin-icon" />保存中…</> : <><Save />{isEdit ? "保存调整" : "创建面试"}</>}
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
