import { BookOpen, CircleAlert, ExternalLink, FolderOpen, NotebookPen } from "lucide-react";

import { StatusBadge } from "../shared/WorkspaceUI";

function checkpointPractice(checkpoint) {
  const practice = checkpoint?.practice;
  if (Array.isArray(practice)) return practice.filter(Boolean).join("\n");
  return practice || checkpoint?.goal || "按当前检查点要求完成实践。";
}


export default function ExecutionCard({
  card,
  onOpenTheory = () => {},
  onOpenWorkspace = () => {},
  onOpenJoplin = () => {},
  actionBusy = false,
  actionMessage = "",
}) {
  if (!card) return null;
  const capability = card.execution_model === "task-capability-v1" || !card.current_checkpoint;
  const checkpoint = card.current_checkpoint;
  const theory = Array.isArray(card.theory) ? card.theory : [];
  const actionTitle = capability
    ? (card.current_action || card.title || "当前动作")
    : checkpoint.title;
  const focusStep = card.focus_step || checkpoint;
  const showRevalidationRecovery = capability
    && card.entry_policy === "quick-revalidation-v1"
    && card.theory_state !== "passed";
  return (
    <section className="execution-card" aria-labelledby="current-action-title">
      <div className="execution-heading">
        <div>
          <p className="eyebrow">{card.title}</p>
          <h2 id="current-action-title">{actionTitle}</h2>
        </div>
        {capability ? (
          <span className="checkpoint-position">{card.kind === "reinforcement" ? "强化" : card.kind === "review" ? "复习" : "当前动作"}</span>
        ) : (
          <span className="checkpoint-position">
            {card.checkpoint_position || 1} / {card.checkpoint_count || 1}
          </span>
        )}
      </div>

      <div className="execution-section">
        <h3>{capability ? "动作状态" : "当前实践"}</h3>
        {capability ? (
          <div className="action-state-list" aria-label="动作状态">
            <StatusBadge
              value={card.theory_state}
              label={`理论${({ passed: "已通过", not_passed: "未通过" })[card.theory_state] || "未确认"}`}
            />
            <StatusBadge
              value={card.practice_state}
              label={`实践${({ independent: "独立", supported: "有支持", unverified: "未验证" })[card.practice_state] || "未确认"}`}
            />
            <StatusBadge
              value={card.review_state}
              label={`复习${({ due: "到期", reinforcement: "强化", none: "无" })[card.review_state] || "未确认"}`}
            />
          </div>
        ) : (
          <p className="practice-copy">{checkpointPractice(checkpoint)}</p>
        )}
        {capability && focusStep ? (
          <p className="muted-row">动作来源：{focusStep.title || focusStep.id}</p>
        ) : null}
      </div>

      {showRevalidationRecovery ? (
        <div className="execution-section revalidation-guidance">
          <h3>不记得生命周期时</h3>
          <p>先保留理论“未通过”，不要确认完成。</p>
          <ol>
            <li>记录不会的点和纠正结果。</li>
            <li>打开指定理论材料，针对 create、run、join、reclaim 完整重学。</li>
            <li>不看笔记重新闭卷口述并独立实践；两项都通过后再收尾。</li>
          </ol>
        </div>
      ) : null}

      <div className="execution-section">
        <h3>任务入口</h3>
        <div className="entry-actions">
          <button className="button button-secondary" type="button" disabled={actionBusy} onClick={() => onOpenWorkspace()}>
            <FolderOpen aria-hidden="true" size={17} />打开工作目录
          </button>
          <button className="button button-secondary" type="button" disabled={actionBusy} onClick={() => onOpenJoplin()}>
            <NotebookPen aria-hidden="true" size={17} />打开 Joplin 笔记
          </button>
        </div>
        {actionMessage ? (
          <p className="entry-action-status" role="status" aria-label="本地入口已打开">{actionMessage}</p>
        ) : null}
      </div>

      <div className="execution-section">
        <h3>理论状态</h3>
        {theory.length ? (
          <ul className="theory-list">
            {theory.map((topic) => (
              <li key={topic.topic_id}>
                <BookOpen aria-hidden="true" size={17} />
                <div>
                  <button
                    className="theory-action"
                    type="button"
                    aria-label={`打开理论：${topic.title}`}
                    disabled={actionBusy}
                    onClick={() => onOpenTheory(topic.topic_id)}
                  >
                    {topic.title}<ExternalLink aria-hidden="true" size={14} />
                  </button>
                  <span>{topic.topic_studied ? "理论已学习" : "理论未确认"} · 已答 {topic.answered_exercises || 0} 题</span>
                </div>
              </li>
            ))}
          </ul>
        ) : (
          <p className="muted-row"><CircleAlert aria-hidden="true" size={17} />当前动作没有理论明细</p>
        )}
      </div>
    </section>
  );
}
