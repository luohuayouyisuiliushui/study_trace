import "@testing-library/jest-dom/vitest";

import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import TimerBar from "./TimerBar";


it("blocks a new timer after stop-at while keeping active-session controls", () => {
  const onAction = vi.fn();
  const { rerender } = render(
    <TimerBar state="idle" startDisabled onAction={onAction} />,
  );

  expect(screen.getByRole("button", { name: "开始计时" })).toBeDisabled();

  rerender(
    <TimerBar state="running" startDisabled onAction={onAction} />,
  );
  expect(screen.getByRole("button", { name: "暂停计时" })).toBeEnabled();
  expect(screen.getByRole("button", { name: "结束计时" })).toBeEnabled();

  fireEvent.click(screen.getByRole("button", { name: "结束计时" }));
  expect(onAction).toHaveBeenCalledWith("stop");
});
