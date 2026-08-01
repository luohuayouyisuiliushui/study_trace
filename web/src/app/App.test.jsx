import "@testing-library/jest-dom/vitest";

import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { api } from "../api/client";
import App from "./App";


vi.mock("../api/client", () => ({
  api: {
    bootstrap: vi.fn(),
    request: vi.fn(),
    setConflictHandler: vi.fn(),
  },
}));


function setNarrow(matches) {
  window.matchMedia = vi.fn().mockImplementation(() => ({
    matches,
    media: "(max-width: 760px)",
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
  }));
}


describe("application shell", () => {
  beforeEach(() => {
    window.history.replaceState({}, "", "/");
    setNarrow(false);
    api.bootstrap.mockResolvedValue({ csrfToken: "test" });
    api.request.mockImplementation(async (path) => {
      if (path === "/api/v1/daily-plan") {
        return { data: { state: "track_complete", cards: [], message: "当前没有可显示内容" }, etag: '"plan"' };
      }
      if (path === "/api/v1/timer") {
        return { data: { state: "idle", elapsed_seconds: 0 }, etag: '"timer"' };
      }
      throw new Error(`Unexpected request: ${path}`);
    });
    api.setConflictHandler.mockClear();
  });

  it("renders the five work routes and a CSS-positioned stable timer bar", async () => {
    render(<App initialStatus="ready" />);

    for (const name of ["今日", "记录", "分析", "计划与复习", "工具"]) {
      expect(screen.getByRole("link", { name })).toBeVisible();
    }
    expect(screen.getByText("本地学习工作台")).toBeVisible();
    const timer = await screen.findByTestId("timer-bar");
    expect(timer).toHaveClass("timer-bar");
    expect(timer).toHaveAttribute("aria-label", "学习计时器");
    expect(timer.style.position).toBe("");
    expect(timer.style.minHeight).toBe("");
    expect(timer).toContainElement(screen.getByRole("button", { name: "开始计时" }));
    const sidebar = screen.getByRole("navigation", { name: "主导航" }).closest("aside");
    expect(sidebar).toHaveStyle({ position: "fixed" });
  });

  it("collapses navigation at narrow widths and restores it from the menu", async () => {
    setNarrow(true);
    const user = userEvent.setup();
    render(<App initialStatus="ready" />);

    const navigation = screen.getByRole("navigation", { name: "主导航", hidden: true });
    const sidebar = navigation.closest("aside");
    expect(navigation).toHaveAttribute("data-collapsed", "true");
    expect(sidebar).toHaveAttribute("aria-hidden", "true");
    expect(sidebar.style.transform).toBe("");
    await user.click(screen.getByRole("button", { name: "打开主导航" }));
    expect(navigation).toHaveAttribute("data-collapsed", "false");
    expect(sidebar).not.toHaveAttribute("aria-hidden");
  });

  it("shows the Today empty state after a normal successful bootstrap", async () => {
    render(<App />);

    expect(await screen.findByRole("status", { name: "当前没有可显示内容" })).toBeVisible();
    expect(api.bootstrap).toHaveBeenCalledOnce();
  });

  it.each([
    ["loading", "正在连接本地服务"],
    ["degraded", "部分服务不可用"],
    ["conflict", "数据已在其他窗口更新"],
    ["empty", "当前没有可显示内容"],
  ])("shows the %s state", (status, text) => {
    render(<App initialStatus={status} />);
    expect(screen.getByText(text)).toBeVisible();
  });
});
