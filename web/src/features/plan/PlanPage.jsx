import { CheckCircle2, Download, FileCheck2, Save } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { api } from "../../api/client";
import { downloadHref } from "../shared/StructuredData";
import { displayLabel } from "../shared/presentation";
import { EmptyState, PageHeader, StatusBadge, TechnicalDetails } from "../shared/WorkspaceUI";
import { planSummary, safePlanDetails } from "./planPresentation";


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
  const firstReviewId = firstReview ? (firstReview.id || `${firstReview.source_record_id}:${firstReview.interval_days}`) : "";
  useEffect(() => {
    setReviewForm({ result: "passed", evidence: "", confirmed: false });
  }, [firstReviewId]);
  const run = async (operation) => { setBusy(true); setError(""); try { return await operation(); } catch (requestError) { setError(requestError.message || "操作失败"); throw requestError; } finally { setBusy(false); } };
  const summary = planSummary(plan);
  return (
    <section className="workspace-view feature-page">
      <PageHeader
        eyebrow="人工批准与派生进度分离"
        title="计划与复习"
        meta={`计划 ${summary.version}`}
        actions={<><button className="button button-secondary" type="button" disabled={busy} onClick={() => run(() => client.request("/api/v1/plan/check")).then((response) => setCheck(response.data)).catch(() => {})}><FileCheck2 aria-hidden="true" size={17} />检查计划镜像</button><button className="button button-primary" type="button" disabled={busy} onClick={() => run(() => client.request("/api/v1/plan/export", { method: "POST" })).then((response) => setDownload(response.data?.download || null)).catch(() => {})}><Download aria-hidden="true" size={17} />导出计划</button></>}
      />
      {error ? <div className="inline-alert" role="alert">{error}</div> : null}
      {download && downloadHref(download) ? <a className="download-link" href={downloadHref(download)}>下载 {download}</a> : null}
      <div className="plan-workbench">
        <section className="plan-facts" aria-labelledby="plan-facts-title">
          <div className="section-title"><CheckCircle2 aria-hidden="true" size={18} /><h2 id="plan-facts-title">当前阶段</h2></div>
          {plan ? <>
            <dl className="plan-fact-grid">
              <div><dt>阶段</dt><dd>{summary.phaseName}</dd></div>
              <div><dt>状态</dt><dd><StatusBadge value={plan.current_phase?.status} label={summary.phaseStatus} /></dd></div>
              <div><dt>必修任务</dt><dd>已确认 {summary.requiredDone ?? "未记录"} / {summary.requiredTotal ?? "未记录"}</dd></div>
              <div><dt>人工批准</dt><dd><StatusBadge value={plan.phase_two?.manual_approval} label={summary.approvalLabel} tone={plan.phase_two?.manual_approval ? "success" : "warning"} /></dd></div>
            </dl>
            <TechnicalDetails value={safePlanDetails(plan)} summary="计划技术详情" />
          </> : <EmptyState title="正在加载计划" />}
        </section>
        <section className="knowledge-tree" aria-labelledby="knowledge-tree-title">
          <h2 id="knowledge-tree-title">知识树</h2>
          {syllabus ? <TechnicalDetails value={safePlanDetails(syllabus)} summary="展开知识树数据" /> : <EmptyState title="正在加载知识树" />}
        </section>
      </div>
      {check ? <section className={`plan-check ${check.ok ? "pass-band" : "warning-band"}`}><div className="section-title"><CheckCircle2 aria-hidden="true" size={18} /><h2>计划镜像检查</h2><StatusBadge value={check.ok} label={check.ok ? "一致" : "需检查"} /></div><TechnicalDetails value={check} summary="检查详情" /></section> : null}
      <section className="review-workspace" aria-labelledby="review-queue-title">
        <div className="section-title"><h2 id="review-queue-title">自适应复习队列</h2><span>{reviews.length} 项待处理</span></div>
        {reviews.length ? <div className="review-layout"><div className="record-list">{reviews.map((item, index) => <article className={`record-row${index === 0 ? " is-selected" : ""}`} key={item.id || `${item.source_record_id}-${item.interval_days}`}><div><div className="record-row-heading"><strong>{item.source_record_id}</strong>{index === 0 ? <StatusBadge value="due" label="当前复习" /> : null}</div><span>{item.dimension ? `${displayLabel(item.dimension, { theory: "理论", practice: "实践" })} · ` : ""}{item.interval_days} 天 · {item.due_date}</span></div></article>)}</div>{firstReview ? <form className="operation-form compact-form review-form" onSubmit={(event) => { event.preventDefault(); const body = { sourceRecordId: firstReview.source_record_id, intervalDays: firstReview.interval_days, result: reviewForm.result, evidence: reviewForm.evidence.split("\n").map((item) => item.trim()).filter(Boolean), confirmed: true }; if (firstReview.dimension) { body.dimension = firstReview.dimension; body.stage = firstReview.stage; body.actionKind = firstReview.kind || "review"; } run(() => client.request("/api/v1/reviews", { method: "POST", etag: recordsEtag, body })).then(load).catch(() => {}); }}><div><p className="eyebrow">当前复习</p><h3>填写复习结果</h3></div><label>复习结果<select value={reviewForm.result} onChange={(event) => setReviewForm((current) => ({ ...current, result: event.target.value }))}><option value="passed">通过</option><option value="failed">未通过</option><option value="partial">部分通过</option><option value="deferred">延后</option></select></label><label>复习证据<textarea aria-label="复习证据" value={reviewForm.evidence} onChange={(event) => setReviewForm((current) => ({ ...current, evidence: event.target.value }))} /></label><label className="check-row"><input type="checkbox" checked={reviewForm.confirmed} onChange={(event) => setReviewForm((current) => ({ ...current, confirmed: event.target.checked }))} />确认追加复习记录</label><button className="button button-primary" type="submit" disabled={busy || !reviewForm.confirmed || !reviewForm.evidence.trim()}><Save aria-hidden="true" size={17} />保存复习</button></form> : null}</div> : <EmptyState title="当前没有到期复习" />}
      </section>
    </section>
  );
}
