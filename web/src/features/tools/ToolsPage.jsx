import { AlertTriangle, Database, RefreshCw, ShieldCheck } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { api } from "../../api/client";
import StructuredData from "../shared/StructuredData";


export default function ToolsPage({ client = api }) {
  const [validation, setValidation] = useState(null);
  const [preflight, setPreflight] = useState(null);
  const [health, setHealth] = useState(null);
  const [migration, setMigration] = useState(null);
  const [recordsResource, setRecordsResource] = useState(null);
  const [revocation, setRevocation] = useState({ recordId: "", reason: "", checkpointConfirmation: "" });
  const [revocationImpact, setRevocationImpact] = useState(null);
  const [confirmation, setConfirmation] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const load = useCallback(async () => {
    try {
      const [validateResponse, preflightResponse, healthResponse, recordsResponse] = await Promise.all([
        client.request("/api/v1/maintenance/validate"), client.request("/api/v1/maintenance/migration/preflight"), client.request("/api/v1/integrations/health"), client.request("/api/v1/records"),
      ]);
      setValidation(validateResponse.data); setPreflight(preflightResponse.data); setHealth(healthResponse.data); setRecordsResource(recordsResponse); setError("");
    } catch (requestError) { setError(requestError.message || "无法加载工具状态"); }
  }, [client]);
  useEffect(() => { load(); }, [load]);
  const migrate = async () => {
    setBusy(true); setError("");
    try { const response = await client.request("/api/v1/maintenance/migration", { method: "POST", body: { confirmation } }); setMigration(response.data); setConfirmation(""); await load(); }
    catch (requestError) { setError(requestError.message || "迁移失败"); }
    finally { setBusy(false); }
  };
  const closeouts = (recordsResource?.data?.records || []).filter((record) => record.authority === "confirmed_closeout_v1" && !record.completion_revoked);
  const selectRevocation = async (recordId) => {
    setRevocation({ recordId, reason: "", checkpointConfirmation: "" });
    setRevocationImpact(null);
    if (!recordId) return;
    try {
      const response = await client.request(`/api/v1/records/${recordId}/revocation-preview`);
      setRevocationImpact(response.data?.impact || null);
    } catch (requestError) { setError(requestError.message || "无法预览撤销影响"); }
  };
  const revoke = async () => {
    setBusy(true); setError("");
    try {
      const response = await client.request(`/api/v1/records/${revocation.recordId}/revocations`, {
        method: "POST", etag: recordsResource?.etag,
        body: { reason: revocation.reason, checkpointConfirmation: revocation.checkpointConfirmation },
      });
      if (response?.etag) setRecordsResource((current) => current ? { ...current, etag: response.etag } : current);
      setRevocation({ recordId: "", reason: "", checkpointConfirmation: "" }); setRevocationImpact(null); await load();
    } catch (requestError) { setError(requestError.message || "撤销失败"); }
    finally { setBusy(false); }
  };
  return (
    <section className="workspace-view feature-page">
      <header className="view-heading feature-heading"><div><p className="eyebrow">本地维护与净化状态</p><h1>工具</h1></div><button className="button button-secondary" type="button" disabled={busy} onClick={load}><RefreshCw aria-hidden="true" size={17} />刷新状态</button></header>
      {error ? <div className="inline-alert" role="alert"><AlertTriangle aria-hidden="true" size={18} />{error}</div> : null}
      <div className="split-bands"><section className="feature-band"><div className="section-title"><ShieldCheck aria-hidden="true" size={18} /><h2>数据校验</h2></div><StructuredData value={validation} /></section><section className="feature-band"><h2>集成健康</h2><StructuredData value={health} /></section></div>
      <section className="feature-band danger-zone"><div className="section-title"><AlertTriangle aria-hidden="true" size={18} /><h2>撤销检查点完成事件</h2></div><label>撤销记录<select aria-label="撤销记录" value={revocation.recordId} onChange={(event) => selectRevocation(event.target.value)}><option value="">请选择已确认记录</option>{closeouts.map((record) => <option key={record.record_id} value={record.record_id}>{record.content || record.outcome_summary || record.record_id}</option>)}</select></label>{revocationImpact ? <StructuredData value={revocationImpact} /> : null}<label>撤销原因<textarea aria-label="撤销原因" value={revocation.reason} onChange={(event) => setRevocation((current) => ({ ...current, reason: event.target.value }))} /></label><label>输入检查点 ID<input aria-label="输入检查点 ID" value={revocation.checkpointConfirmation} onChange={(event) => setRevocation((current) => ({ ...current, checkpointConfirmation: event.target.value }))} /></label><button className="button button-danger" type="button" disabled={busy || !revocationImpact || !revocation.reason.trim() || revocation.checkpointConfirmation !== revocationImpact?.checkpoint_id} onClick={revoke}>确认追加撤销</button></section>
      <section className="feature-band danger-zone"><div className="section-title"><Database aria-hidden="true" size={18} /><h2>旧数据迁移</h2></div><StructuredData value={preflight} /><label>迁移确认<input aria-label="迁移确认" value={confirmation} onChange={(event) => setConfirmation(event.target.value)} /></label><button className="button button-danger" type="button" disabled={busy || !preflight?.ok || confirmation !== "MIGRATE"} onClick={migrate}>执行迁移</button>{migration ? <div className="success-notice" role="status"><StructuredData value={migration} /></div> : null}</section>
    </section>
  );
}
