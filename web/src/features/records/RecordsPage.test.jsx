import "@testing-library/jest-dom/vitest";

import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";

import RecordsPage from "./RecordsPage";


function makeClient(recordOverrides = {}) {
  const history = {
    records: [{
      record_id: "record-1",
      type: "study",
      date: "2026-08-01",
      content: "线程复验",
      authority: "confirmed_closeout_v1",
      checkpoint_id: "phase2-t0-01-cp01",
      outcome_summary: "完成旧结果复验",
      ...recordOverrides,
    }],
    audit_events: [{ type: "record_correction", record_id: "event-1", target_record_id: "record-1", reason: "补充说明" }],
  };
  return {
    request: vi.fn(async (path, options = {}) => {
      if (path === "/api/v1/records" && !options.method) return { data: history, etag: '"records-1"' };
      if (path === "/api/v1/records/log") return { data: { record: { record_id: "record-2" } }, etag: '"records-2"' };
      if (path === "/api/v1/records/checkin/preview") {
        const answers = options.body?.answers || {};
        if (!answers.type) return { data: { questions: [{ key: "type", prompt: "学习还是休息？", required: true, choices: ["study", "rest"] }], review: { ready: false } } };
        if (!answers.content) return { data: { questions: [{ key: "content", prompt: "实际做了什么？", required: true, choices: [] }], review: { ready: false } } };
        return { data: { questions: [], review: { ready: true, record: { type: "study", content: answers.content }, warnings: [] } } };
      }
      if (path === "/api/v1/records/checkin") return { data: { record: { record_id: "record-3" } }, etag: '"records-3"' };
      if (path === "/api/v1/records/record-1/corrections") return { data: { event: { record_id: "event-2" } }, etag: '"records-2"' };
      if (path === "/api/v1/records/record-1/revocations") return { data: { event: { record_id: "event-3" } }, etag: '"records-3"' };
      if (path === "/api/v1/records/export") return { data: { download: "study_records.csv" }, etag: null };
      throw new Error(`${path} ${options.method || "GET"}`);
    }),
  };
}


it("saves ordinary records without phase-two authority and exposes append-only history", async () => {
  const client = makeClient();
  const user = userEvent.setup();
  render(<RecordsPage client={client} />);
  expect(await screen.findByText("线程复验")).toBeVisible();
  expect(screen.getByText("补充说明")).toBeVisible();

  await user.type(screen.getByRole("textbox", { name: "学习内容" }), "普通学习记录");
  await user.click(screen.getByRole("checkbox", { name: "确认追加普通记录" }));
  await user.click(screen.getByRole("button", { name: "保存普通记录" }));

  const call = client.request.mock.calls.find(([path]) => path === "/api/v1/records/log");
  expect(call[1]).toEqual(expect.objectContaining({ method: "POST", etag: '"records-1"' }));
  for (const forbidden of ["authority", "taskId", "checkpointId", "checkpointResults", "sessionId", "theoryGatePassed"]) {
    expect(call[1].body).not.toHaveProperty(forbidden);
  }
  expect(call[1].body.confirmed).toBe(true);
});


it("presents localized record summaries and correction tools in the context column", async () => {
  const client = makeClient({
    outcome: "partial",
    duration_hours: 1.5,
    support_level: "查文档",
  });
  const user = userEvent.setup();
  render(<RecordsPage client={client} />);

  expect(await screen.findByText("部分完成", { selector: ".status-badge" })).toHaveAttribute("data-tone", "warning");
  expect(screen.getAllByText(/record-1/)[0]).toBeVisible();
  expect(screen.getByText("partial")).not.toBeVisible();

  const context = screen.getByRole("region", { name: "记录历史" }).closest(".records-context");
  expect(context).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "纠正 record-1" }));
  expect(context).toContainElement(screen.getByRole("heading", { name: "追加更正" }));
});


it("runs guided checkin questions and saves only its reviewed draft", async () => {
  const client = makeClient();
  const user = userEvent.setup();
  render(<RecordsPage client={client} />);
  await screen.findByText("线程复验");

  await user.click(screen.getByRole("button", { name: "引导式记录" }));
  expect(await screen.findByText("学习还是休息？")).toBeVisible();
  await user.selectOptions(screen.getByLabelText("当前回答"), "study");
  await user.click(screen.getByRole("button", { name: "提交回答" }));
  expect(await screen.findByText("实际做了什么？")).toBeVisible();
  await user.type(screen.getByLabelText("当前回答"), "完成线程复验");
  await user.click(screen.getByRole("button", { name: "提交回答" }));

  expect(await screen.findByText("引导式草稿")).toBeVisible();
  expect(screen.getByText("完成线程复验")).toBeVisible();
  const save = screen.getByRole("button", { name: "保存引导式记录" });
  expect(save).toBeDisabled();
  await user.click(screen.getByRole("checkbox", { name: "确认保存引导式草稿" }));
  await user.click(save);

  expect(client.request).toHaveBeenCalledWith("/api/v1/records/checkin", {
    method: "POST",
    etag: '"records-1"',
    body: { answers: { type: "study", content: "完成线程复验" }, confirmed: true },
  });
});


it("submits allowlisted corrections and typed closeout revocations", async () => {
  const client = makeClient();
  const user = userEvent.setup();
  render(<RecordsPage client={client} />);
  await screen.findByText("线程复验");

  await user.click(screen.getByRole("button", { name: "纠正 record-1" }));
  await user.type(screen.getByRole("textbox", { name: "更正值" }), "更准确的总结");
  await user.type(screen.getByRole("textbox", { name: "更正原因" }), "事实更正");
  expect(screen.getByRole("button", { name: "追加更正" })).toBeDisabled();
  await user.click(screen.getByRole("checkbox", { name: "确认追加更正" }));
  await user.click(screen.getByRole("button", { name: "追加更正" }));
  expect(client.request).toHaveBeenCalledWith("/api/v1/records/record-1/corrections", {
    method: "POST",
    etag: '"records-1"',
    body: { changes: { outcome_summary: "更准确的总结" }, reason: "事实更正", confirmed: true },
  });
  expect(screen.queryByRole("button", { name: "撤销 record-1" })).not.toBeInTheDocument();
});


it("filters history and parses typed ordinary-record corrections", async () => {
  const client = makeClient({ authority: undefined });
  const user = userEvent.setup();
  render(<RecordsPage client={client} />);
  await screen.findByText("线程复验");

  await user.type(screen.getByRole("searchbox", { name: "筛选记录" }), "不存在");
  expect(screen.queryByText("线程复验")).not.toBeInTheDocument();
  await user.clear(screen.getByRole("searchbox", { name: "筛选记录" }));

  await user.click(screen.getByRole("button", { name: "纠正 record-1" }));
  await user.selectOptions(screen.getByLabelText("更正字段"), "blocks");
  await user.type(screen.getByLabelText("更正值"), "2, 4");
  await user.type(screen.getByLabelText("更正原因"), "补齐学习块");
  await user.click(screen.getByRole("checkbox", { name: "确认追加更正" }));
  await user.click(screen.getByRole("button", { name: "追加更正" }));

  expect(client.request).toHaveBeenCalledWith("/api/v1/records/record-1/corrections", expect.objectContaining({
    body: { changes: { blocks: [2, 4] }, reason: "补齐学习块", confirmed: true },
  }));
});


it("keeps ordinary form values after a 409 and retries with the refreshed ETag", async () => {
  const conflict = Object.assign(new Error("记录已在其他窗口更新"), { status: 409 });
  let historyRead = 0;
  let saveAttempt = 0;
  const client = {
    request: vi.fn(async (path) => {
      if (path === "/api/v1/records") {
        historyRead += 1;
        return { data: { records: [], audit_events: [] }, etag: `"records-${historyRead}"` };
      }
      if (path === "/api/v1/records/log") {
        saveAttempt += 1;
        if (saveAttempt === 1) throw conflict;
        return { data: { record: { record_id: "record-retry" } }, etag: '"records-3"' };
      }
      throw new Error(path);
    }),
  };
  const user = userEvent.setup();
  render(<RecordsPage client={client} />);
  await screen.findByText("暂无匹配记录");

  await user.type(screen.getByRole("textbox", { name: "学习内容" }), "保留后重试");
  await user.click(screen.getByRole("checkbox", { name: "确认追加普通记录" }));
  await user.click(screen.getByRole("button", { name: "保存普通记录" }));

  expect(await screen.findByRole("textbox", { name: "学习内容" })).toHaveValue("保留后重试");
  await user.click(screen.getByRole("button", { name: "保存普通记录" }));

  const writes = client.request.mock.calls.filter(([path]) => path === "/api/v1/records/log");
  expect(writes[0][1].etag).toBe('"records-1"');
  expect(writes[1][1].etag).toBe('"records-2"');
});
