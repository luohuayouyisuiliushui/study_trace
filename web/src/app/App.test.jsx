import "@testing-library/jest-dom/vitest";

import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import App from "./App";


function setNarrow(matches) {
  window.matchMedia = vi.fn().mockImplementation(() => ({
    matches,
    media: "(max-width: 760px)",
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
  }));
}


describe("application shell", () => {
  beforeEach(() => setNarrow(false));

  it("renders the five fixed work routes and stable timer bar", async () => {
    render(<App initialStatus="ready" />);

    for (const name of ["今日", "记录", "分析", "计划与复习", "工具"]) {
      expect(screen.getByRole("link", { name })).toBeVisible();
    }
    const timer = screen.getByTestId("timer-bar");
    expect(timer).toHaveClass("timer-bar");
    expect(timer).toHaveAttribute("aria-label", "学习计时器");
    expect(timer).toHaveStyle({ position: "fixed" });
    expect(timer.children).toHaveLength(3);
    const sidebar = screen.getByRole("navigation", { name: "主导航" }).closest("aside");
    expect(sidebar).toHaveStyle({ position: "fixed" });
  });

  it("collapses navigation at narrow widths and restores it from the menu", async () => {
    setNarrow(true);
    const user = userEvent.setup();
    render(<App initialStatus="ready" />);

    const navigation = screen.getByRole("navigation", { name: "主导航", hidden: true });
    expect(navigation).toHaveAttribute("data-collapsed", "true");
    expect(navigation.closest("aside")).toHaveAttribute("aria-hidden", "true");
    await user.click(screen.getByRole("button", { name: "打开主导航" }));
    expect(navigation).toHaveAttribute("data-collapsed", "false");
    expect(navigation.closest("aside")).not.toHaveAttribute("aria-hidden");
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
