import { AlertTriangle, CheckCircle2, Cpu, FileText, Save, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";


const EMPTY_FORM = {
  outcome: "partial",
  outcomeSummary: "",
  blocker: "",
  supportLevel: "",
  theoryGatePassed: false,
  theoryNotes: "",
  nextAction: "",
  prediction: "",
  observation: "",
  conclusion: "",
  generativeHelpUsed: false,
};


export default function CloseoutPanel({
  draft,
  receipt,
  staleDraft = false,
  busy = false,
  onPrepare,
  onConfirm,
  onDiscard,
}) {
  const [form, setForm] = useState(EMPTY_FORM);
  const [confirmed, setConfirmed] = useState(false);

  useEffect(() => {
    if (!draft) {
      setForm(EMPTY_FORM);
      setConfirmed(false);
      return;
    }
    setForm({
      outcome: draft.outcome || "partial",
      outcomeSummary: draft.outcome_summary || "",
      blocker: draft.blocker || "",
      supportLevel: draft.support_level || "",
      theoryGatePassed: draft.theory_gate_passed === true,
      theoryNotes: draft.theory_notes || "",
      nextAction: draft.next_action || "",
      prediction: draft.prediction || "",
      observation: draft.observation || "",
      conclusion: draft.conclusion || "",
      generativeHelpUsed: draft.generative_help_used === true,
    });
    setConfirmed(false);
  }, [draft]);

  const update = (field, value) => setForm((current) => ({ ...current, [field]: value }));
  const joplinWarning = receipt?.joplin && !["appended", "not_requested"].includes(receipt.joplin.state);
  const capability = draft?.schema_version === 2;

  return (
    <section className="tool-panel closeout-panel" aria-labelledby="closeout-title">
      <div className="panel-heading">
        <div>
          <p className="eyebrow">人工审阅后写入</p>
          <h2 id="closeout-title">当前动作收尾</h2>
        </div>
      </div>

      {receipt?.record ? (
        <div className="success-notice" role="status">
          <CheckCircle2 aria-hidden="true" size={18} />已写入主记录
        </div>
      ) : null}
      {joplinWarning ? (
        <div className="inline-alert" role="alert">
          <AlertTriangle aria-hidden="true" size={18} />
          <span>Joplin 同步失败；主记录已保存。{receipt.joplin.error ? ` ${receipt.joplin.error}` : ""}</span>
        </div>
      ) : null}
      {staleDraft ? (
        <div className="inline-alert" role="alert">
          <AlertTriangle aria-hidden="true" size={18} />草稿已过期，请重新生成
        </div>
      ) : null}

      {!draft ? (
        <div className="draft-actions">
          <button className="button button-primary" type="button" disabled={busy} onClick={() => onPrepare?.(true)}>
            <Cpu aria-hidden="true" size={17} />生成 AI 草稿
          </button>
          <button className="button button-secondary" type="button" disabled={busy} onClick={() => onPrepare?.(false)}>
            <FileText aria-hidden="true" size={17} />生成本地草稿
          </button>
        </div>
      ) : (
        <form className="closeout-form" onSubmit={(event) => {
          event.preventDefault();
          const common = {
            confirmed: true,
            outcomeSummary: form.outcomeSummary,
            blocker: form.blocker,
            supportLevel: form.supportLevel || null,
            theoryGatePassed: form.theoryGatePassed,
            theoryNotes: form.theoryNotes,
          };
          onConfirm?.(capability ? {
            ...common,
            nextAction: form.nextAction,
            prediction: form.prediction,
            observation: form.observation,
            conclusion: form.conclusion,
            generativeHelpUsed: form.generativeHelpUsed,
          } : { ...common, outcome: form.outcome });
        }}>
          {(draft.warnings || []).map((warning) => <div className="inline-alert" role="alert" key={warning}>{warning}</div>)}
          {(draft.questions || []).length ? (
            <ul className="draft-questions">
              {draft.questions.map((question) => <li key={question}>{question}</li>)}
            </ul>
          ) : null}

          <div className="form-grid">
            {!capability ? (
              <label>结果
                <select value={form.outcome} onChange={(event) => update("outcome", event.target.value)}>
                  <option value="partial">partial</option>
                  <option value="done">done</option>
                  <option value="deferred">deferred</option>
                  <option value="blocked">blocked</option>
                </select>
              </label>
            ) : null}
            <label>支持层级
              <select value={form.supportLevel} onChange={(event) => update("supportLevel", event.target.value)}>
                <option value="">未选择</option>
                <option value="独立">独立</option>
                <option value="查文档">查文档</option>
                <option value="与 AI 协作">与 AI 协作</option>
              </select>
            </label>
          </div>
          <label>实际完成
            <textarea value={form.outcomeSummary} onChange={(event) => update("outcomeSummary", event.target.value)} />
          </label>
          <label>阻塞
            <textarea value={form.blocker} onChange={(event) => update("blocker", event.target.value)} />
          </label>
          <label className="check-row">
            <input type="checkbox" checked={form.theoryGatePassed} onChange={(event) => update("theoryGatePassed", event.target.checked)} />
            理论题或闭卷口述已纠正并通过
          </label>
          <label>理论备注
            <textarea value={form.theoryNotes} onChange={(event) => update("theoryNotes", event.target.value)} />
          </label>
          {capability ? (
            <>
              <label>运行前预测
                <textarea value={form.prediction} onChange={(event) => update("prediction", event.target.value)} />
              </label>
              <label>实际观察
                <textarea value={form.observation} onChange={(event) => update("observation", event.target.value)} />
              </label>
              <label>最终结论
                <textarea value={form.conclusion} onChange={(event) => update("conclusion", event.target.value)} />
              </label>
              <label>下一动作
                <textarea value={form.nextAction} onChange={(event) => update("nextAction", event.target.value)} />
              </label>
              <label className="check-row">
                <input type="checkbox" checked={form.generativeHelpUsed} onChange={(event) => update("generativeHelpUsed", event.target.checked)} />
                最终尝试使用了生成式帮助
              </label>
            </>
          ) : null}
          <label className="check-row explicit-confirmation">
            <input type="checkbox" checked={confirmed} onChange={(event) => setConfirmed(event.target.checked)} />
            我已审阅并确认写入主记录
          </label>
          <div className="panel-actions closeout-actions">
            <button className="button button-secondary" type="button" disabled={busy} onClick={() => onDiscard?.()}>
              <Trash2 aria-hidden="true" size={17} />丢弃草稿
            </button>
            <button className="button button-danger" type="submit" disabled={!confirmed || busy}>
              <Save aria-hidden="true" size={17} />确认写入主记录
            </button>
          </div>
        </form>
      )}
    </section>
  );
}
