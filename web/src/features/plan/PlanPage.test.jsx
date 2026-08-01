import "@testing-library/jest-dom/vitest";

import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";

import PlanPage from "./PlanPage";


it("covers syllabus, plan integrity/export, and explicitly confirmed reviews", async () => {
  let reviews = [
    {
      id: "review:record-1:theory:s2",
      source_record_id: "record-1",
      interval_days: 7,
      due_date: "2026-08-01",
      dimension: "theory",
      stage: 2,
      kind: "review",
    },
    { source_record_id: "record-2", interval_days: 30, due_date: "2026-08-01" },
  ];
  const client = {
    request: vi.fn(async (path, options = {}) => {
      if (path === "/api/v1/analysis/syllabus") return { data: { title: "知识树" }, etag: null };
      if (path === "/api/v1/plan") return { data: {
        plan_version: "v7",
        current_phase: { id: 2, name: "Linux 并发与网络编程核心", status: "in_progress", progress: 10 },
        overall_progress: 42,
        phase_two: { tasks_done: 0, tasks_total: 33, manual_approval: false, tasks: { "phase2-t0-01": "unverified" } },
        weekly_checkpoints: { done: 0, target: 5 },
      }, etag: null };
      if (path === "/api/v1/reviews" && !options.method) return { data: { reviews }, etag: null };
      if (path === "/api/v1/records") return { data: { records: [], audit_events: [] }, etag: '"records"' };
      if (path === "/api/v1/plan/check") return { data: { ok: true, issues: [] }, etag: null };
      if (path === "/api/v1/plan/export") return { data: { download: "plan.md" }, etag: null };
      if (path === "/api/v1/reviews" && options.method === "POST") { reviews = reviews.slice(1); return { data: { record: { record_id: "review-1" } }, etag: '"records-2"' }; }
      throw new Error(`${path} ${options.method || "GET"}`);
    }),
  };
  const user = userEvent.setup();
  render(<PlanPage client={client} />);
  expect(await screen.findByRole("heading", { name: "知识树" })).toBeVisible();
  expect(screen.getByText("已确认 0 / 33")).toBeVisible();
  expect(document.body).not.toHaveTextContent("%");
  expect(document.body).not.toHaveTextContent("检查清单");
  expect(document.body).not.toHaveTextContent("每周配额");
  expect(screen.getByRole("heading", { name: "自适应复习队列" })).toBeVisible();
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
      dimension: "theory",
      stage: 2,
      actionKind: "review",
      result: "passed",
      evidence: ["闭卷复述通过"],
      confirmed: true,
    },
  });
  expect(await screen.findByText("record-2")).toBeVisible();
  expect(screen.getByRole("textbox", { name: "复习证据" })).toHaveValue("");
  expect(screen.getByRole("checkbox", { name: "确认追加复习记录" })).not.toBeChecked();
  expect(screen.getByRole("button", { name: "保存复习" })).toBeDisabled();
});


it("offers all four review outcomes including partial and deferred", async () => {
  let submitted = null;
  const client = {
    request: vi.fn(async (path, options = {}) => {
      if (path === "/api/v1/analysis/syllabus") return { data: { title: "知识树" }, etag: null };
      if (path === "/api/v1/plan") return { data: {
        plan_version: "v7",
        current_phase: { id: 2, name: "x", status: "in_progress" },
        phase_two: { manual_approval: false },
      }, etag: null };
      if (path === "/api/v1/reviews" && !options.method) return { data: { reviews: [{
        id: "review:record-1:theory:s0",
        source_record_id: "record-1",
        interval_days: 1,
        due_date: "2026-08-02",
        dimension: "theory",
        stage: 0,
        kind: "review",
      }] }, etag: null };
      if (path === "/api/v1/records") return { data: { records: [], audit_events: [] }, etag: '"records"' };
      if (path === "/api/v1/reviews" && options.method === "POST") { submitted = options.body; return { data: { record: {} }, etag: '"r2"' }; }
      throw new Error(`${path} ${options.method || "GET"}`);
    }),
  };
  const user = userEvent.setup();
  render(<PlanPage client={client} />);
  const select = await screen.findByRole("combobox", { name: "复习结果" });
  expect(select).toHaveValue("passed");
  expect(screen.getByRole("option", { name: "通过" })).toBeInTheDocument();
  expect(screen.getByRole("option", { name: "未通过" })).toBeInTheDocument();
  expect(screen.getByRole("option", { name: "部分通过" })).toBeInTheDocument();
  expect(screen.getByRole("option", { name: "延后" })).toBeInTheDocument();

  await user.selectOptions(select, "deferred");
  await user.type(screen.getByRole("textbox", { name: "复习证据" }), "延后复习");
  await user.click(screen.getByRole("checkbox", { name: "确认追加复习记录" }));
  await user.click(screen.getByRole("button", { name: "保存复习" }));
  expect(submitted.result).toBe("deferred");
});
