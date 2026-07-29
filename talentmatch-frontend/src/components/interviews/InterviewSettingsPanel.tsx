import { useState } from "react";
import type { InterviewMember, InterviewTag } from "../../types/interview";
import { Bell, Check, CircleCheck, Plus, Tag, Trash2, UserRoundCheck, UsersRound } from "lucide-react";

interface Props {
  tags: InterviewTag[];
  members: InterviewMember[];
  onCreateTag: (name: string, color: string) => Promise<InterviewTag>;
  onDeleteTag: (id: string) => Promise<void>;
}

export default function InterviewSettingsPanel({ tags, members, onCreateTag, onDeleteTag }: Props) {
  const [name, setName] = useState("");
  const [color, setColor] = useState("#075ECC");
  const [saving, setSaving] = useState(false);

  const create = async () => {
    const value = name.trim();
    if (!value || saving) return;
    setSaving(true);
    try {
      await onCreateTag(value, color);
      setName("");
    } finally {
      setSaving(false);
    }
  };

  return (
    <section className="iv-settings-grid">
      <article className="iv-settings-section iv-settings-wide">
        <header>
          <span><UsersRound /></span>
          <div><h3>内部成员与责任权限</h3><p>候选人不在这里；只有已注册并启用的内部账号可以承担招聘责任。</p></div>
        </header>
        <div className="iv-account-summary">
          <strong>{members.length}</strong>
          <span>个可分配账号</span>
          <small>新成员完成账号注册并首次验证后，会自动进入负责人选择列表。</small>
        </div>
        <div className="iv-account-list">
          {members.map((member) => (
            <div key={member.id}>
              <i>{member.name.slice(0, 1)}</i>
              <span><b>{member.name}</b><small>{member.email}</small></span>
              <em>{member.role === "admin" ? "管理员" : "内部成员"}</em>
              <strong><CircleCheck />可分配</strong>
            </div>
          ))}
          {!members.length && <p>暂无内部成员账号，请先通过登录窗口完成注册。</p>}
        </div>
      </article>

      <article className="iv-settings-section iv-settings-wide">
        <header>
          <span><Tag /></span>
          <div><h3>面试标签</h3><p>在记录、看板与详情中统一标记面试重点。</p></div>
        </header>
        <div className="iv-setting-create">
          <input value={name} onChange={(event) => setName(event.target.value)} placeholder="输入新标签名称" />
          <input type="color" value={color} onChange={(event) => setColor(event.target.value)} aria-label="标签颜色" />
          <button onClick={create} disabled={!name.trim() || saving}><Plus />新增标签</button>
        </div>
        <div className="iv-setting-tags">
          {tags.map((tag) => (
            <span key={tag.id}>
              <i style={{ background: tag.color }} />
              {tag.name}
              <button onClick={() => onDeleteTag(tag.id)} aria-label={`删除标签 ${tag.name}`}><Trash2 /></button>
            </span>
          ))}
          {!tags.length && <p>暂无标签</p>}
        </div>
      </article>

      <article className="iv-settings-section">
        <header>
          <span><UserRoundCheck /></span>
          <div><h3>标准面试流程</h3><p>新建面试时使用统一的轮次名称。</p></div>
        </header>
        <ol className="iv-setting-rounds">
          {["初试", "技术一面", "技术二面", "HR面", "终面"].map((round, index) => (
            <li key={round}><span>{index + 1}</span><b>{round}</b><Check /></li>
          ))}
        </ol>
      </article>

      <article className="iv-settings-section">
        <header>
          <span><Bell /></span>
          <div><h3>提醒规则</h3><p>让负责人及时处理即将到期的面试任务。</p></div>
        </header>
        <div className="iv-setting-rules">
          <label><span><b>面试开始提醒</b><small>默认提前 30 分钟</small></span><input type="checkbox" defaultChecked /></label>
          <label><span><b>未提交反馈提醒</b><small>结束后 2 小时提醒</small></span><input type="checkbox" defaultChecked /></label>
          <label><span><b>负责人缺失提醒</b><small>创建后立即通知 HRBP</small></span><input type="checkbox" defaultChecked /></label>
        </div>
      </article>
    </section>
  );
}
