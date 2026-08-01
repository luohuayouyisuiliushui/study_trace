import "@testing-library/jest-dom/vitest";

import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";

import ToolsPage from "./ToolsPage";


it("shows sanitized health and requires an exact unblocked MIGRATE confirmation", async () => {
  const client = {
    request: vi.fn(async (path, options = {}) => {
      if (path === "/api/v1/maintenance/validate") return { data: { ok: true, records: 3, issues: [] } };
      if (path === "/api/v1/maintenance/migration/preflight") return { data: { ok: true, timer_state: "idle", undiscarded_drafts: [], blockers: [] } };
      if (path === "/api/v1/integrations/health") return { data: { study_assistant: { configured: true }, ai: { configured: false }, joplin: { configured: true } } };
      if (path === "/api/v1/records") return { data: { records: [{ record_id: "closeout-1", authority: "confirmed_closeout_v1", checkpoint_id: "phase2-t0-01-cp01", content: "已确认检查点" }] }, etag: '"records-1"' };
      if (path === "/api/v1/records/closeout-1/revocation-preview") return { data: { impact: { checkpoint_id: "phase2-t0-01-cp01", checkpoint_will_reopen: true, phase_id: 2, reapproval_required: true } } };
      if (path === "/api/v1/records/closeout-1/revocations") return { data: { event: { record_id: "audit-1" } }, etag: '"records-2"' };
      if (path === "/api/v1/maintenance/migration" && options.method === "POST") return { data: { migrated: 0, backup: null } };
      throw new Error(`${path} ${options.method || "GET"}`);
    }),
  };
  const user = userEvent.setup();
  render(<ToolsPage client={client} />);
  expect(await screen.findByText("study_assistant", { selector: "code" })).toBeVisible();
  expect(screen.queryByText(/token|key/i)).not.toBeInTheDocument();

  const workspace = screen.getByRole("region", { name: "工作区状态" });
  expect(workspace).toContainElement(screen.getByRole("heading", { name: "数据校验" }));
  expect(workspace).toContainElement(screen.getByRole("heading", { name: "集成健康" }));
  const danger = screen.getByRole("region", { name: "危险操作" });
  const migrate = within(danger).getByRole("button", { name: "执行迁移" });
  const revokeButton = within(danger).getByRole("button", { name: "确认追加撤销" });
  expect(migrate).toBeDisabled();
  expect(revokeButton).toBeDisabled();
  await user.type(screen.getByRole("textbox", { name: "迁移确认" }), "MIGRATE");
  expect(migrate).toBeEnabled();
  await user.click(migrate);

  expect(client.request).toHaveBeenCalledWith("/api/v1/maintenance/migration", {
    method: "POST",
    body: { confirmation: "MIGRATE" },
  });

  await user.selectOptions(screen.getByLabelText("撤销记录"), "closeout-1");
  expect(await screen.findByText("checkpoint_will_reopen", { selector: "code" })).toBeVisible();
  expect(screen.getByText("reapproval_required", { selector: "code" })).toBeVisible();
  await user.type(screen.getByLabelText("撤销原因"), "证据不再可信");
  await user.type(screen.getByLabelText("输入检查点 ID"), "phase2-t0-01-cp01");
  await user.click(screen.getByRole("button", { name: "确认追加撤销" }));
  expect(client.request).toHaveBeenCalledWith("/api/v1/records/closeout-1/revocations", {
    method: "POST",
    etag: '"records-1"',
    body: { reason: "证据不再可信", checkpointConfirmation: "phase2-t0-01-cp01" },
  });
});
