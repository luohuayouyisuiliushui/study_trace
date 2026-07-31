import { CheckCircle2, FileWarning, Save, ScanSearch } from "lucide-react";
import { useEffect, useState } from "react";


export default function EvidenceEditor({ evidence, verification, onSave, onVerify, busy = false }) {
  const [text, setText] = useState(evidence?.text || "");

  useEffect(() => setText(evidence?.text || ""), [evidence?.text]);

  const passed = verification?.status === "pass";
  const errors = [
    ...(verification?.missing_fields || []),
    ...(verification?.errors || []),
  ];

  return (
    <section className="tool-panel" aria-labelledby="evidence-title">
      <div className="panel-heading">
        <div>
          <p className="eyebrow">允许范围内的当前文件</p>
          <h2 id="evidence-title">Green 证据</h2>
        </div>
        <span className={`status-chip ${passed ? "status-pass" : "status-missing"}`}>
          {passed ? <CheckCircle2 aria-hidden="true" size={15} /> : <FileWarning aria-hidden="true" size={15} />}
          {passed ? "Green 已通过" : "Green 尚缺失"}
        </span>
      </div>

      <label className="field-label" htmlFor="green-evidence">Green 证据内容</label>
      <textarea
        id="green-evidence"
        className="evidence-textarea"
        value={text}
        onChange={(event) => setText(event.target.value)}
        spellCheck="false"
      />

      {errors.length ? (
        <ul className="validation-list" aria-label="Green 校验问题">
          {errors.map((error) => <li key={error}>{error}</li>)}
        </ul>
      ) : null}

      <div className="panel-actions">
        <button className="button button-secondary" type="button" disabled={busy} onClick={() => onVerify?.()}>
          <ScanSearch aria-hidden="true" size={17} />校验证据
        </button>
        <button className="button button-primary" type="button" disabled={busy} onClick={() => onSave?.(text)}>
          <Save aria-hidden="true" size={17} />保存证据
        </button>
      </div>
    </section>
  );
}
