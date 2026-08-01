import { expect, test } from "@playwright/test";


const PAGES = [
  { path: "/", heading: "今日执行", slug: "today" },
  { path: "/records", heading: "记录", slug: "records" },
  { path: "/analysis", heading: "分析", slug: "analysis" },
  { path: "/plan", heading: "计划与复习", slug: "plan" },
  { path: "/tools", heading: "工具", slug: "tools" },
];


async function expectWorkspaceFits(page, heading) {
  await expect(page.getByRole("heading", { level: 1, name: heading, exact: true })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "主导航" })).toBeVisible();
  await expect(page.locator(".timer-bar")).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);

  const timerIntersections = await page.evaluate(() => {
    const timer = document.querySelector(".timer-bar").getBoundingClientRect();
    const main = document.querySelector(".app-main").getBoundingClientRect();
    return [...document.querySelectorAll(".workspace-view button, .workspace-view input, .workspace-view textarea, .workspace-view select, .workspace-view a")]
      .filter((element) => {
        const rect = element.getBoundingClientRect();
        const visible = rect.width > 0 && rect.height > 0;
        const visibleTop = Math.max(rect.top, main.top);
        const visibleBottom = Math.min(rect.bottom, main.bottom);
        return visible && visibleBottom > visibleTop && visibleBottom > timer.top && visibleTop < timer.bottom;
      })
      .map((element) => element.getAttribute("aria-label") || element.textContent.trim())
      .slice(0, 10);
  });
  expect(timerIntersections).toEqual([]);

  await page.evaluate(() => {
    const main = document.querySelector(".app-main");
    main.scrollTop = main.scrollHeight;
    window.scrollTo(0, document.documentElement.scrollHeight);
  });
  const regions = await page.evaluate(() => {
    const workspace = document.querySelector(".workspace-view").getBoundingClientRect();
    const timer = document.querySelector(".timer-bar").getBoundingClientRect();
    return { workspaceBottom: workspace.bottom, timerTop: timer.top };
  });
  expect(regions.workspaceBottom).toBeLessThanOrEqual(regions.timerTop + 1);
}


test("all workspace pages fit the supported desktop viewports", async ({ page }, testInfo) => {
  for (const viewport of [{ width: 1024, height: 768 }, { width: 1440, height: 900 }]) {
    await page.setViewportSize(viewport);
    for (const item of PAGES) {
      await page.goto(item.path);
      await expectWorkspaceFits(page, item.heading);
      const screenshot = await page.screenshot({ fullPage: true });
      await testInfo.attach(`${item.slug}-${viewport.width}x${viewport.height}-light`, {
        body: screenshot,
        contentType: "image/png",
      });
    }
  }
});


test("system dark mode changes workspace surfaces", async ({ page }, testInfo) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  for (const item of PAGES) {
    await page.emulateMedia({ colorScheme: "light" });
    await page.goto(item.path);
    const light = await page.evaluate(() => ({
      canvas: getComputedStyle(document.documentElement).backgroundColor,
      surface: getComputedStyle(document.querySelector(".app-sidebar")).backgroundColor,
      control: document.querySelector("input, textarea, select")
        ? getComputedStyle(document.querySelector("input, textarea, select")).backgroundColor
        : null,
    }));

    await page.emulateMedia({ colorScheme: "dark" });
    const dark = await page.evaluate(() => ({
      canvas: getComputedStyle(document.documentElement).backgroundColor,
      surface: getComputedStyle(document.querySelector(".app-sidebar")).backgroundColor,
      control: document.querySelector("input, textarea, select")
        ? getComputedStyle(document.querySelector("input, textarea, select")).backgroundColor
        : null,
    }));
    expect(dark.canvas).not.toBe(light.canvas);
    expect(dark.surface).not.toBe(light.surface);
    if (light.control) expect(dark.control).not.toBe(light.control);
    if (item.slug === "records") {
      const labelContrast = await page.evaluate(() => {
        const rgb = (value) => value.match(/\d+(?:\.\d+)?/g).slice(0, 3).map(Number);
        const luminance = (value) => {
          const channels = rgb(value).map((channel) => {
            const normalized = channel / 255;
            return normalized <= 0.04045 ? normalized / 12.92 : ((normalized + 0.055) / 1.055) ** 2.4;
          });
          return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2];
        };
        const label = getComputedStyle(document.querySelector(".records-primary .operation-form label")).color;
        const canvas = getComputedStyle(document.documentElement).backgroundColor;
        const [lighter, darker] = [luminance(label), luminance(canvas)].sort((a, b) => b - a);
        return (lighter + 0.05) / (darker + 0.05);
      });
      expect(labelContrast).toBeGreaterThanOrEqual(4.5);
    }
    await expectWorkspaceFits(page, item.heading);

    const screenshot = await page.screenshot({ fullPage: true });
    await testInfo.attach(`${item.slug}-1440x900-dark`, { body: screenshot, contentType: "image/png" });
  }
});


test("narrow fallback keeps navigation and timer reachable without overlap", async ({ page }, testInfo) => {
  await page.setViewportSize({ width: 390, height: 844 });
  for (const item of PAGES) {
    await page.goto(item.path);
    await expect(page.getByRole("heading", { level: 1, name: item.heading, exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: "打开主导航" })).toBeVisible();
    await page.getByRole("button", { name: "打开主导航" }).click();
    await expect(page.getByRole("navigation", { name: "主导航" })).toBeVisible();
    await expect(page.getByRole("link", { name: "今日" })).toBeVisible();
    await expect(page.locator(".timer-bar")).toBeVisible();
    await expect(page.getByRole("button", { name: /计时/ })).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);

    const screenshot = await page.screenshot({ fullPage: true });
    await testInfo.attach(`${item.slug}-390x844`, { body: screenshot, contentType: "image/png" });
  }
});
