import { AlertTriangle, Database, RefreshCw, ShieldCheck } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { api } from "../../api/client";
import StructuredData from "../shared/StructuredData";


export default function ToolsPage({ client = api }) {
  const [validation, setValidation] = useState(null);
  const [preflight, setPreflight] = useState(null);
  const [health, setHealth] = useState(null);
  const [migration, setMigration] = useState(null);
  const [confirmation, setConfirmation] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const load = useCallback(async () => {
    try {
      const [validateResponse, preflightResponse, healthResponse] = await Promise.all([
        client.request("/api/v1/maintenance/validate"), client.request("/api/v1/maintenance/migration/preflight"), client.request("/api/v1/integrations/health"),
      ]);
      setValidation(validateResponse.data); setPreflight(preflightResponse.data); setHealth(healthResponse.data); setError("");
    } catch (requestError) { setError(requestError.message || "无法加载工具状态"); }
  }, [client]);
  useEffect(() => { load(); }, [load]);
  const migrate = async () => {
    setBusy(true); setError("");
    try { const response = await client.request("/api/v1/maintenance/migration", { method: "POST", body: { confirmation } }); setMigration(response.data); setConfirmation(""); await load(); }
    catch (requestError) { setError(requestError.message || "迁移失败"); }
    finally { setBusy(false); }
  };
  return (
    <section className="workspace-view feature-page">
      <header className="view-heading feature-heading"><div><p className="eyebrow">本地维护与净化状态</p><h1>工具</h1></div><button className="button button-secondary" type="button" disabled={busy} onClick={load}><RefreshCw aria-hidden="true" size={17} />刷新状态</button></header>
      {error ? <div className="inline-alert" role="alert"><AlertTriangle aria-hidden="true" size={18} />{error}</div> : null}
      <div className="split-bands"><section className="feature-band"><div className="section-title"><ShieldCheck aria-hidden="true" size={18} /><h2>数据校验</h2></div><StructuredData value={validation} /></section><section className="feature-band"><h2>集成健康</h2><StructuredData value={health} /></section></div>
      <section className="feature-band danger-zone"><div className="section-title"><Database aria-hidden="true" size={18} /><h2>旧数据迁移</h2></div><StructuredData value={preflight} /><label>迁移确认<input aria-label="迁移确认" value={confirmation} onChange={(event) => setConfirmation(event.target.value)} /></label><button className="button button-danger" type="button" disabled={busy || !preflight?.ok || confirmation !== "MIGRATE"} onClick={migrate}>执行迁移</button>{migration ? <div className="success-notice" role="status"><StructuredData value={migration} /></div> : null}</section>
    </section>
  );
}
