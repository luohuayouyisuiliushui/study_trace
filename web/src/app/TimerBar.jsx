import { Clock3, Pause, Play } from "lucide-react";


export default function TimerBar({ state = "idle", elapsed = "00:00:00" }) {
  const active = state === "running";
  return (
    <div
      className="timer-bar"
      data-testid="timer-bar"
      aria-label="学习计时器"
      style={{
        position: "fixed",
        minHeight: "var(--timer-height)",
      }}
    >
      <div className="timer-identity">
        <Clock3 aria-hidden="true" size={18} />
        <span className="timer-label">当前计时</span>
        <strong className="timer-value">{elapsed}</strong>
      </div>
      <span className={`timer-state timer-state-${state}`}>
        {active ? "进行中" : state === "paused" ? "已暂停" : "未开始"}
      </span>
      <button
        className="icon-button"
        type="button"
        title={active ? "暂停计时" : "开始计时"}
        aria-label={active ? "暂停计时" : "开始计时"}
        disabled
      >
        {active ? <Pause aria-hidden="true" size={18} /> : <Play aria-hidden="true" size={18} />}
      </button>
    </div>
  );
}
