import { CheckCircle2, Download, FileCheck2, Save } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { api } from "../../api/client";
import StructuredData, { downloadHref } from "../shared/StructuredData";


export default function PlanPage({ client = api }) {
  const [plan, setPlan] = useState(null);
  const [syllabus, setSyllabus] = useState(null);
  const [reviews, setReviews] = useState([]);
  const [recordsEtag, setRecordsEtag] = useState(null);
  const [check, setCheck] = useState(null);
  const [download, setDownload] = useState(null);
  const [reviewForm, setReviewForm] = useState({ result: "passed", evidence: "", confirmed: false });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const load = useCallback(async () => {
    try {
      const [planResponse, syllabusResponse, reviewResponse, recordsResponse] = await Promise.all([
        client.request("/api/v1/plan"), client.request("/api/v1/analysis/syllabus"),
        client.request("/api/v1/reviews"), client.request("/api/v1/records"),
      ]);
      setPlan(planResponse.data); setSyllabus(syllabusResponse.data); setReviews(reviewResponse.data?.reviews || []); setRecordsEtag(recordsResponse.etag); setError("");
    } catch (requestError) { setError(requestError.message || "无法加载计划与复习"); }
  }, [client]);
  useEffect(() => { load(); }, [load]);
  const firstReview = reviews[0];
  const firstReviewId = firstReview ? `${firstReview.source_record_id}:${firstReview.interval_days}` : "";
  useEffect(() => {
    setReviewForm({ result: "passed", evidence: "", confirmed: false });
  }, [firstReviewId]);
  const run = async (operation) => { setBusy(true); setError(""); try { return await operation(); } catch (requestError) { setError(requestError.message || "操作失败"); throw requestError; } finally { setBusy(false); } };
  return (
    <section className="workspace-view feature-page">
      <header className="view-heading feature-heading"><div><p className="eyebrow">人工批准与派生进度分离</p><h1>计划与复习</h1></div><div className="header-actions"><button className="button button-secondary" type="button" disabled={busy} onClick={() => run(() => client.request("/api/v1/plan/check")).then((response) => setCheck(response.data)).catch(() => {})}><FileCheck2 aria-hidden="true" size={17} />检查计划镜像</button><button className="button button-primary" type="button" disabled={busy} onClick={() => run(() => client.request("/api/v1/plan/export", { method: "POST" })).then((response) => setDownload(response.data?.download || null)).catch(() => {})}><Download aria-hidden="true" size={17} />导出计划</button></div></header>
      {error ? <div className="inline-alert" role="alert">{error}</div> : null}
      {download && downloadHref(download) ? <a className="download-link" href={downloadHref(download)}>下载 {download}</a> : null}
      <div className="split-bands"><section className="feature-band"><h2>计划进度</h2><StructuredData value={plan} /></section><section className="feature-band"><h2>知识树</h2><StructuredData value={syllabus} /></section></div>
      {check ? <section className={`feature-band ${check.ok ? "pass-band" : "warning-band"}`}><div className="section-title"><CheckCircle2 aria-hidden="true" size={18} /><h2>计划镜像检查</h2></div><StructuredData value={check} /></section> : null}
      <section className="feature-band"><h2>1 / 7 / 30 复习队列</h2>{reviews.length ? <div className="review-layout"><div className="record-list">{reviews.map((item) => <article className="record-row" key={item.id || `${item.source_record_id}-${item.interval_days}`}><div><strong>{item.source_record_id}</strong><span>{item.interval_days} 天 · {item.due_date}</span></div></article>)}</div>{firstReview ? <form className="operation-form compact-form" onSubmit={(event) => { event.preventDefault(); run(() => client.request("/api/v1/reviews", { method: "POST", etag: recordsEtag, body: { sourceRecordId: firstReview.source_record_id, intervalDays: firstReview.interval_days, result: reviewForm.result, evidence: reviewForm.evidence.split("\n").map((item) => item.trim()).filter(Boolean), confirmed: true } })).then(load).catch(() => {}); }}><label>复习结果<select value={reviewForm.result} onChange={(event) => setReviewForm((current) => ({ ...current, result: event.target.value }))}><option value="passed">通过</option><option value="failed">未通过</option></select></label><label>复习证据<textarea aria-label="复习证据" value={reviewForm.evidence} onChange={(event) => setReviewForm((current) => ({ ...current, evidence: event.target.value }))} /></label><label className="check-row"><input type="checkbox" checked={reviewForm.confirmed} onChange={(event) => setReviewForm((current) => ({ ...current, confirmed: event.target.checked }))} />确认追加复习记录</label><button className="button button-primary" type="submit" disabled={busy || !reviewForm.confirmed || !reviewForm.evidence.trim()}><Save aria-hidden="true" size={17} />保存复习</button></form> : null}</div> : <p className="empty-copy">当前没有到期复习</p>}</section>
    </section>
  );
}
