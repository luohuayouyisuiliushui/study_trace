import { expect, test } from "@playwright/test";


const GREEN = `schema: green-evidence-v1
command: printf e2e
exit_code: 0
prediction: worker completes before reclaim
observation: join waited for the worker
actual_result: isolated run exited zero
conclusion: join controls reclamation
`;


test("completes one checkpoint and remains usable at desktop and narrow widths", async ({ page }, testInfo) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "先写预测" })).toBeVisible();
  await expect(page.locator(".execution-card")).toHaveCount(1);

  await page.getByRole("button", { name: "开始计时" }).click();
  await expect(page.getByRole("button", { name: "暂停计时" })).toBeEnabled();
  await page.getByRole("button", { name: "暂停计时" }).click();
  await page.getByRole("button", { name: "继续计时" }).click();
  await page.getByRole("button", { name: "结束计时" }).click();
  await expect(page.getByText("已结束")).toBeVisible();

  await page.getByLabel("Green 证据内容").fill(GREEN);
  await page.getByRole("button", { name: "保存证据" }).click();
  await expect(page.getByText("Green 已通过")).toBeVisible();

  await page.getByRole("button", { name: "生成本地草稿" }).click();
  await page.getByLabel("结果").selectOption("done");
  await page.getByLabel("支持层级").selectOption("独立");
  await page.getByLabel("实际完成").fill("完成隔离预测并核对结果");
  await page.getByRole("checkbox", { name: "理论题或闭卷口述已纠正并通过" }).check();
  await page.getByRole("checkbox", { name: "我已审阅并确认写入主记录" }).check();
  await page.getByRole("button", { name: "确认写入主记录" }).click();

  await expect(page.getByText("已写入主记录")).toBeVisible();
  await expect(page.getByRole("heading", { name: "运行并保存证据" })).toBeVisible();
  await expect(page.locator(".execution-card")).toHaveCount(1);

  const desktop = await page.screenshot({ path: testInfo.outputPath("today-desktop.png"), fullPage: true });
  expect(desktop.byteLength).toBeGreaterThan(1_000);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);

  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.getByRole("button", { name: "打开主导航" })).toBeVisible();
  const narrow = await page.screenshot({ path: testInfo.outputPath("today-narrow.png"), fullPage: true });
  expect(narrow.byteLength).toBeGreaterThan(1_000);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
});
