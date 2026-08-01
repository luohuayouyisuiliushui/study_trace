import "@testing-library/jest-dom/vitest";

import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";

import { ComparisonBars, MetricGrid, TrendChart } from "./AnalysisVisuals";


it("renders peer metrics without nested cards", () => {
  const { container } = render(<MetricGrid metrics={[
    { key: "total_records", label: "有效记录", value: 4, unit: "条" },
    { key: "study_streak", label: "连续学习", value: 2, unit: "天" },
  ]} />);

  expect(screen.getByText("4")).toBeVisible();
  expect(screen.getByText("连续学习")).toBeVisible();
  expect(container.querySelectorAll(".metric-grid > .metric-item")).toHaveLength(2);
});


it("prints both sides of each comparison", () => {
  render(<ComparisonBars metrics={[
    { key: "total_hours", label: "学习时长", current: 3, previous: 2, unit: "小时" },
  ]} currentLabel="本周" previousLabel="上周" />);

  expect(screen.getByText("本周 3 小时")).toBeVisible();
  expect(screen.getByText("上周 2 小时")).toBeVisible();
});


it("renders an accessible trend with a visible value summary", () => {
  render(<TrendChart points={[{ label: "本周", value: 3 }]} />);

  expect(screen.getByRole("img", { name: "学习时长趋势" })).toBeVisible();
  expect(screen.getByText("学习时长趋势")).toBeInTheDocument();
  expect(screen.getByText("本周 3 小时")).toBeVisible();
});


it("uses an empty state instead of an empty SVG", () => {
  const { container } = render(<TrendChart points={[]} />);

  expect(screen.getByRole("status", { name: "暂无趋势数据" })).toBeVisible();
  expect(container.querySelector("svg")).not.toBeInTheDocument();
});
