import "@testing-library/jest-dom/vitest";

import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";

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
