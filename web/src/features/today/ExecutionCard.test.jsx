import "@testing-library/jest-dom/vitest";

import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";

import ExecutionCard from "./ExecutionCard";


it("renders only the server-selected current checkpoint", () => {
  render(<ExecutionCard card={{
    title: "任务",
    checkpoint_position: 1,
    checkpoint_count: 2,
    current_checkpoint: { id: "cp01", title: "当前检查点", practice: "只做这一项" },
    next_checkpoint: { id: "cp02", title: "相邻检查点" },
    theory: [],
  }} />);

  expect(screen.getByRole("heading", { name: "当前检查点" })).toBeVisible();
  expect(screen.queryByText("相邻检查点")).not.toBeInTheDocument();
});


it("uses server-backed entry actions instead of browser-supplied targets", async () => {
  const onOpenTheory = vi.fn();
  const onOpenWorkspace = vi.fn();
  const onOpenJoplin = vi.fn();
  const user = userEvent.setup();
  render(<ExecutionCard
    card={{
      title: "任务",
      checkpoint_position: 1,
      checkpoint_count: 1,
      current_checkpoint: { id: "cp01", title: "当前检查点" },
      theory: [{ topic_id: "topic-1", title: "多线程编程", topic_studied: false }],
    }}
    onOpenTheory={onOpenTheory}
    onOpenWorkspace={onOpenWorkspace}
    onOpenJoplin={onOpenJoplin}
  />);

  await user.click(screen.getByRole("button", { name: "打开理论：多线程编程" }));
  await user.click(screen.getByRole("button", { name: "打开工作目录" }));
  await user.click(screen.getByRole("button", { name: "打开 Joplin 笔记" }));

  expect(onOpenTheory).toHaveBeenCalledWith("topic-1");
  expect(onOpenWorkspace).toHaveBeenCalledWith();
  expect(onOpenJoplin).toHaveBeenCalledWith();
  expect(screen.queryByRole("link", { name: /多线程编程/ })).not.toBeInTheDocument();
});


it("renders a capability action with discrete evidence states instead of checkpoint quota", () => {
  render(<ExecutionCard card={{
    id: "phase2-t0-01",
    task_id: "phase2-t0-01",
    title: "create/join 最小生命周期",
    execution_model: "task-capability-v1",
    action_id: "task:phase2-t0-01:r2:capability-gate",
    current_action: "独立重写最小 create/join 程序",
    focus_step: { id: "phase2-t0-01-cp04", title: "严格运行三次" },
    theory_state: "passed",
    practice_state: "unverified",
    review_state: "none",
    theory: [],
  }} />);

  expect(screen.getByRole("heading", { name: "独立重写最小 create/join 程序" })).toBeVisible();
  expect(screen.getByText("实践未验证")).toBeVisible();
  expect(screen.queryByText(/1 \/ 5/)).not.toBeInTheDocument();
});


it("shows the relearning path when quick revalidation theory is not passed", () => {
  render(<ExecutionCard card={{
    id: "phase2-t0-01",
    title: "create/join 最小生命周期",
    execution_model: "task-capability-v1",
    entry_policy: "quick-revalidation-v1",
    current_action: "闭卷解释生命周期并独立重写",
    theory_state: "not_passed",
    practice_state: "unverified",
    review_state: "none",
    theory: [],
  }} />);

  expect(screen.getByRole("heading", { name: "不记得生命周期时" })).toBeVisible();
  expect(screen.getByText(/先保留理论“未通过”，不要确认完成/)).toBeVisible();
  expect(screen.getByText(/记录不会的点和纠正结果/)).toBeVisible();
  expect(screen.getByText(/重新闭卷口述并独立实践/)).toBeVisible();
});
