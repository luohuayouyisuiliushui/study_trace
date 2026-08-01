import { Save } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import StructuredData from "../shared/StructuredData";


const FLOAT_FIELDS = new Set(["duration_hours", "sleep_hours"]);
const INTEGER_FIELDS = new Set(["estimate_minutes", "mastery"]);
const LIST_FIELDS = new Set(["evidence", "material_type", "action_type"]);


function splitValues(value) {
  return String(value || "").split(/[\n,]/).map((item) => item.trim()).filter(Boolean);
}


function parsedAnswer(question, value) {
  if (value === "") return null;
  if (question.accepts_unrecorded && value === "__unrecorded__") return null;
  if (FLOAT_FIELDS.has(question.key)) return Number(value);
  if (INTEGER_FIELDS.has(question.key)) return Number.parseInt(value, 10);
  if (question.key === "blocks") return splitValues(value).map(Number).filter(Number.isInteger);
  if (LIST_FIELDS.has(question.key)) return value.trim() === "无" ? [] : splitValues(value);
  return value;
}


function AnswerControl({ question, value, onChange }) {
  if (question.choices?.length) {
    return (
      <select aria-label="当前回答" value={value} onChange={(event) => onChange(event.target.value)}>
        <option value="">请选择</option>
        {question.choices.map((choice) => <option key={choice} value={choice}>{choice}</option>)}
      </select>
    );
  }
  const numeric = FLOAT_FIELDS.has(question.key) || INTEGER_FIELDS.has(question.key);
  return (
    <input
      aria-label="当前回答"
      type={question.key === "record_date" ? "date" : numeric ? "number" : "text"}
      min={numeric ? "0" : undefined}
      step={FLOAT_FIELDS.has(question.key) ? "0.1" : undefined}
      value={value}
      onChange={(event) => onChange(event.target.value)}
    />
  );
}


export default function GuidedCheckin({ client, recordsEtag, busy, onSaved, onError }) {
  const [answers, setAnswers] = useState({});
  const [preview, setPreview] = useState(null);
  const [answer, setAnswer] = useState("");
  const [confirmed, setConfirmed] = useState(false);
  const loadPreview = useCallback(async (nextAnswers) => {
    try {
      const response = await client.request("/api/v1/records/checkin/preview", { method: "POST", body: { answers: nextAnswers } });
      setPreview(response.data);
      onError("");
    } catch (error) { onError(error.message || "无法生成引导式草稿"); }
  }, [client, onError]);
  useEffect(() => { loadPreview({}); }, [loadPreview]);
  const question = preview?.questions?.[0];
  const submitAnswer = async () => {
    if (!question || !answer) return;
    const next = { ...answers, [question.key]: parsedAnswer(question, answer) };
    setAnswers(next);
    setAnswer("");
    await loadPreview(next);
  };
  if (!preview) return <p className="empty-copy">正在加载引导问题</p>;
  if (preview.review?.ready) {
    return (
      <section className="operation-form" aria-label="引导式记录草稿">
        <h2>引导式草稿</h2>
        <StructuredData value={preview.review.record} />
        {(preview.review.warnings || []).map((warning) => <p className="inline-alert" key={warning}>{warning}</p>)}
        <label className="check-row"><input type="checkbox" checked={confirmed} onChange={(event) => setConfirmed(event.target.checked)} />确认保存引导式草稿</label>
        <button className="button button-primary" type="button" disabled={busy || !confirmed} onClick={async () => {
          try {
            const response = await client.request("/api/v1/records/checkin", { method: "POST", etag: recordsEtag, body: { answers, confirmed: true } });
            setAnswers({}); setConfirmed(false); setAnswer(""); await onSaved(response); await loadPreview({});
          } catch (error) { onError(error.message || "保存引导式记录失败"); }
        }}><Save aria-hidden="true" size={17} />保存引导式记录</button>
      </section>
    );
  }
  return (
    <section className="operation-form" aria-live="polite">
      <h2>引导式记录</h2>
      <p>{question?.prompt}</p>
      {question ? <label>当前回答<AnswerControl question={question} value={answer} onChange={setAnswer} /></label> : null}
      <div className="panel-actions">
        {question && !question.required ? <button className="button button-secondary" type="button" onClick={async () => {
          const next = { ...answers, [question.key]: null }; setAnswers(next); setAnswer(""); await loadPreview(next);
        }}>跳过</button> : null}
        {question?.accepts_unrecorded ? <button className="button button-secondary" type="button" onClick={() => setAnswer("__unrecorded__")}>未记录</button> : null}
        <button className="button button-primary" type="button" disabled={!question || !answer} onClick={submitAnswer}>提交回答</button>
      </div>
    </section>
  );
}
