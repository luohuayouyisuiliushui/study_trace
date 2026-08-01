import "@testing-library/jest-dom/vitest";

import { render, screen } from "@testing-library/react";
import { CircleCheck } from "lucide-react";
import { expect, it } from "vitest";

import {
  EmptyState,
  PageHeader,
  StatusBadge,
  TechnicalDetails,
} from "./WorkspaceUI";


it("renders localized semantic status without hiding the raw value", () => {
  render(<StatusBadge value="partial" />);

  expect(screen.getByText("部分完成")).toHaveAttribute("data-tone", "warning");
  expect(screen.getByText("部分完成")).toHaveAttribute("data-raw-value", "partial");
});


it("renders a compact page header with actions and metadata", () => {
  render(
    <PageHeader
      eyebrow="有效记录投影"
      title="分析"
      meta="25 条记录"
      actions={<button type="button">生成报告</button>}
    />,
  );

  expect(screen.getByRole("heading", { name: "分析" })).toBeVisible();
  expect(screen.getByText("25 条记录")).toBeVisible();
  expect(screen.getByRole("button", { name: "生成报告" })).toBeVisible();
});


it("keeps technical identifiers available behind a disclosure", () => {
  render(<TechnicalDetails value={{ task_id: "phase2-t0-01" }} />);

  expect(screen.getByText("技术详情")).toBeVisible();
  expect(screen.getByText("task_id")).toBeInTheDocument();
  expect(screen.getByText("phase2-t0-01")).toBeInTheDocument();
});


it("renders distinct empty state copy", () => {
  render(
    <EmptyState
      icon={CircleCheck}
      title="暂无到期复习"
      detail="完成当前动作后再刷新。"
    />,
  );

  expect(screen.getByRole("status", { name: "暂无到期复习" })).toBeVisible();
  expect(screen.getByText("完成当前动作后再刷新。")).toBeVisible();
});
