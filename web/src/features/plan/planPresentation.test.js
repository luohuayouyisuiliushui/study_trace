import { expect, it } from "vitest";

import { planSummary, safePlanDetails } from "./planPresentation";


it("summarizes server-provided phase facts without calculating a percentage", () => {
  const summary = planSummary({
    plan_version: "v7",
    current_phase: { id: 2, name: "Linux 并发与网络编程核心", status: "in_progress" },
    phase_two: { tasks_done: 0, tasks_total: 33, manual_approval: false },
  });

  expect(summary).toEqual({
    version: "v7",
    phaseName: "Linux 并发与网络编程核心",
    phaseStatus: "进行中",
    requiredDone: 0,
    requiredTotal: 33,
    approvalLabel: "未人工批准",
  });
  expect(summary).not.toHaveProperty("percentage");
});


it("removes task lists, percentages, and weekly quota structures from display details", () => {
  const source = {
    plan_version: "v7",
    overall_progress: 42,
    current_phase: { id: 2, progress: 10, exit_criteria: ["人工验收"] },
    phase_two: {
      tasks: { a: "done" },
      task_states: { a: { complete: true } },
      tasks_done: 0,
      tasks_total: 33,
    },
    weekly_checkpoints: { done: 1, target: 5 },
    checklist: ["一", "二"],
  };

  const serialized = JSON.stringify(safePlanDetails(source));
  for (const prohibited of ["tasks", "task_states", "overall_progress", "progress", "weekly_checkpoints", "checklist"]) {
    expect(serialized).not.toContain(`"${prohibited}"`);
  }
  expect(serialized).toContain('"tasks_done":0');
  expect(source.phase_two.tasks).toEqual({ a: "done" });
});
