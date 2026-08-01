import { expect, test } from "@playwright/test";


async function fillOrdinary(page, content) {
  await page.getByRole("textbox", { name: "学习内容" }).fill(content);
  await page.getByRole("checkbox", { name: "确认追加普通记录" }).check();
}


test("keeps secrets server-side and rejects a mutation without browser security", async ({ page, request }) => {
  const identity = await request.get("/api/v1/identity");
  expect(await identity.json()).toEqual({ application: "study_trace", apiVersion: "v1" });

  const denied = await request.post("/api/v1/local-actions/workspace");
  expect(denied.status()).toBe(403);

  await page.goto("/tools");
  await expect(page.getByRole("heading", { name: "集成健康" })).toBeVisible();
  const visible = await page.locator("body").innerText();
  expect(visible).not.toContain("e2e-not-a-secret");
  expect(visible).not.toContain("JOPLIN_TOKEN");
  expect(visible).not.toContain("API_KEY");
});


test("returns a stale-write conflict across tabs and succeeds after reconciliation", async ({ context, page }) => {
  const other = await context.newPage();
  const initialRecords = [page, other].map((target) => target.waitForResponse(
    (response) => new URL(response.url()).pathname === "/api/v1/records"
      && response.request().method() === "GET",
  ));
  await Promise.all([page.goto("/records"), other.goto("/records")]);
  await Promise.all([
    page.getByRole("heading", { name: "记录", exact: true }).waitFor(),
    other.getByRole("heading", { name: "记录", exact: true }).waitFor(),
  ]);
  const [firstSnapshot, secondSnapshot] = await Promise.all(initialRecords);
  const initialEtag = firstSnapshot.headers().etag;
  expect(secondSnapshot.headers().etag).toBe(initialEtag);
  await fillOrdinary(page, "first tab record");
  await fillOrdinary(other, "second tab record");

  const firstWrite = page.waitForResponse(
    (response) => new URL(response.url()).pathname === "/api/v1/records/log"
      && response.request().method() === "POST",
  );
  await page.getByRole("button", { name: "保存普通记录" }).click();
  expect((await firstWrite).headers().etag).not.toBe(initialEtag);
  await expect(page.getByText("first tab record")).toBeVisible();
  await expect(other.getByRole("textbox", { name: "学习内容" })).toHaveValue("second tab record");
  await expect(other.getByRole("button", { name: "保存普通记录" })).toBeEnabled();

  const conflictResponse = other.waitForResponse(
    (response) => new URL(response.url()).pathname === "/api/v1/records/log"
      && response.request().method() === "POST",
  );
  const refreshedRecords = other.waitForResponse(
    (response) => new URL(response.url()).pathname === "/api/v1/records"
      && response.request().method() === "GET",
  );
  const staleRequest = other.waitForRequest(
    (request) => new URL(request.url()).pathname === "/api/v1/records/log"
      && request.method() === "POST",
  );
  await other.getByRole("button", { name: "保存普通记录" }).click();
  expect((await staleRequest).headers()["if-match"]).toBe(initialEtag);
  expect((await conflictResponse).status()).toBe(409);
  await refreshedRecords;
  await expect(other.getByRole("textbox", { name: "学习内容" })).toHaveValue("second tab record");

  await other.getByRole("button", { name: "保存普通记录" }).click();
  await expect(other.getByText("second tab record")).toBeVisible();
});
