import { expect, it } from "vitest";

import { comparisonMetrics, overviewMetrics, trendPoints } from "./analysisPresentation";


it("projects known overview metrics in a stable order", () => {
  expect(overviewMetrics({ total_records: 4, study_streak: 2 })).toEqual([
    { key: "total_records", label: "有效记录", value: 4, unit: "条" },
    { key: "study_streak", label: "连续学习", value: 2, unit: "天" },
  ]);
});


it("compares explicit current and previous values without inventing missing zeroes", () => {
  expect(comparisonMetrics({
    this_week: { total_hours: 3, study_days: 2 },
    last_week: { total_hours: 2 },
  }, "this_week", "last_week")).toEqual([
    { key: "total_hours", label: "学习时长", current: 3, previous: 2, unit: "小时" },
  ]);
});


it("projects finite trend points and ignores unknown or malformed entries", () => {
  expect(trendPoints({
    weekly_trend: [
      { label: "本周", total_hours: 3 },
      { label: "坏数据", total_hours: Number.NaN },
      { label: "缺失" },
    ],
  })).toEqual([{ label: "本周", value: 3 }]);
  expect(overviewMetrics({ total_records: "4", custom_metric: 9 })).toEqual([]);
});
