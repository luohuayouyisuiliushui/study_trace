import "@testing-library/jest-dom/vitest";

import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";

import EvidenceEditor from "./EvidenceEditor";


it("shows missing Green, writes only declared text, and displays pass", async () => {
  const onSave = vi.fn().mockResolvedValue(undefined);
  const onVerify = vi.fn().mockResolvedValue(undefined);
  const user = userEvent.setup();
  const { rerender } = render(
    <EvidenceEditor
      evidence={{ exists: false, text: "" }}
      verification={{ status: "missing", errors: ["证据不存在"] }}
      onSave={onSave}
      onVerify={onVerify}
    />,
  );

  expect(screen.getByText("Green 尚缺失")).toBeVisible();
  await user.type(screen.getByRole("textbox", { name: "Green 证据内容" }), "schema: green-evidence-v1");
  await user.click(screen.getByRole("button", { name: "保存证据" }));
  expect(onSave).toHaveBeenCalledWith("schema: green-evidence-v1");

  rerender(
    <EvidenceEditor
      evidence={{ exists: true, text: "schema: green-evidence-v1" }}
      verification={{ status: "pass", errors: [], missing_fields: [] }}
      onSave={onSave}
      onVerify={onVerify}
    />,
  );
  expect(screen.getByText("Green 已通过")).toBeVisible();
});
