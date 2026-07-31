import { Download, FileClock, History, PenLine, RotateCcw, Save } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";

import { api } from "../../api/client";
import { downloadHref } from "../shared/StructuredData";


const EMPTY_FORM = {
  type: "study", content: "", durationHours: "", category: "", stuckPoint: "",
  nextStart: "", blocks: "", sleepHours: "", mastery: "", materialType: "",
  actionType: "", v7TaskRef: "", estimateMinutes: "", outcome: "", varianceReason: "",
  taskMode: "", supportLevel: "", outcomeSummary: "", evidence: "", blocker: "",
  nextCheckpoint: "", notes: "", restReason: "", recordDate: "",
};

const ORDINARY_CORRECTIONS = [
  "content", "category", "stuck_point", "next_start", "task_mode", "support_level",
  "notes", "estimate_minutes", "variance_reason", "outcome", "outcome_summary", "blocker", "next_checkpoint",
];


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


function RecordForm({ mode, busy, onSave }) {
  const [form, setForm] = useState(EMPTY_FORM);
  const [confirmed, setConfirmed] = useState(false);
  const update = (field, value) => setForm((current) => ({ ...current, [field]: value }));
  const modeLabel = mode === "checkin" ? "引导式记录" : "普通记录";
  return (
    <form className="operation-form" aria-label="记录表单" onSubmit={(event) => {
      event.preventDefault();
      onSave(recordPayload(form)).then(() => {
        setForm(EMPTY_FORM);
        setConfirmed(false);
      });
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
            <label>结果<select value={form.outcome} onChange={(event) => update("outcome", event.target.value)}><option value="">未选择</option><option value="done">done</option><option value="partial">partial</option><option value="deferred">deferred</option><option value="blocked">blocked</option></select></label>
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
  const [correction, setCorrection] = useState({ field: "outcome_summary", value: "", reason: "" });
  const [revocation, setRevocation] = useState({ reason: "", checkpointConfirmation: "" });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [download, setDownload] = useState(null);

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
  const activeRecord = useMemo(() => records.find((item) => item.record_id === action?.recordId), [action, records]);

  return (
    <section className="workspace-view feature-page">
      <header className="view-heading feature-heading"><div><p className="eyebrow">追加式事实记录</p><h1>记录</h1></div><button className="button button-secondary" type="button" onClick={async () => { const response = await client.request("/api/v1/records/export", { method: "POST" }); setDownload(response.data?.download || null); }}><Download aria-hidden="true" size={17} />导出 CSV</button></header>
      {error ? <div className="inline-alert" role="alert">{error}</div> : null}
      {download && downloadHref(download) ? <a className="download-link" href={downloadHref(download)}>下载 {download}</a> : null}
      <div className="segmented-control" aria-label="记录方式"><button type="button" aria-pressed={mode === "log"} onClick={() => setMode("log")}>普通记录</button><button type="button" aria-pressed={mode === "checkin"} onClick={() => setMode("checkin")}>引导式记录</button></div>
      <RecordForm mode={mode} busy={busy} onSave={(body) => mutate(`/api/v1/records/${mode}`, { method: "POST", etag: resource?.etag, body }).catch(() => {})} />

      <section className="feature-band" aria-labelledby="history-title"><div className="section-title"><History aria-hidden="true" size={18} /><h2 id="history-title">记录历史</h2></div>
        {!resource ? <p className="empty-copy">正在加载记录</p> : records.length ? <div className="record-list">{records.map((record) => <article className="record-row" key={record.record_id}><div><strong>{record.content || record.outcome_summary || record.rest_reason || record.type}</strong><span>{record.date || "未标日期"} · {record.record_id}</span></div><div className="row-actions"><button className="icon-button" type="button" title={`纠正 ${record.record_id}`} aria-label={`纠正 ${record.record_id}`} onClick={() => setAction({ kind: "correction", recordId: record.record_id })}><PenLine aria-hidden="true" size={16} /></button>{record.authority === "confirmed_closeout_v1" ? <button className="icon-button danger-icon" type="button" title={`撤销 ${record.record_id}`} aria-label={`撤销 ${record.record_id}`} onClick={() => setAction({ kind: "revocation", recordId: record.record_id })}><RotateCcw aria-hidden="true" size={16} /></button> : null}</div></article>)}</div> : <p className="empty-copy">暂无记录</p>}
      </section>

      {action?.kind === "correction" && activeRecord ? <section className="action-panel"><h2>追加更正</h2><label>更正字段<select value={correction.field} onChange={(event) => setCorrection((current) => ({ ...current, field: event.target.value }))}>{(activeRecord.authority === "confirmed_closeout_v1" ? ["outcome_summary", "blocker", "notes"] : ORDINARY_CORRECTIONS).map((field) => <option key={field} value={field}>{field}</option>)}</select></label><label>更正值<textarea aria-label="更正值" value={correction.value} onChange={(event) => setCorrection((current) => ({ ...current, value: event.target.value }))} /></label><label>更正原因<textarea aria-label="更正原因" value={correction.reason} onChange={(event) => setCorrection((current) => ({ ...current, reason: event.target.value }))} /></label><div className="panel-actions"><button type="button" className="button button-secondary" onClick={() => setAction(null)}>取消</button><button type="button" className="button button-primary" disabled={!correction.reason.trim() || busy} onClick={() => mutate(`/api/v1/records/${activeRecord.record_id}/corrections`, { method: "POST", etag: resource.etag, body: { changes: { [correction.field]: correction.value }, reason: correction.reason } }).then(() => setAction(null)).catch(() => {})}>追加更正</button></div></section> : null}
      {action?.kind === "revocation" && activeRecord ? <section className="action-panel danger-panel"><h2>撤销检查点完成事件</h2><label>撤销原因<textarea aria-label="撤销原因" value={revocation.reason} onChange={(event) => setRevocation((current) => ({ ...current, reason: event.target.value }))} /></label><label>输入检查点 ID<input aria-label="输入检查点 ID" value={revocation.checkpointConfirmation} onChange={(event) => setRevocation((current) => ({ ...current, checkpointConfirmation: event.target.value }))} /></label><div className="panel-actions"><button type="button" className="button button-secondary" onClick={() => setAction(null)}>取消</button><button type="button" className="button button-danger" disabled={busy || !revocation.reason.trim() || revocation.checkpointConfirmation !== activeRecord.checkpoint_id} onClick={() => mutate(`/api/v1/records/${activeRecord.record_id}/revocations`, { method: "POST", etag: resource.etag, body: revocation }).then(() => setAction(null)).catch(() => {})}>确认追加撤销</button></div></section> : null}

      <section className="feature-band" aria-labelledby="audit-title"><div className="section-title"><FileClock aria-hidden="true" size={18} /><h2 id="audit-title">审计事件</h2></div>{events.length ? <div className="record-list">{events.map((event) => <article className="record-row" key={event.record_id}><div><strong>{event.type}</strong><span>{event.target_record_id}</span><p>{event.reason}</p></div></article>)}</div> : <p className="empty-copy">暂无更正或撤销事件</p>}</section>
    </section>
  );
}
