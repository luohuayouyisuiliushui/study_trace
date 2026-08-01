import "@testing-library/jest-dom/vitest";

import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";

import TimerBar from "./TimerBar";


it("shows a localized semantic timer state beside a stable elapsed value", () => {
  render(<TimerBar state="running" elapsed="01:02:03" />);

  expect(screen.getByText("01:02:03")).toHaveClass("timer-value");
  expect(screen.getByText("进行中")).toHaveAttribute("data-tone", "info");
  expect(screen.queryByText("running")).not.toBeInTheDocument();
});
