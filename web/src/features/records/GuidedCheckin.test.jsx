import "@testing-library/jest-dom/vitest";

import { render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import GuidedCheckin from "./GuidedCheckin";


it("requires skipping instead of submitting a blank optional numeric answer", async () => {
  const client = {
    request: vi.fn(async () => ({
      data: {
        questions: [{ key: "sleep_hours", prompt: "前晚睡眠多少小时？", required: false, choices: [] }],
        review: { ready: false },
      },
    })),
  };
  render(<GuidedCheckin client={client} recordsEtag={'"records-1"'} busy={false} onSaved={vi.fn()} onError={vi.fn()} />);

  expect(await screen.findByText("前晚睡眠多少小时？")).toBeVisible();
  expect(screen.getByRole("button", { name: "提交回答" })).toBeDisabled();
});
