import { BookOpen, CircleAlert, ExternalLink } from "lucide-react";


function checkpointPractice(checkpoint) {
  const practice = checkpoint?.practice;
  if (Array.isArray(practice)) return practice.filter(Boolean).join("\n");
  return practice || checkpoint?.goal || "按当前检查点要求完成实践。";
}


export default function ExecutionCard({ card }) {
  if (!card?.current_checkpoint) return null;
  const checkpoint = card.current_checkpoint;
  const theory = Array.isArray(card.theory) ? card.theory : [];
  return (
    <section className="execution-card" aria-labelledby="current-checkpoint-title">
      <div className="execution-heading">
        <div>
          <p className="eyebrow">{card.title}</p>
          <h2 id="current-checkpoint-title">{checkpoint.title}</h2>
        </div>
        <span className="checkpoint-position">
          {card.checkpoint_position || 1} / {card.checkpoint_count || 1}
        </span>
      </div>

      <div className="execution-section">
        <h3>当前实践</h3>
        <p className="practice-copy">{checkpointPractice(checkpoint)}</p>
      </div>

      <div className="execution-section">
        <h3>理论状态</h3>
        {theory.length ? (
          <ul className="theory-list">
            {theory.map((topic) => (
              <li key={topic.topic_id}>
                <BookOpen aria-hidden="true" size={17} />
                <div>
                  <a href={topic.url} target="_blank" rel="noreferrer">
                    {topic.title}<ExternalLink aria-hidden="true" size={14} />
                  </a>
                  <span>{topic.topic_studied ? "理论已学习" : "理论未确认"} · 已答 {topic.answered_exercises || 0} 题</span>
                </div>
              </li>
            ))}
          </ul>
        ) : (
          <p className="muted-row"><CircleAlert aria-hidden="true" size={17} />当前检查点没有理论明细</p>
        )}
      </div>
    </section>
  );
}
