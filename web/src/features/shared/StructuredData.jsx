function scalar(value) {
  if (value === null || value === undefined || value === "") return "-";
  if (typeof value === "boolean") return value ? "是" : "否";
  return String(value);
}

export function downloadHref(filename) {
  const name = String(filename || "");
  if (!name || name !== name.split(/[\\/]/).at(-1)) return null;
  return `/api/v1/exports/${encodeURIComponent(name)}`;
}


export default function StructuredData({ value, empty = "暂无数据" }) {
  if (value === null || value === undefined) return <p className="empty-copy">{empty}</p>;
  if (Array.isArray(value)) {
    if (!value.length) return <p className="empty-copy">{empty}</p>;
    return (
      <div className="structured-list">
        {value.map((item, index) => (
          <div className="structured-item" key={item?.record_id || item?.id || `${index}-${scalar(item)}`}>
            <StructuredData value={item} empty={empty} />
          </div>
        ))}
      </div>
    );
  }
  if (typeof value === "object") {
    return (
      <dl className="data-grid">
        {Object.entries(value).map(([key, item]) => (
          <div className="data-row" key={key}>
            <dt>{key}</dt>
            <dd>{typeof item === "object" && item !== null ? <StructuredData value={item} empty={empty} /> : scalar(item)}</dd>
          </div>
        ))}
      </dl>
    );
  }
  return <span>{scalar(value)}</span>;
}
