import { BarChart3, Download, FileOutput, RefreshCw } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { api } from "../../api/client";
import StructuredData, { downloadHref } from "../shared/StructuredData";


const VIEWS = [
  ["overview", "概览"], ["weekly", "周对比"], ["monthly", "月对比"], ["trends", "趋势"],
];


export default function AnalysisPage({ client = api }) {
  const [active, setActive] = useState("overview");
  const [data, setData] = useState(null);
  const [summary, setSummary] = useState(null);
  const [download, setDownload] = useState(null);
  const [exports, setExports] = useState([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const load = useCallback(async (view) => {
    setBusy(true); setError("");
    try { const response = await client.request(`/api/v1/analysis/${view}`); setData(response.data); setActive(view); }
    catch (requestError) { setError(requestError.message || "无法加载分析"); }
    finally { setBusy(false); }
  }, [client]);
  const loadExports = useCallback(async () => {
    try {
      const response = await client.request("/api/v1/exports");
      setExports(response.data?.exports || []);
    } catch (requestError) {
      setError(requestError.message || "无法加载导出历史");
    }
  }, [client]);
  useEffect(() => { load("overview"); loadExports(); }, [load, loadExports]);
  const generate = async (kind) => {
    setBusy(true); setError("");
    try {
      const response = await client.request(`/api/v1/analysis/${kind}`, { method: "POST" });
      if (kind === "summary") setSummary(response.data);
      else {
        setDownload(response.data?.download || null);
        await loadExports();
      }
    } catch (requestError) { setError(requestError.message || "生成失败"); }
    finally { setBusy(false); }
  };
  return (
    <section className="workspace-view feature-page">
      <header className="view-heading feature-heading"><div><p className="eyebrow">有效记录投影</p><h1>分析</h1></div><div className="header-actions"><button className="button button-secondary" type="button" disabled={busy} onClick={() => generate("summary")}><RefreshCw aria-hidden="true" size={17} />生成摘要</button><button className="button button-primary" type="button" disabled={busy} onClick={() => generate("report")}><FileOutput aria-hidden="true" size={17} />生成报告</button></div></header>
      {error ? <div className="inline-alert" role="alert">{error}</div> : null}
      {download && downloadHref(download) ? <a className="download-link" href={downloadHref(download)}><Download aria-hidden="true" size={16} />下载 {download}</a> : null}
      {exports.length ? <section className="feature-band export-history"><h2>导出历史</h2><div className="record-list">{exports.filter((item) => item.name !== download).map((item) => <a className="download-link" key={item.name} href={downloadHref(item.name)}><Download aria-hidden="true" size={16} />下载 {item.name}</a>)}</div></section> : null}
      <div className="tab-strip" role="tablist" aria-label="分析视图">{VIEWS.map(([value, label]) => <button role="tab" aria-selected={active === value} key={value} type="button" onClick={() => load(value)}>{label}</button>)}</div>
      <section className="feature-band" aria-live="polite"><div className="section-title"><BarChart3 aria-hidden="true" size={18} /><h2>{VIEWS.find(([value]) => value === active)?.[1]}</h2></div>{busy && !data ? <p className="empty-copy">正在加载</p> : <StructuredData value={data} />}</section>
      {summary ? <section className="feature-band"><h2>最新摘要</h2><StructuredData value={summary} /></section> : null}
    </section>
  );
}
