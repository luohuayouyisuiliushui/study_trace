import { expect, test } from "@playwright/test";


test("covers every Web navigation area and ordinary record/report workflows", async ({ page }) => {
  await page.goto("/records");
  await expect(page.getByRole("heading", { name: "记录", exact: true })).toBeVisible();
  await page.getByRole("textbox", { name: "学习内容" }).fill("E2E 普通记录");
  await page.getByRole("checkbox", { name: "确认追加普通记录" }).check();
  await page.getByRole("button", { name: "保存普通记录" }).click();
  await expect(page.getByText("E2E 普通记录")).toBeVisible();

  await page.getByRole("link", { name: "分析" }).click();
  await expect(page.getByRole("heading", { name: "分析" })).toBeVisible();
  await page.getByRole("button", { name: "生成摘要" }).click();
  await expect(page.getByRole("heading", { name: "最新摘要" })).toBeVisible();
  await page.getByRole("button", { name: "生成报告" }).click();
  await expect(page.getByRole("link", { name: /下载/ })).toBeVisible();

  await page.getByRole("link", { name: "计划与复习" }).click();
  await expect(page.getByRole("heading", { name: "计划与复习" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "1 / 7 / 30 复习队列" })).toBeVisible();

  await page.getByRole("link", { name: "工具" }).click();
  await expect(page.getByRole("heading", { name: "工具" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "数据校验" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "集成健康" })).toBeVisible();

  await page.getByRole("link", { name: "今日" }).click();
  await expect(page.getByRole("heading", { name: "今日执行" })).toBeVisible();
});
