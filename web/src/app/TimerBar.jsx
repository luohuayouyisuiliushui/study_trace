import { Clock3, Pause, Play, Square } from "lucide-react";

import { StatusBadge } from "../features/shared/WorkspaceUI";


export default function TimerBar({ state = "idle", elapsed = "00:00:00", busy = false, startDisabled = false, onAction }) {
  const active = state === "running";
  const paused = state === "paused";
  const action = active ? "pause" : paused ? "resume" : "start";
  const actionLabel = active ? "暂停计时" : paused ? "继续计时" : "开始计时";
  const stateLabel = active ? "进行中" : paused ? "已暂停" : state === "stopped" ? "已结束" : "未开始";
  return (
    <div
      className="timer-bar"
      data-testid="timer-bar"
      aria-label="学习计时器"
    >
      <div className="timer-identity">
        <Clock3 aria-hidden="true" size={18} />
        <span className="timer-label">当前计时</span>
        <strong className="timer-value">{elapsed}</strong>
      </div>
      <StatusBadge value={state} label={stateLabel} />
      <div className="timer-actions">
        {(active || paused) ? (
          <button className="icon-button" type="button" title="结束计时" aria-label="结束计时" disabled={busy} onClick={() => onAction?.("stop")}>
            <Square aria-hidden="true" size={17} />
          </button>
        ) : null}
        <button className="icon-button" type="button" title={actionLabel} aria-label={actionLabel} disabled={busy || (!active && !paused && startDisabled)} onClick={() => onAction?.(action)}>
          {active ? <Pause aria-hidden="true" size={18} /> : <Play aria-hidden="true" size={18} />}
        </button>
      </div>
    </div>
  );
}
