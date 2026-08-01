import { AlertTriangle, Database, RefreshCw, ShieldCheck } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { api } from "../../api/client";
import { PageHeader, StatusBadge, TechnicalDetails } from "../shared/WorkspaceUI";


const INTEGRATION_LABELS = {
  study_assistant: "理论服务",
  ai: "AI 草稿",
  joplin: "Joplin 笔记",
};


function IntegrationHealth({ health }) {
  const integrations = Object.entries(health || {});
  if (!integrations.length) return <p className="empty-copy">正在读取集成状态</p>;
  return (
    <div className="health-list">
      {integrations.map(([key, value]) => {
        const configured = value?.configured;
        return (
          <div className="health-row" key={key}>
            <div><strong>{INTEGRATION_LABELS[key] || key}</strong><code>{key}</code></div>
            <StatusBadge value={configured} label={configured ? "已配置" : "未配置"} tone={configured ? "success" : "warning"} />
          </div>
        );
      })}
    </div>
  );
}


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
      <PageHeader
        eyebrow="本地维护与净化状态"
        title="工具"
        actions={<button className="button button-secondary" type="button" disabled={busy} onClick={load}><RefreshCw aria-hidden="true" size={17} />刷新状态</button>}
      />
      {error ? <div className="inline-alert" role="alert"><AlertTriangle aria-hidden="true" size={18} />{error}</div> : null}
      <section className="tools-workspace" aria-labelledby="workspace-status-title">
        <h2 id="workspace-status-title">工作区状态</h2>
        <div className="tools-status-grid">
          <section className="tools-status-section">
            <div className="section-title"><ShieldCheck aria-hidden="true" size={18} /><h3>数据校验</h3><StatusBadge value={validation?.ok} label={validation?.ok ? "通过" : "需检查"} /></div>
            <div className="validation-summary"><span>有效记录</span><strong>{validation?.records ?? "未记录"}</strong><span>问题</span><strong>{validation?.issues?.length ?? "未记录"}</strong></div>
            <TechnicalDetails value={validation} summary="校验详情" />
          </section>
          <section className="tools-status-section">
            <div className="section-title"><h3>集成健康</h3></div>
            <IntegrationHealth health={health} />
            <TechnicalDetails value={health} summary="集成技术详情" />
          </section>
        </div>
      </section>
      <section className="tools-danger" aria-labelledby="danger-title">
        <div className="danger-heading"><AlertTriangle aria-hidden="true" size={19} /><div><p className="eyebrow">需要精确确认</p><h2 id="danger-title">危险操作</h2></div></div>
        <div className="danger-workflows">
          <section className="danger-zone"><div className="section-title"><AlertTriangle aria-hidden="true" size={18} /><h3>撤销检查点完成事件</h3></div><label>撤销记录<select aria-label="撤销记录" value={revocation.recordId} onChange={(event) => selectRevocation(event.target.value)}><option value="">请选择已确认记录</option>{closeouts.map((record) => <option key={record.record_id} value={record.record_id}>{record.content || record.outcome_summary || record.record_id}</option>)}</select></label>{revocationImpact ? <div className="revocation-impact"><div className="health-row"><div><strong>检查点将重新打开</strong><code>checkpoint_will_reopen</code></div><StatusBadge value={revocationImpact.checkpoint_will_reopen} label={revocationImpact.checkpoint_will_reopen ? "是" : "否"} /></div><div className="health-row"><div><strong>需要重新批准</strong><code>reapproval_required</code></div><StatusBadge value={revocationImpact.reapproval_required} label={revocationImpact.reapproval_required ? "是" : "否"} /></div><TechnicalDetails value={revocationImpact} summary="撤销影响详情" /></div> : null}<label>撤销原因<textarea aria-label="撤销原因" value={revocation.reason} onChange={(event) => setRevocation((current) => ({ ...current, reason: event.target.value }))} /></label><label>输入检查点 ID<input aria-label="输入检查点 ID" value={revocation.checkpointConfirmation} onChange={(event) => setRevocation((current) => ({ ...current, checkpointConfirmation: event.target.value }))} /></label><button className="button button-danger" type="button" disabled={busy || !revocationImpact || !revocation.reason.trim() || revocation.checkpointConfirmation !== revocationImpact?.checkpoint_id} onClick={revoke}>确认追加撤销</button></section>
          <section className="danger-zone"><div className="section-title"><Database aria-hidden="true" size={18} /><h3>旧数据迁移</h3></div><TechnicalDetails value={preflight} summary="迁移预检详情" /><label>迁移确认<input aria-label="迁移确认" value={confirmation} onChange={(event) => setConfirmation(event.target.value)} /></label><button className="button button-danger" type="button" disabled={busy || !preflight?.ok || confirmation !== "MIGRATE"} onClick={migrate}>执行迁移</button>{migration ? <div className="success-notice" role="status"><TechnicalDetails value={migration} summary="迁移结果" /></div> : null}</section>
        </div>
      </section>
    </section>
  );
}
