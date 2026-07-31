import "@testing-library/jest-dom/vitest";

import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";

import ToolsPage from "./ToolsPage";


it("shows sanitized health and requires an exact unblocked MIGRATE confirmation", async () => {
  const client = {
    request: vi.fn(async (path, options = {}) => {
      if (path === "/api/v1/maintenance/validate") return { data: { ok: true, records: 3, issues: [] } };
      if (path === "/api/v1/maintenance/migration/preflight") return { data: { ok: true, timer_state: "idle", undiscarded_drafts: [], blockers: [] } };
      if (path === "/api/v1/integrations/health") return { data: { study_assistant: { configured: true }, ai: { configured: false }, joplin: { configured: true } } };
      if (path === "/api/v1/maintenance/migration" && options.method === "POST") return { data: { migrated: 0, backup: null } };
      throw new Error(`${path} ${options.method || "GET"}`);
    }),
  };
  const user = userEvent.setup();
  render(<ToolsPage client={client} />);
  expect(await screen.findByText("study_assistant")).toBeVisible();
  expect(screen.queryByText(/token|key/i)).not.toBeInTheDocument();

  const migrate = screen.getByRole("button", { name: "执行迁移" });
  expect(migrate).toBeDisabled();
  await user.type(screen.getByRole("textbox", { name: "迁移确认" }), "MIGRATE");
  expect(migrate).toBeEnabled();
  await user.click(migrate);

  expect(client.request).toHaveBeenCalledWith("/api/v1/maintenance/migration", {
    method: "POST",
    body: { confirmation: "MIGRATE" },
  });
});
