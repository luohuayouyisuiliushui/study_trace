const OUTCOME_LABELS = {
  done: "已完成",
  partial: "部分完成",
  deferred: "已延期",
  blocked: "已阻塞",
};

const STATE_LABELS = {
  ...OUTCOME_LABELS,
  passed: "已通过",
  failed: "未通过",
  not_passed: "未通过",
  independent: "独立完成",
  supported: "有支持",
  unverified: "未验证",
  due: "待复习",
  reinforcement: "待强化",
  none: "无",
  running: "进行中",
  paused: "已暂停",
  idle: "未开始",
  stopped: "已结束",
  in_progress: "进行中",
  completed: "已完成",
  ready: "可执行",
  ok: "正常",
};


export function displayLabel(value, labels = STATE_LABELS) {
  if (value === null || value === undefined || value === "") return "未记录";
  return labels[value] || String(value);
}


export function outcomeLabel(value) {
  return displayLabel(value, OUTCOME_LABELS);
}


export function statusTone(value) {
  if (["passed", "done", "completed", "ok", true].includes(value)) return "success";
  if (["failed", "blocked", "error", false].includes(value)) return "danger";
  if (["not_passed", "partial", "deferred", "unverified", "due", "reinforcement"].includes(value)) return "warning";
  if (["running", "active", "in_progress", "ready"].includes(value)) return "info";
  return "neutral";
}


export function stateLabel(value) {
  return displayLabel(value, STATE_LABELS);
}
