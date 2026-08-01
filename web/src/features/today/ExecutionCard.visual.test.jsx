import "@testing-library/jest-dom/vitest";

import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";

import ExecutionCard from "./ExecutionCard";


it("renders independent action dimensions as localized semantic statuses", () => {
  render(<ExecutionCard card={{
    id: "phase2-t0-01",
    title: "create/join 最小生命周期",
    execution_model: "task-capability-v1",
    current_action: "独立重写最小程序",
    theory_state: "not_passed",
    practice_state: "unverified",
    review_state: "none",
    theory: [],
  }} />);

  expect(screen.getByText("理论未通过")).toHaveAttribute("data-tone", "warning");
  expect(screen.getByText("实践未验证")).toHaveAttribute("data-tone", "warning");
  expect(screen.getByText("复习无")).toHaveAttribute("data-tone", "neutral");
  expect(screen.queryByText("not_passed")).not.toBeInTheDocument();
  expect(screen.queryByText("unverified")).not.toBeInTheDocument();
});
