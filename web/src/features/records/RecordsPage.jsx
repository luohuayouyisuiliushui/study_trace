import { Download, FileClock, History, PenLine, Save } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";

import { api } from "../../api/client";
import { downloadHref } from "../shared/StructuredData";
import { displayLabel, outcomeLabel } from "../shared/presentation";
import { EmptyState, PageHeader, StatusBadge, TechnicalDetails } from "../shared/WorkspaceUI";
import GuidedCheckin from "./GuidedCheckin";


const EMPTY_FORM = {
  type: "study", content: "", durationHours: "", category: "", stuckPoint: "",
  nextStart: "", blocks: "", sleepHours: "", mastery: "", materialType: "",
  actionType: "", v7TaskRef: "", estimateMinutes: "", outcome: "", varianceReason: "",
  taskMode: "", supportLevel: "", outcomeSummary: "", evidence: "", blocker: "",
  nextCheckpoint: "", notes: "", restReason: "", recordDate: "",
};

const ORDINARY_CORRECTIONS = [
  "date", "content", "category", "blocks", "stuck_point", "next_start",
  "task_mode", "support_level", "notes", "estimate_minutes", "variance_reason",
  "outcome", "outcome_summary", "blocker", "next_checkpoint", "duration_hours",
];
const CORRECTION_CHOICES = {
  outcome: ["done", "partial", "deferred", "blocked"],
  task_mode: ["稳固", "挑战"],
  support_level: ["独立", "查文档", "与 AI 协作"],
};
const RECORD_TYPE_LABELS = { study: "学习", rest: "休息" };
const AUDIT_TYPE_LABELS = { record_correction: "记录更正", record_revocation: "记录撤销" };


function splitValues(value) {
  return String(value || "").split(/[\n,]/).map((item) => item.trim()).filter(Boolean);
}

function recordPayload(form) {
  if (form.type === "rest") {
    return { type: "rest", restReason: form.restReason, notes: form.notes, ...(form.recordDate ? { recordDate: form.recordDate } : {}) };
  }
  const payload = { type: "study" };
  const textFields = ["content", "category", "stuckPoint", "nextStart", "v7TaskRef", "varianceReason", "taskMode", "supportLevel", "outcomeSummary", "blocker", "nextCheckpoint", "notes", "outcome"];
  for (const field of textFields) if (form[field]) payload[field] = form[field];
  for (const field of ["durationHours", "sleepHours"]) if (form[field] !== "") payload[field] = Number(form[field]);
  for (const field of ["mastery", "estimateMinutes"]) if (form[field] !== "") payload[field] = Number(form[field]);
  const blocks = splitValues(form.blocks).map(Number).filter(Number.isInteger);
  if (blocks.length) payload.blocks = blocks;
  for (const field of ["materialType", "actionType", "evidence"]) {
    const values = splitValues(form[field]);
    if (values.length) payload[field] = values;
  }
  if (form.recordDate) payload.recordDate = form.recordDate;
  return payload;
}


function correctionValue(field, value) {
  if (field === "blocks") return splitValues(value).map(Number).filter(Number.isInteger);
  if (field === "estimate_minutes") return Number.parseInt(value, 10);
  if (field === "duration_hours") return Number(value);
  return value;
}


function CorrectionInput({ field, value, onChange }) {
  const choices = CORRECTION_CHOICES[field];
  if (choices) return <select aria-label="更正值" value={value} onChange={(event) => onChange(event.target.value)}><option value="">请选择</option>{choices.map((choice) => <option key={choice} value={choice}>{field === "outcome" ? outcomeLabel(choice) : choice}</option>)}</select>;
  if (field === "date") return <input aria-label="更正值" type="date" value={value} onChange={(event) => onChange(event.target.value)} />;
  if (["estimate_minutes", "duration_hours"].includes(field)) return <input aria-label="更正值" type="number" min="0" step={field === "duration_hours" ? "0.1" : "1"} value={value} onChange={(event) => onChange(event.target.value)} />;
  return <textarea aria-label="更正值" value={value} onChange={(event) => onChange(event.target.value)} />;
}


function RecordForm({ mode, busy, onSave }) {
  const [form, setForm] = useState(EMPTY_FORM);
  const [confirmed, setConfirmed] = useState(false);
  const update = (field, value) => setForm((current) => ({ ...current, [field]: value }));
  const modeLabel = mode === "checkin" ? "引导式记录" : "普通记录";
  return (
    <form className="operation-form" aria-label="记录表单" onSubmit={(event) => {
      event.preventDefault();
      onSave({ ...recordPayload(form), confirmed: true }).then(() => {
        setForm(EMPTY_FORM);
        setConfirmed(false);
      }).catch(() => {});
    }}>
      <div className="form-grid form-grid-three">
        <label>记录类型<select value={form.type} onChange={(event) => update("type", event.target.value)}><option value="study">学习</option><option value="rest">休息</option></select></label>
        <label>记录日期<input type="date" value={form.recordDate} onChange={(event) => update("recordDate", event.target.value)} /></label>
        {form.type === "study" ? <label>学习时长（小时）<input type="number" min="0" step="0.1" value={form.durationHours} onChange={(event) => update("durationHours", event.target.value)} /></label> : null}
      </div>
      {form.type === "rest" ? (
        <><label>休息原因<textarea value={form.restReason} onChange={(event) => update("restReason", event.target.value)} /></label><label>备注<textarea value={form.notes} onChange={(event) => update("notes", event.target.value)} /></label></>
      ) : (
        <>
          <label>学习内容<textarea value={form.content} onChange={(event) => update("content", event.target.value)} /></label>
          <div className="form-grid form-grid-three">
            <label>类别<input value={form.category} onChange={(event) => update("category", event.target.value)} /></label>
            <label>结果<select value={form.outcome} onChange={(event) => update("outcome", event.target.value)}><option value="">未选择</option><option value="done">已完成</option><option value="partial">部分完成</option><option value="deferred">已延期</option><option value="blocked">已阻塞</option></select></label>
            <label>支持层级<select value={form.supportLevel} onChange={(event) => update("supportLevel", event.target.value)}><option value="">未选择</option><option value="独立">独立</option><option value="查文档">查文档</option><option value="与 AI 协作">与 AI 协作</option></select></label>
          </div>
          <details className="form-details"><summary>更多记录字段</summary>
            <div className="form-grid form-grid-three">
              <label>学习块<input value={form.blocks} onChange={(event) => update("blocks", event.target.value)} /></label>
              <label>睡眠小时<input type="number" min="0" step="0.1" value={form.sleepHours} onChange={(event) => update("sleepHours", event.target.value)} /></label>
              <label>掌握度<input type="number" min="1" max="5" value={form.mastery} onChange={(event) => update("mastery", event.target.value)} /></label>
              <label>材料类型<input value={form.materialType} onChange={(event) => update("materialType", event.target.value)} /></label>
              <label>学习动作<input value={form.actionType} onChange={(event) => update("actionType", event.target.value)} /></label>
              <label>v7 任务引用<input value={form.v7TaskRef} onChange={(event) => update("v7TaskRef", event.target.value)} /></label>
              <label>预估分钟<input type="number" min="0" value={form.estimateMinutes} onChange={(event) => update("estimateMinutes", event.target.value)} /></label>
              <label>任务模式<select value={form.taskMode} onChange={(event) => update("taskMode", event.target.value)}><option value="">未选择</option><option value="稳固">稳固</option><option value="挑战">挑战</option></select></label>
              <label>下一检查点<input value={form.nextCheckpoint} onChange={(event) => update("nextCheckpoint", event.target.value)} /></label>
            </div>
            <label>卡点<textarea value={form.stuckPoint} onChange={(event) => update("stuckPoint", event.target.value)} /></label>
            <label>下一次起点<textarea value={form.nextStart} onChange={(event) => update("nextStart", event.target.value)} /></label>
            <label>实际完成<textarea value={form.outcomeSummary} onChange={(event) => update("outcomeSummary", event.target.value)} /></label>
            <label>偏差原因<textarea value={form.varianceReason} onChange={(event) => update("varianceReason", event.target.value)} /></label>
            <label>证据（每行一个）<textarea value={form.evidence} onChange={(event) => update("evidence", event.target.value)} /></label>
            <label>阻塞<textarea value={form.blocker} onChange={(event) => update("blocker", event.target.value)} /></label>
            <label>备注<textarea value={form.notes} onChange={(event) => update("notes", event.target.value)} /></label>
          </details>
        </>
      )}
      <label className="check-row"><input type="checkbox" checked={confirmed} onChange={(event) => setConfirmed(event.target.checked)} />确认追加{modeLabel}</label>
      <button className="button button-primary" type="submit" disabled={!confirmed || busy}><Save aria-hidden="true" size={17} />保存{modeLabel}</button>
    </form>
  );
}


export default function RecordsPage({ client = api }) {
  const [resource, setResource] = useState(null);
  const [mode, setMode] = useState("log");
  const [action, setAction] = useState(null);
  const [correction, setCorrection] = useState({ field: "outcome_summary", value: "", reason: "", confirmed: false });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [download, setDownload] = useState(null);
  const [filter, setFilter] = useState("");

  const load = useCallback(async () => {
    try { setResource(await client.request("/api/v1/records")); setError(""); }
    catch (requestError) { setError(requestError.message || "无法加载记录"); }
  }, [client]);
  useEffect(() => { load(); }, [load]);

  const mutate = async (path, options) => {
    setBusy(true); setError("");
    try { const response = await client.request(path, options); await load(); return response; }
    catch (requestError) { setError(requestError.message || "记录操作失败"); if (requestError?.status === 409) await load(); throw requestError; }
    finally { setBusy(false); }
  };
  const records = resource?.data?.records || [];
  const events = resource?.data?.audit_events || [];
  const visibleRecords = useMemo(() => {
    const query = filter.trim().toLowerCase();
    if (!query) return records;
    return records.filter((record) => [record.record_id, record.date, record.content, record.outcome_summary, record.rest_reason].some((value) => String(value || "").toLowerCase().includes(query)));
  }, [filter, records]);
  const activeRecord = useMemo(() => records.find((item) => item.record_id === action?.recordId), [action, records]);

  return (
    <section className="workspace-view feature-page">
      <PageHeader
        eyebrow="追加式事实记录"
        title="记录"
        meta={resource ? `${records.length} 条事实记录` : "正在读取"}
        actions={<button className="button button-secondary" type="button" disabled={busy} onClick={async () => { setBusy(true); setError(""); try { const response = await client.request("/api/v1/records/export", { method: "POST" }); setDownload(response.data?.download || null); } catch (requestError) { setError(requestError.message || "导出失败"); } finally { setBusy(false); } }}><Download aria-hidden="true" size={17} />导出 CSV</button>}
      />
      {error ? <div className="inline-alert" role="alert">{error}</div> : null}
      {download && downloadHref(download) ? <a className="download-link" href={downloadHref(download)}>下载 {download}</a> : null}
      <div className="records-workbench">
        <div className="records-primary">
          <div className="records-mode-heading">
            <div>
              <p className="eyebrow">新事实</p>
              <h2>追加记录</h2>
            </div>
            <div className="segmented-control" aria-label="记录方式"><button type="button" aria-pressed={mode === "log"} onClick={() => setMode("log")}>普通记录</button><button type="button" aria-pressed={mode === "checkin"} onClick={() => setMode("checkin")}>引导式记录</button></div>
          </div>
          {mode === "log" ? <RecordForm mode={mode} busy={busy} onSave={(body) => mutate("/api/v1/records/log", { method: "POST", etag: resource?.etag, body })} /> : <GuidedCheckin client={client} recordsEtag={resource?.etag} busy={busy} onSaved={(response) => { if (response?.etag) setResource((current) => current ? { ...current, etag: response.etag } : current); return load(); }} onError={setError} />}
        </div>

        <aside className="records-context" aria-label="记录上下文">
          <section className="feature-band records-history" aria-labelledby="history-title">
            <div className="section-title"><History aria-hidden="true" size={18} /><h2 id="history-title">记录历史</h2></div>
            <label className="filter-field">筛选记录<input aria-label="筛选记录" type="search" value={filter} onChange={(event) => setFilter(event.target.value)} /></label>
            {!resource ? <EmptyState title="正在加载记录" /> : visibleRecords.length ? (
              <div className="record-list">
                {visibleRecords.map((record) => (
                  <article className={`record-row${activeRecord?.record_id === record.record_id ? " is-selected" : ""}`} key={record.record_id}>
                    <div className="record-summary">
                      <div className="record-row-heading">
                        <strong>{record.content || record.outcome_summary || record.rest_reason || displayLabel(record.type, RECORD_TYPE_LABELS)}</strong>
                        {record.outcome ? <StatusBadge value={record.outcome} label={outcomeLabel(record.outcome)} /> : null}
                      </div>
                      <span>{record.date || "未标日期"}{record.duration_hours !== undefined ? ` · ${record.duration_hours} 小时` : ""}{record.support_level ? ` · ${record.support_level}` : ""}</span>
                      <span className="record-technical-id">{record.record_id}</span>
                      <TechnicalDetails value={{
                        authority: record.authority,
                        checkpoint_id: record.checkpoint_id,
                        outcome: record.outcome,
                      }} summary="记录详情" />
                    </div>
                    <div className="row-actions"><button className="icon-button" type="button" title={`纠正 ${record.record_id}`} aria-label={`纠正 ${record.record_id}`} onClick={() => { setAction({ kind: "correction", recordId: record.record_id }); setCorrection({ field: "outcome_summary", value: "", reason: "", confirmed: false }); }}><PenLine aria-hidden="true" size={16} /></button></div>
                  </article>
                ))}
              </div>
            ) : <EmptyState title="暂无匹配记录" detail="调整筛选条件后重试。" />}
          </section>

          {action?.kind === "correction" && activeRecord ? <section className="action-panel"><h2>追加更正</h2><p className="action-panel-target">{activeRecord.record_id}</p><label>更正字段<select aria-label="更正字段" value={correction.field} onChange={(event) => setCorrection((current) => ({ ...current, field: event.target.value, value: "", confirmed: false }))}>{(activeRecord.authority === "confirmed_closeout_v1" ? ["outcome_summary", "blocker", "notes"] : ORDINARY_CORRECTIONS).map((field) => <option key={field} value={field}>{field}</option>)}</select></label><label>更正值<CorrectionInput field={correction.field} value={correction.value} onChange={(value) => setCorrection((current) => ({ ...current, value, confirmed: false }))} /></label><label>更正原因<textarea aria-label="更正原因" value={correction.reason} onChange={(event) => setCorrection((current) => ({ ...current, reason: event.target.value, confirmed: false }))} /></label><label className="check-row"><input type="checkbox" aria-label="确认追加更正" checked={correction.confirmed} onChange={(event) => setCorrection((current) => ({ ...current, confirmed: event.target.checked }))} />确认追加更正</label><div className="panel-actions"><button type="button" className="button button-secondary" onClick={() => { setAction(null); setCorrection({ field: "outcome_summary", value: "", reason: "", confirmed: false }); }}>取消</button><button type="button" className="button button-primary" disabled={!correction.reason.trim() || !correction.value || !correction.confirmed || busy} onClick={() => mutate(`/api/v1/records/${activeRecord.record_id}/corrections`, { method: "POST", etag: resource.etag, body: { changes: { [correction.field]: correctionValue(correction.field, correction.value) }, reason: correction.reason, confirmed: true } }).then(() => { setAction(null); setCorrection({ field: "outcome_summary", value: "", reason: "", confirmed: false }); }).catch(() => {})}>追加更正</button></div></section> : null}

          <section className="feature-band" aria-labelledby="audit-title">
            <div className="section-title"><FileClock aria-hidden="true" size={18} /><h2 id="audit-title">审计事件</h2></div>
            {events.length ? <div className="record-list">{events.map((event) => <article className="record-row audit-row" key={event.record_id}><div><strong>{displayLabel(event.type, AUDIT_TYPE_LABELS)}</strong><span>{event.target_record_id}</span><p>{event.reason}</p><TechnicalDetails value={{ type: event.type, record_id: event.record_id }} summary="事件详情" /></div></article>)}</div> : <EmptyState title="暂无更正或撤销事件" />}
          </section>
        </aside>
      </div>
    </section>
  );
}
