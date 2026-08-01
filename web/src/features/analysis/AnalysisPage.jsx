import { BarChart3, Download, FileOutput, RefreshCw } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { api } from "../../api/client";
import { downloadHref } from "../shared/StructuredData";
import { InlineState, PageHeader, TechnicalDetails } from "../shared/WorkspaceUI";
import { ComparisonBars, MetricGrid, TrendChart } from "./AnalysisVisuals";
import { comparisonMetrics, overviewMetrics, trendPoints } from "./analysisPresentation";


const VIEWS = [
  ["overview", "概览"], ["weekly", "周对比"], ["monthly", "月对比"], ["trends", "趋势"],
];


function AnalysisView({ active, data }) {
  if (active === "overview") return <MetricGrid metrics={overviewMetrics(data)} />;
  if (active === "weekly") return <ComparisonBars metrics={comparisonMetrics(data, "this_week", "last_week")} currentLabel="本周" previousLabel="上周" />;
  if (active === "monthly") return <ComparisonBars metrics={comparisonMetrics(data, "this_month", "last_month")} currentLabel="本月" previousLabel="上月" />;
  return <TrendChart points={trendPoints(data)} />;
}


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
      <PageHeader
        eyebrow="有效记录投影"
        title="分析"
        meta={VIEWS.find(([value]) => value === active)?.[1]}
        actions={<><button className="button button-secondary" type="button" disabled={busy} onClick={() => generate("summary")}><RefreshCw aria-hidden="true" size={17} />生成摘要</button><button className="button button-primary" type="button" disabled={busy} onClick={() => generate("report")}><FileOutput aria-hidden="true" size={17} />生成报告</button></>}
      />
      {error ? <div className="inline-alert" role="alert">{error}</div> : null}
      {download && downloadHref(download) ? <a className="download-link" href={downloadHref(download)}><Download aria-hidden="true" size={16} />下载 {download}</a> : null}
      <div className="tab-strip" role="tablist" aria-label="分析视图">{VIEWS.map(([value, label]) => <button role="tab" aria-selected={active === value} key={value} type="button" onClick={() => load(value)}>{label}</button>)}</div>
      <div className="analysis-workbench">
        <section className="analysis-primary" aria-live="polite" aria-labelledby="analysis-view-title">
          <div className="section-title"><BarChart3 aria-hidden="true" size={18} /><h2 id="analysis-view-title">{VIEWS.find(([value]) => value === active)?.[1]}</h2></div>
          {busy && !data ? <InlineState tone="info">正在加载</InlineState> : <AnalysisView active={active} data={data} />}
        </section>
        <aside className="analysis-context" aria-label="分析上下文">
          <section className="analysis-context-section">
            <h2>数据来源</h2>
            <TechnicalDetails value={data} summary="完整分析数据" />
          </section>
          {summary ? <section className="analysis-context-section"><h2>最新摘要</h2><TechnicalDetails value={summary} summary="摘要详情" /></section> : null}
          {exports.length ? <section className="analysis-context-section export-history"><h2>导出历史</h2><div className="record-list">{exports.filter((item) => item.name !== download).map((item) => <a className="download-link" key={item.name} href={downloadHref(item.name)}><Download aria-hidden="true" size={16} />下载 {item.name}</a>)}</div></section> : null}
        </aside>
      </div>
    </section>
  );
}
