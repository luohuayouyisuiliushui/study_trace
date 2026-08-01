import "@testing-library/jest-dom/vitest";

import { act, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import TodayPage from "./TodayPage";


const checkpoint = (id, title) => ({
  id,
  title,
  goal: `完成${title}`,
  practice: `执行${title}`,
  evidence: `evidence/${id}.txt`,
});

const makePlan = (current = checkpoint("task-cp01", "检查点一")) => ({
  state: "ready",
  date: "2026-08-01",
  inputs: { readiness: "normal", stop_at: "22:10" },
  flex_guidance: "闭环当前检查点后再决定。",
  warnings: [],
  cards: [{
    id: "task",
    title: "线程生命周期",
    goal: "解释 join",
    checkpoint_position: current.id.endsWith("01") ? 1 : 2,
    checkpoint_count: 2,
    current_checkpoint: current,
    theory: [],
    closure_contract: { theory_gate_blocked: false },
  }],
});

const missingEvidence = {
  data: { exists: false, text: "", version: '"missing"' },
  etag: '"missing"',
};

function makeClient({ planSequence = [makePlan()], timer } = {}) {
  let planIndex = 0;
  const client = {
    request: vi.fn(async (path, options = {}) => {
      if (path === "/api/v1/daily-plan") {
        const plan = planSequence[Math.min(planIndex, planSequence.length - 1)];
        planIndex += 1;
        return { data: plan, etag: `"plan-${planIndex}"`, status: 200 };
      }
      if (path === "/api/v1/timer") {
        return { data: timer || { state: "idle", elapsed_seconds: 0 }, etag: '"timer-1"' };
      }
      if (path === "/api/v1/evidence") return missingEvidence;
      if (path === "/api/v1/evidence/verification") {
        return { data: { status: "missing", errors: ["证据不存在"] }, etag: null };
      }
      if (path.startsWith("/api/v1/closeout/drafts")) {
        throw new Error(`Unexpected closeout request: ${path}`);
      }
      throw new Error(`Unexpected request: ${path} ${options.method || "GET"}`);
    }),
  };
  return client;
}


describe("Today daily loop", () => {
  beforeEach(() => {
    vi.useRealTimers();
  });

  afterEach(() => {
    vi.restoreAllMocks();
    window.history.replaceState({}, "", "/");
  });

  it("recovers a running timer on load and exposes pause, resume, and stop", async () => {
    const states = {
      pause: { state: "paused", elapsed_seconds: 65 },
      resume: { state: "running", elapsed_seconds: 65, active_started_at: new Date().toISOString() },
      stop: { state: "stopped", elapsed_seconds: 66 },
    };
    const client = makeClient({
      timer: { state: "running", elapsed_seconds: 65, active_started_at: new Date().toISOString() },
    });
    let currentTimer = { state: "running", elapsed_seconds: 65, active_started_at: new Date().toISOString() };
    let currentEtag = '"t1"';
    client.request.mockImplementation(async (path, options = {}) => {
      if (path === "/api/v1/daily-plan") return { data: makePlan(), etag: '"plan"' };
      if (path === "/api/v1/evidence") return missingEvidence;
      if (path === "/api/v1/evidence/verification") return { data: { status: "missing", errors: [] } };
      if (path === "/api/v1/timer" && !options.method) {
        return { data: currentTimer, etag: currentEtag };
      }
      const action = path.split("/").at(-1);
      currentTimer = states[action];
      currentEtag = `"${action}"`;
      return { data: currentTimer, etag: currentEtag };
    });
    const user = userEvent.setup();

    render(<TodayPage client={client} />);
    expect(await screen.findByText("00:01:05")).toBeVisible();

    await user.click(screen.getByRole("button", { name: "暂停计时" }));
    expect(await screen.findByRole("button", { name: "继续计时" })).toBeEnabled();
    await user.click(screen.getByRole("button", { name: "继续计时" }));
    expect(await screen.findByRole("button", { name: "暂停计时" })).toBeEnabled();
    await user.click(screen.getByRole("button", { name: "结束计时" }));
    expect(await screen.findByText("已结束")).toBeVisible();

    expect(client.request).toHaveBeenCalledWith("/api/v1/timer/pause", { method: "POST", etag: '"t1"' });
    expect(client.request).toHaveBeenCalledWith("/api/v1/timer/resume", { method: "POST", etag: '"pause"' });
    expect(client.request).toHaveBeenCalledWith("/api/v1/timer/stop", { method: "POST", etag: '"resume"' });
  });

  it("recovers a stopped last session when it matches the current checkpoint", async () => {
    const client = makeClient({
      timer: {
        state: "idle",
        elapsed_seconds: 0,
        last_session: {
          state: "stopped",
          task_id: "task",
          checkpoint_id: "task-cp01",
          elapsed_seconds: 42,
        },
      },
    });

    render(<TodayPage client={client} />);

    expect(await screen.findByText("已结束")).toBeVisible();
    expect(screen.getByText("00:00:42")).toBeVisible();
  });

  it("does not recover a stopped session from a different action on the same task", async () => {
    const client = makeClient({
      planSequence: [{
        ...makePlan(),
        cards: [{
          ...makePlan().cards[0],
          execution_model: "task-capability-v1",
          action_id: "task:phase2-t0-01:r2:capability-gate",
          current_action: "独立重写最小 create/join 程序",
          focus_step: { id: "phase2-t0-01-cp04", title: "严格运行三次" },
          current_checkpoint: undefined,
        }],
      }],
      timer: {
        state: "idle",
        elapsed_seconds: 0,
        last_session: {
          state: "stopped",
          task_id: "task",
          action_id: "task:task:r1:old-action",
          elapsed_seconds: 42,
        },
      },
    });

    render(<TodayPage client={client} />);

    expect(await screen.findByText("00:00:00")).toBeVisible();
    expect(screen.queryByText("00:00:42")).not.toBeInTheDocument();
  });

  it("starts from the server plan without sending browser authority", async () => {
    vi.spyOn(Date, "now").mockReturnValue(new Date("2026-08-01T21:00:00+08:00").getTime());
    const client = makeClient();
    client.request.mockImplementation(async (path, options = {}) => {
      if (path === "/api/v1/daily-plan") return { data: makePlan(), etag: '"plan"' };
      if (path === "/api/v1/timer" && !options.method) return { data: { state: "idle", elapsed_seconds: 0 }, etag: '"idle"' };
      if (path === "/api/v1/timer/start") {
        return { data: { state: "running", elapsed_seconds: 0, active_started_at: new Date().toISOString() }, etag: '"running"' };
      }
      if (path === "/api/v1/evidence") return missingEvidence;
      if (path === "/api/v1/evidence/verification") return { data: { status: "missing", errors: [] } };
      throw new Error(path);
    });
    const user = userEvent.setup();
    render(<TodayPage client={client} />);

    await user.click(await screen.findByRole("button", { name: "开始计时" }));

    expect(client.request).toHaveBeenCalledWith("/api/v1/timer/start", {
      method: "POST",
      etag: '"plan"',
      body: { stopAt: "22:10" },
    });
    const startBody = client.request.mock.calls.find(([path]) => path.endsWith("/start"))[1].body;
    expect(startBody).not.toHaveProperty("taskId");
    expect(startBody).not.toHaveProperty("checkpointId");
    expect(startBody).not.toHaveProperty("elapsedSeconds");
    expect(startBody).not.toHaveProperty("sessionId");
  });

  it("ticks locally, reconciles every five seconds and on focus", async () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-08-01T21:00:00+08:00"));
    const client = makeClient({
      timer: { state: "running", elapsed_seconds: 10, active_started_at: "2026-08-01T20:59:50+08:00" },
    });
    render(<TodayPage client={client} />);
    await act(async () => {});

    expect(screen.getByText("00:00:10")).toBeVisible();
    await act(async () => vi.advanceTimersByTime(1000));
    expect(screen.getByText("00:00:11")).toBeVisible();
    await act(async () => vi.advanceTimersByTime(4000));
    expect(client.request.mock.calls.filter(([path]) => path === "/api/v1/timer")).toHaveLength(2);

    fireEvent.focus(window);
    await act(async () => {});
    expect(client.request.mock.calls.filter(([path]) => path === "/api/v1/timer")).toHaveLength(3);
  });

  it("shows stop-at as a reminder without stopping or mutating the timer", async () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-08-01T22:10:01+08:00"));
    const client = makeClient();
    render(<TodayPage client={client} />);
    await act(async () => {});

    expect(screen.getByRole("status", { name: "停止扩展提醒" })).toHaveTextContent("已到 22:10");
    expect(screen.getByRole("button", { name: "开始计时" })).toBeDisabled();
    expect(client.request.mock.calls.some(([path]) => path === "/api/v1/timer/stop")).toBe(false);
  });

  it("reloads server evidence and reconciles the timer after a write conflict", async () => {
    let evidenceReads = 0;
    const conflict = Object.assign(new Error("证据已更新"), { status: 409 });
    const client = makeClient();
    client.request.mockImplementation(async (path, options = {}) => {
      if (path === "/api/v1/daily-plan") return { data: makePlan(), etag: '"plan"' };
      if (path === "/api/v1/timer") return { data: { state: "idle", elapsed_seconds: 0 }, etag: '"timer"' };
      if (path === "/api/v1/evidence" && options.method === "PUT") throw conflict;
      if (path === "/api/v1/evidence") {
        evidenceReads += 1;
        return { data: { exists: true, text: evidenceReads === 1 ? "旧版本" : "服务端新版本" }, etag: `"e-${evidenceReads}"` };
      }
      if (path === "/api/v1/evidence/verification") return { data: { status: "missing", errors: [] } };
      throw new Error(path);
    });
    const user = userEvent.setup();
    render(<TodayPage client={client} />);
    const editor = await screen.findByRole("textbox", { name: "Green 证据内容" });
    expect(editor).toHaveValue("旧版本");

    await user.click(screen.getByRole("button", { name: "保存证据" }));

    expect(await screen.findByRole("textbox", { name: "Green 证据内容" })).toHaveValue("服务端新版本");
    expect(client.request.mock.calls.filter(([path]) => path === "/api/v1/timer").length).toBeGreaterThan(1);
  });

  it("surfaces checkpoint-resource failures after plan and timer load", async () => {
    const client = makeClient();
    client.request.mockImplementation(async (path) => {
      if (path === "/api/v1/daily-plan") return { data: makePlan(), etag: '"plan"' };
      if (path === "/api/v1/timer") return { data: { state: "idle", elapsed_seconds: 0 }, etag: '"timer"' };
      if (path === "/api/v1/evidence") throw new Error("证据服务不可用");
      if (path === "/api/v1/evidence/verification") return { data: { status: "missing", errors: [] } };
      throw new Error(path);
    });

    render(<TodayPage client={client} />);

    expect(await screen.findByRole("alert")).toHaveTextContent("证据服务不可用");
  });

  it("refreshes the reviewed plan as well as the timer after a mutation conflict", async () => {
    vi.spyOn(Date, "now").mockReturnValue(new Date("2026-08-01T21:00:00+08:00").getTime());
    const conflict = Object.assign(new Error("执行卡已更新"), { status: 409 });
    const client = makeClient();
    client.request.mockImplementation(async (path, options = {}) => {
      if (path === "/api/v1/daily-plan") return { data: makePlan(), etag: '"plan"' };
      if (path === "/api/v1/timer/start") throw conflict;
      if (path === "/api/v1/timer") return { data: { state: "idle", elapsed_seconds: 0 }, etag: '"timer"' };
      if (path === "/api/v1/evidence") return missingEvidence;
      if (path === "/api/v1/evidence/verification") return { data: { status: "missing", errors: [] } };
      throw new Error(`${path} ${options.method || "GET"}`);
    });
    const user = userEvent.setup();
    render(<TodayPage client={client} />);
    await screen.findByRole("heading", { name: "检查点一" });

    await user.click(screen.getByRole("button", { name: "开始计时" }));

    expect(client.request.mock.calls.filter(([path]) => path === "/api/v1/daily-plan")).toHaveLength(2);
    expect(client.request.mock.calls.filter(([path]) => path === "/api/v1/timer")).toHaveLength(2);
  });

  it("recovers a URL-addressed draft after reload and can explicitly discard it", async () => {
    window.history.replaceState({}, "", "/?draft=draft-1");
    const recoveredDraft = {
      draft_id: "draft-1",
      outcome: "partial",
      outcome_summary: "保留的草稿",
      blocker: "",
      support_level: null,
      theory_gate_passed: false,
      theory_notes: "",
      questions: [],
      warnings: [],
    };
    const client = makeClient();
    client.request.mockImplementation(async (path, options = {}) => {
      if (path === "/api/v1/daily-plan") return { data: makePlan(), etag: '"plan"' };
      if (path === "/api/v1/timer") return { data: { state: "stopped", elapsed_seconds: 30 }, etag: '"timer"' };
      if (path === "/api/v1/evidence") return missingEvidence;
      if (path === "/api/v1/evidence/verification") return { data: { status: "pass", errors: [] } };
      if (path === "/api/v1/closeout/drafts/draft-1" && !options.method) {
        return { data: { draft: recoveredDraft }, etag: '"draft"' };
      }
      if (path === "/api/v1/closeout/drafts/draft-1" && options.method === "DELETE") {
        return { data: null, etag: null, status: 204 };
      }
      throw new Error(`${path} ${options.method || "GET"}`);
    });
    const user = userEvent.setup();

    render(<TodayPage client={client} />);
    expect(await screen.findByDisplayValue("保留的草稿")).toHaveAccessibleName("实际完成");

    await user.click(screen.getByRole("button", { name: "丢弃草稿" }));

    expect(client.request).toHaveBeenCalledWith("/api/v1/closeout/drafts/draft-1", {
      method: "DELETE",
      etag: '"draft"',
    });
    expect(window.location.search).toBe("");
    expect(await screen.findByRole("button", { name: "生成本地草稿" })).toBeVisible();
  });

  it("refreshes to only the adjacent checkpoint after a confirmed closeout", async () => {
    const nextPlan = makePlan(checkpoint("task-cp02", "检查点二"));
    const client = makeClient({ planSequence: [makePlan(), nextPlan] });
    client.request.mockImplementation(async (path, options = {}) => {
      if (path === "/api/v1/daily-plan") {
        const count = client.request.mock.calls.filter(([called]) => called === path).length;
        return { data: count === 1 ? makePlan() : nextPlan, etag: count === 1 ? '"plan-1"' : '"plan-2"' };
      }
      if (path === "/api/v1/timer") return { data: { state: "stopped", elapsed_seconds: 30 }, etag: '"timer"' };
      if (path === "/api/v1/evidence") return missingEvidence;
      if (path === "/api/v1/evidence/verification") return { data: { status: "pass", errors: [] } };
      if (path === "/api/v1/closeout/drafts") {
        return { data: { draft: { draft_id: "draft-1", outcome: "partial", outcome_summary: "", blocker: "", support_level: null, theory_gate_passed: false, theory_notes: "", questions: [], warnings: [] } }, etag: '"draft"' };
      }
      if (path === "/api/v1/closeout/drafts/draft-1/confirm") {
        return { data: { record: { record_id: "record-1" }, draft: {}, joplin: { state: "appended" } }, etag: '"saved"' };
      }
      throw new Error(`${path} ${options.method || "GET"}`);
    });
    const user = userEvent.setup();
    render(<TodayPage client={client} />);
    expect(await screen.findByRole("heading", { name: "检查点一" })).toBeVisible();

    await user.click(screen.getByRole("button", { name: "生成本地草稿" }));
    await user.click(await screen.findByRole("checkbox", { name: "我已审阅并确认写入主记录" }));
    await user.click(screen.getByRole("button", { name: "确认写入主记录" }));

    expect(await screen.findByRole("heading", { name: "检查点二" })).toBeVisible();
    expect(screen.queryByRole("heading", { name: "检查点一" })).not.toBeInTheDocument();
  });

  it("routes entry actions through the local API", async () => {
    const plan = makePlan();
    plan.cards[0].theory = [{ topic_id: "topic-1", title: "多线程编程" }];
    const client = makeClient({ planSequence: [plan] });
    client.request.mockImplementation(async (path) => {
      if (path === "/api/v1/daily-plan") return { data: plan, etag: '"plan"' };
      if (path === "/api/v1/timer") return { data: { state: "idle", elapsed_seconds: 0 }, etag: '"timer"' };
      if (path === "/api/v1/evidence") return missingEvidence;
      if (path === "/api/v1/evidence/verification") return { data: { status: "missing", errors: [] } };
      if (path.startsWith("/api/v1/local-actions/")) {
        return { data: { kind: "local", opened: true, label: "入口" }, etag: null };
      }
      throw new Error(path);
    });
    const user = userEvent.setup();

    render(<TodayPage client={client} />);
    await screen.findByRole("heading", { name: "检查点一" });

    await user.click(screen.getByRole("button", { name: "打开理论：多线程编程" }));
    await user.click(screen.getByRole("button", { name: "打开工作目录" }));
    await user.click(screen.getByRole("button", { name: "打开 Joplin 笔记" }));

    expect(client.request).toHaveBeenCalledWith(
      "/api/v1/local-actions/theory/topic-1",
      { method: "POST" },
    );
    expect(client.request).toHaveBeenCalledWith(
      "/api/v1/local-actions/workspace",
      { method: "POST" },
    );
    expect(client.request).toHaveBeenCalledWith(
      "/api/v1/local-actions/joplin",
      { method: "POST" },
    );
    expect(await screen.findByRole("status", { name: "本地入口已打开" })).toBeVisible();
  });
});
