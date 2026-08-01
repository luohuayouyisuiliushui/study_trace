const PHASE_STATUS_LABELS = {
  in_progress: "进行中",
  completed: "已完成",
  approved: "已批准",
  awaiting_approval: "待人工批准",
  reapproval_required: "需重新批准",
};

const BLOCKED_KEYS = new Set(["tasks", "task_states", "checklist"]);


function numericFact(value) {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}


function prohibitedKey(key) {
  const normalized = key.toLowerCase();
  if (BLOCKED_KEYS.has(normalized) || normalized.includes("checklist")) return true;
  if (["progress", "overall_progress"].includes(normalized)) return true;
  if (/(?:_percentage|_percent|_pct)$/.test(normalized)) return true;
  return normalized.startsWith("weekly_") && /(checkpoint|quota|target)/.test(normalized);
}


export function planSummary(plan) {
  const source = plan && typeof plan === "object" ? plan : {};
  const phase = source.current_phase && typeof source.current_phase === "object"
    ? source.current_phase
    : {};
  const phaseId = phase.id ?? source.current_phase;
  const phaseTwo = source.phase_two && typeof source.phase_two === "object" ? source.phase_two : {};
  const approvalLabel = typeof phaseTwo.manual_approval === "boolean"
    ? (phaseTwo.manual_approval ? "已人工批准" : "未人工批准")
    : "未记录";
  return {
    version: source.plan_version ?? "未记录",
    phaseName: phase.name || (phaseId === null || phaseId === undefined ? "未记录" : `第 ${phaseId} 阶段`),
    phaseStatus: PHASE_STATUS_LABELS[phase.status] || phase.status || "未记录",
    requiredDone: numericFact(phaseTwo.tasks_done),
    requiredTotal: numericFact(phaseTwo.tasks_total),
    approvalLabel,
  };
}


export function safePlanDetails(value) {
  if (Array.isArray(value)) return value.map((item) => safePlanDetails(item));
  if (!value || typeof value !== "object") return value;
  return Object.fromEntries(
    Object.entries(value)
      .filter(([key]) => !prohibitedKey(key))
      .map(([key, item]) => [key, safePlanDetails(item)]),
  );
}
