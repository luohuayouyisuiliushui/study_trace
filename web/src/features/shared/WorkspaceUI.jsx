import { ChevronDown } from "lucide-react";

import StructuredData from "./StructuredData";
import { stateLabel, statusTone } from "./presentation";


export function PageHeader({ eyebrow, title, meta, actions }) {
  return (
    <header className="page-header">
      <div className="page-header-copy">
        {eyebrow ? <p className="eyebrow">{eyebrow}</p> : null}
        <div className="page-title-row">
          <h1>{title}</h1>
          {meta ? <span className="page-header-meta">{meta}</span> : null}
        </div>
      </div>
      {actions ? <div className="page-header-actions">{actions}</div> : null}
    </header>
  );
}


export function StatusBadge({ value, label, tone }) {
  const rawValue = value === null || value === undefined ? "" : String(value);
  return (
    <span
      className="status-badge"
      data-tone={tone || statusTone(value)}
      data-raw-value={rawValue}
    >
      {label || stateLabel(value)}
    </span>
  );
}


export function EmptyState({ icon: Icon, title, detail, action }) {
  return (
    <div className="empty-state" role="status" aria-label={title}>
      {Icon ? <Icon aria-hidden="true" size={20} /> : null}
      <strong>{title}</strong>
      {detail ? <p>{detail}</p> : null}
      {action || null}
    </div>
  );
}


export function InlineState({ tone = "neutral", role, children }) {
  return (
    <div className="inline-state" data-tone={tone} role={role || (tone === "danger" ? "alert" : "status")}>
      {children}
    </div>
  );
}


export function TechnicalDetails({ value, summary = "技术详情" }) {
  if (value === null || value === undefined) return null;
  return (
    <details className="technical-details">
      <summary><ChevronDown aria-hidden="true" size={16} />{summary}</summary>
      <div className="technical-details-body"><StructuredData value={value} /></div>
    </details>
  );
}
