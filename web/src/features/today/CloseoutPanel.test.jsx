import "@testing-library/jest-dom/vitest";

import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";

import CloseoutPanel from "./CloseoutPanel";


const draft = {
  draft_id: "draft-1",
  outcome: "partial",
  outcome_summary: "",
  blocker: "",
  support_level: null,
  theory_gate_passed: false,
  theory_notes: "",
  questions: ["实际完成了什么？"],
  warnings: [],
};


it("selects AI or local generation without granting completion", async () => {
  const onPrepare = vi.fn().mockResolvedValue(undefined);
  const user = userEvent.setup();
  render(<CloseoutPanel draft={null} onPrepare={onPrepare} onConfirm={vi.fn()} />);

  await user.click(screen.getByRole("button", { name: "生成 AI 草稿" }));
  await user.click(screen.getByRole("button", { name: "生成本地草稿" }));

  expect(onPrepare).toHaveBeenNthCalledWith(1, true);
  expect(onPrepare).toHaveBeenNthCalledWith(2, false);
  expect(screen.queryByText("已写入主记录")).not.toBeInTheDocument();
});


it("requires explicit review confirmation and submits only editable closeout fields", async () => {
  const onConfirm = vi.fn().mockResolvedValue(undefined);
  const user = userEvent.setup();
  render(<CloseoutPanel draft={draft} onPrepare={vi.fn()} onConfirm={onConfirm} />);

  const save = screen.getByRole("button", { name: "确认写入主记录" });
  expect(save).toBeDisabled();
  await user.selectOptions(screen.getByRole("combobox", { name: "结果" }), "done");
  await user.type(screen.getByRole("textbox", { name: "实际完成" }), "完成验证");
  await user.selectOptions(screen.getByRole("combobox", { name: "支持层级" }), "独立");
  await user.click(screen.getByRole("checkbox", { name: "理论题或闭卷口述已纠正并通过" }));
  await user.click(screen.getByRole("checkbox", { name: "我已审阅并确认写入主记录" }));
  await user.click(save);

  expect(onConfirm).toHaveBeenCalledWith({
    confirmed: true,
    outcome: "done",
    outcomeSummary: "完成验证",
    blocker: "",
    supportLevel: "独立",
    theoryGatePassed: true,
    theoryNotes: "",
  });
  const payload = onConfirm.mock.calls[0][0];
  for (const forbidden of ["taskId", "checkpointId", "duration", "session", "sessionId", "evidence", "path", "authority"]) {
    expect(payload).not.toHaveProperty(forbidden);
  }
});


it("submits capability observations without browser-derived outcome", async () => {
  const onConfirm = vi.fn().mockResolvedValue(undefined);
  const user = userEvent.setup();
  render(<CloseoutPanel draft={{
    ...draft,
    schema_version: 2,
    prediction: "",
    observation: "",
    conclusion: "",
    next_action: "",
    generative_help_used: false,
  }} onPrepare={vi.fn()} onConfirm={onConfirm} />);

  expect(screen.queryByRole("combobox", { name: "结果" })).not.toBeInTheDocument();
  await user.type(screen.getByRole("textbox", { name: "实际完成" }), "独立重写并验证");
  await user.type(screen.getByRole("textbox", { name: "运行前预测" }), "输出顺序可变");
  await user.type(screen.getByRole("textbox", { name: "实际观察" }), "三次输出不同");
  await user.type(screen.getByRole("textbox", { name: "最终结论" }), "join 只等待结束");
  await user.selectOptions(screen.getByRole("combobox", { name: "支持层级" }), "独立");
  await user.click(screen.getByRole("checkbox", { name: "理论题或闭卷口述已纠正并通过" }));
  await user.click(screen.getByRole("checkbox", { name: "我已审阅并确认写入主记录" }));
  await user.click(screen.getByRole("button", { name: "确认写入主记录" }));

  const payload = onConfirm.mock.calls[0][0];
  expect(payload).toMatchObject({
    confirmed: true,
    outcomeSummary: "独立重写并验证",
    prediction: "输出顺序可变",
    observation: "三次输出不同",
    conclusion: "join 只等待结束",
    supportLevel: "独立",
    theoryGatePassed: true,
    generativeHelpUsed: false,
  });
  expect(payload).not.toHaveProperty("outcome");
});


it("shows stale-draft recovery and Joplin warning after durable save", () => {
  const { rerender } = render(
    <CloseoutPanel draft={draft} staleDraft onPrepare={vi.fn()} onConfirm={vi.fn()} />,
  );
  expect(screen.getByRole("alert")).toHaveTextContent("草稿已过期，请重新生成");

  rerender(
    <CloseoutPanel
      draft={null}
      receipt={{ record: { record_id: "record-1" }, joplin: { state: "failed", error: "offline" } }}
      onPrepare={vi.fn()}
      onConfirm={vi.fn()}
    />,
  );
  expect(screen.getByText("已写入主记录")).toBeVisible();
  expect(screen.getByRole("alert")).toHaveTextContent("Joplin 同步失败");
});


it("allows a recovered draft to be explicitly discarded", async () => {
  const onDiscard = vi.fn().mockResolvedValue(undefined);
  const user = userEvent.setup();
  render(
    <CloseoutPanel
      draft={draft}
      onPrepare={vi.fn()}
      onConfirm={vi.fn()}
      onDiscard={onDiscard}
    />,
  );

  await user.click(screen.getByRole("button", { name: "丢弃草稿" }));

  expect(onDiscard).toHaveBeenCalledOnce();
});
