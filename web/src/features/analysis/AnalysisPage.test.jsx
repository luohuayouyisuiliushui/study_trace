import "@testing-library/jest-dom/vitest";

import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";

import AnalysisPage from "./AnalysisPage";


it("loads every analysis view and exposes generated report downloads", async () => {
  let exportsCalls = 0;
  const client = {
    request: vi.fn(async (path) => {
      const payloads = {
        "/api/v1/analysis/overview": { total_records: 4, study_streak: 2 },
        "/api/v1/analysis/weekly": { this_week: { total_hours: 3 }, last_week: { total_hours: 2 } },
        "/api/v1/analysis/monthly": { this_month: { total_hours: 8 }, last_month: { total_hours: 7 } },
        "/api/v1/analysis/trends": { weekly_trend: [{ label: "本周", total_hours: 3 }] },
        "/api/v1/analysis/summary": { generated_at: "now", all_records: { total_records: 4 } },
        "/api/v1/analysis/report": { download: "study_report.md" },
        "/api/v1/exports": { exports: exportsCalls++ ? [{ name: "older_report.md", kind: "markdown", size: 120 }, { name: "study_report.md", kind: "markdown", size: 240 }] : [{ name: "older_report.md", kind: "markdown", size: 120 }] },
      };
      return { data: payloads[path], etag: null };
    }),
  };
  const user = userEvent.setup();
  render(<AnalysisPage client={client} />);
  expect(await screen.findByText("total_records")).toBeVisible();
  expect(await screen.findByRole("link", { name: "下载 older_report.md" })).toHaveAttribute("href", "/api/v1/exports/older_report.md");

  for (const name of ["周对比", "月对比", "趋势"]) {
    await user.click(screen.getByRole("tab", { name }));
  }
  await user.click(screen.getByRole("button", { name: "生成摘要" }));
  await user.click(screen.getByRole("button", { name: "生成报告" }));

  expect(await screen.findByRole("link", { name: "下载 study_report.md" })).toHaveAttribute(
    "href",
    "/api/v1/exports/study_report.md",
  );
  expect(client.request.mock.calls.filter(([path]) => path === "/api/v1/exports")).toHaveLength(2);
  for (const path of ["weekly", "monthly", "trends", "summary", "report"]) {
    expect(client.request.mock.calls.some(([called]) => called.endsWith(`/${path}`))).toBe(true);
  }
});
