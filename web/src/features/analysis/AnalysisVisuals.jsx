import { EmptyState } from "../shared/WorkspaceUI";


function valueLabel(value, unit) {
  return `${value}${unit ? ` ${unit}` : ""}`;
}


export function MetricGrid({ metrics = [] }) {
  if (!metrics.length) return <EmptyState title="暂无概览指标" />;
  return (
    <div className="metric-grid">
      {metrics.map((metric) => (
        <div className="metric-item" key={metric.key}>
          <span>{metric.label}</span>
          <strong>{metric.value}</strong>
          {metric.unit ? <small>{metric.unit}</small> : null}
        </div>
      ))}
    </div>
  );
}


export function ComparisonBars({ metrics = [], currentLabel = "本期", previousLabel = "上期" }) {
  if (!metrics.length) return <EmptyState title="暂无可比数据" detail="需要当前周期与上一周期同时提供数值。" />;
  const maximum = Math.max(1, ...metrics.flatMap((metric) => [metric.current, metric.previous]));
  return (
    <div className="comparison-list">
      {metrics.map((metric) => (
        <section className="comparison-item" key={metric.key} aria-label={metric.label}>
          <h3>{metric.label}</h3>
          <div className="comparison-row">
            <strong>{currentLabel} {valueLabel(metric.current, metric.unit)}</strong>
            <div className="comparison-track" aria-hidden="true"><i style={{ width: `${Math.max(0, metric.current) / maximum * 100}%` }} /></div>
          </div>
          <div className="comparison-row is-previous">
            <strong>{previousLabel} {valueLabel(metric.previous, metric.unit)}</strong>
            <div className="comparison-track" aria-hidden="true"><i style={{ width: `${Math.max(0, metric.previous) / maximum * 100}%` }} /></div>
          </div>
        </section>
      ))}
    </div>
  );
}


export function TrendChart({ points = [], title = "学习时长趋势" }) {
  if (!points.length) return <EmptyState title="暂无趋势数据" />;
  const width = 640;
  const height = 210;
  const padding = 28;
  const maximum = Math.max(1, ...points.map((point) => Math.max(0, point.value)));
  const coordinates = points.map((point, index) => {
    const x = points.length === 1
      ? width / 2
      : padding + index * ((width - padding * 2) / (points.length - 1));
    const y = height - padding - (Math.max(0, point.value) / maximum) * (height - padding * 2);
    return { ...point, x, y };
  });
  return (
    <figure className="trend-chart" role="img" aria-label={title}>
      <svg viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="none" aria-hidden="true">
        <title>{title}</title>
        <path className="trend-grid-line" d={`M${padding} ${height - padding}H${width - padding}`} />
        <polyline className="trend-line" points={coordinates.map(({ x, y }) => `${x},${y}`).join(" ")} />
        {coordinates.map(({ label, x, y }) => <circle className="trend-point" key={`${label}-${x}`} cx={x} cy={y} r="5" />)}
      </svg>
      <figcaption>
        <ul className="trend-values">
          {points.map((point) => <li key={point.label}>{point.label} {valueLabel(point.value, "小时")}</li>)}
        </ul>
      </figcaption>
    </figure>
  );
}
