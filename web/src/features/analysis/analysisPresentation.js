const OVERVIEW_METRICS = [
  { key: "total_records", label: "有效记录", unit: "条" },
  { key: "unique_study_days", label: "学习天数", unit: "天" },
  { key: "study_streak", label: "连续学习", unit: "天" },
];

const COMPARISON_METRICS = [
  { key: "total_hours", label: "学习时长", unit: "小时" },
  { key: "manual_or_legacy_hours", label: "手工记录时长", unit: "小时" },
  { key: "study_days", label: "学习记录", unit: "条" },
  { key: "unique_study_days", label: "学习天数", unit: "天" },
  { key: "rest_days", label: "休息记录", unit: "条" },
  { key: "avg_hours_per_study_day", label: "日均计时时长", unit: "小时" },
];


function finiteNumber(value) {
  return typeof value === "number" && Number.isFinite(value);
}


export function overviewMetrics(data) {
  const source = data && typeof data === "object" ? data : {};
  return OVERVIEW_METRICS
    .filter(({ key }) => finiteNumber(source[key]))
    .map(({ key, label, unit }) => ({ key, label, value: source[key], unit }));
}


export function comparisonMetrics(data, currentKey, previousKey) {
  const source = data && typeof data === "object" ? data : {};
  const currentSource = source[currentKey] && typeof source[currentKey] === "object" ? source[currentKey] : {};
  const previousSource = source[previousKey] && typeof source[previousKey] === "object" ? source[previousKey] : {};
  return COMPARISON_METRICS
    .filter(({ key }) => finiteNumber(currentSource[key]) && finiteNumber(previousSource[key]))
    .map(({ key, label, unit }) => ({
      key,
      label,
      current: currentSource[key],
      previous: previousSource[key],
      unit,
    }));
}


export function trendPoints(data) {
  if (!Array.isArray(data?.weekly_trend)) return [];
  return data.weekly_trend.flatMap((item, index) => {
    if (!item || !finiteNumber(item.total_hours)) return [];
    return [{ label: String(item.label || `第 ${index + 1} 期`), value: item.total_hours }];
  });
}
