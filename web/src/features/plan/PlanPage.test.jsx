import "@testing-library/jest-dom/vitest";

import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";

import PlanPage from "./PlanPage";


it("covers syllabus, plan integrity/export, and explicitly confirmed reviews", async () => {
  const client = {
    request: vi.fn(async (path, options = {}) => {
      if (path === "/api/v1/analysis/syllabus") return { data: { title: "知识树" }, etag: null };
      if (path === "/api/v1/plan") return { data: { plan_version: "v7", current_phase: 2 }, etag: null };
      if (path === "/api/v1/reviews") return { data: { reviews: [{ source_record_id: "record-1", interval_days: 7, due_date: "2026-08-01" }] }, etag: null };
      if (path === "/api/v1/records") return { data: { records: [], audit_events: [] }, etag: '"records"' };
      if (path === "/api/v1/plan/check") return { data: { ok: true, issues: [] }, etag: null };
      if (path === "/api/v1/plan/export") return { data: { download: "plan.md" }, etag: null };
      if (path === "/api/v1/reviews" && options.method === "POST") return { data: { record: { record_id: "review-1" } }, etag: '"records-2"' };
      throw new Error(`${path} ${options.method || "GET"}`);
    }),
  };
  const user = userEvent.setup();
  render(<PlanPage client={client} />);
  expect(await screen.findByText("知识树")).toBeVisible();
  expect(screen.getByText("record-1")).toBeVisible();

  await user.click(screen.getByRole("button", { name: "检查计划镜像" }));
  await user.click(screen.getByRole("button", { name: "导出计划" }));
  expect(await screen.findByRole("link", { name: "下载 plan.md" })).toHaveAttribute("href", "/api/v1/exports/plan.md");

  await user.type(screen.getByRole("textbox", { name: "复习证据" }), "闭卷复述通过");
  await user.click(screen.getByRole("checkbox", { name: "确认追加复习记录" }));
  await user.click(screen.getByRole("button", { name: "保存复习" }));
  expect(client.request).toHaveBeenCalledWith("/api/v1/reviews", {
    method: "POST",
    etag: '"records"',
    body: {
      sourceRecordId: "record-1",
      intervalDays: 7,
      result: "passed",
      evidence: ["闭卷复述通过"],
      confirmed: true,
    },
  });
});
