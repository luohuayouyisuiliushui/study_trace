import { AlertTriangle, RefreshCw } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { api } from "../../api/client";
import TimerBar from "../../app/TimerBar";
import { PageHeader } from "../shared/WorkspaceUI";
import CloseoutPanel from "./CloseoutPanel";
import EvidenceEditor from "./EvidenceEditor";
import ExecutionCard from "./ExecutionCard";


function elapsedLabel(timer, syncedAt, now) {
  const serverElapsed = Number(timer?.elapsed_seconds || 0);
  const localElapsed = timer?.state === "running" ? Math.max(0, (now - syncedAt) / 1000) : 0;
  const seconds = Math.max(0, Math.floor(serverElapsed + localElapsed));
  const hours = String(Math.floor(seconds / 3600)).padStart(2, "0");
  const minutes = String(Math.floor((seconds % 3600) / 60)).padStart(2, "0");
  return `${hours}:${minutes}:${String(seconds % 60).padStart(2, "0")}`;
}


function stopAtReached(stopAt, now) {
  if (!/^\d{2}:\d{2}$/.test(stopAt || "")) return false;
  const current = `${String(now.getHours()).padStart(2, "0")}:${String(now.getMinutes()).padStart(2, "0")}`;
  return current >= stopAt;
}


function timerForCard(timer, card) {
  const last = timer?.last_session;
  if (timer?.state !== "idle" || last?.state !== "stopped" || !card) return timer;
  if (last.action_id && card.action_id) {
    return last.action_id === card.action_id ? last : timer;
  }
  if (
    last.task_id === card?.id
    && last.checkpoint_id === card?.current_checkpoint?.id
  ) {
    return last;
  }
  return timer;
}


function draftIdFromLocation() {
  return new URLSearchParams(globalThis.location.search).get("draft");
}


function rememberDraft(draftId) {
  const url = new URL(globalThis.location.href);
  if (draftId) url.searchParams.set("draft", draftId);
  else url.searchParams.delete("draft");
  globalThis.history.replaceState(globalThis.history.state, "", `${url.pathname}${url.search}${url.hash}`);
}


export default function TodayPage({ client = api, conflictToken = 0 }) {
  const [planResource, setPlanResource] = useState(null);
  const [timerResource, setTimerResource] = useState({ data: { state: "idle", elapsed_seconds: 0 }, etag: null, syncedAt: Date.now() });
  const [evidenceResource, setEvidenceResource] = useState(null);
  const [verification, setVerification] = useState(null);
  const [draftResource, setDraftResource] = useState(null);
  const [receipt, setReceipt] = useState(null);
  const [staleDraft, setStaleDraft] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [localActionMessage, setLocalActionMessage] = useState("");
  const [now, setNow] = useState(Date.now());

  const reconcileTimer = useCallback(async () => {
    try {
      const response = await client.request("/api/v1/timer");
      const currentCard = planResource?.data?.cards?.[0];
      setTimerResource({
        ...response,
        data: timerForCard(response.data, currentCard),
        syncedAt: Date.now(),
      });
    } catch (requestError) {
      setError(requestError.message || "无法同步计时器");
    }
  }, [client, planResource]);

  const loadCheckpointResources = useCallback(async () => {
    const [evidenceResponse, verificationResponse] = await Promise.all([
      client.request("/api/v1/evidence"),
      client.request("/api/v1/evidence/verification"),
    ]);
    setEvidenceResource(evidenceResponse);
    setVerification(verificationResponse.data);
  }, [client]);

  const recoverDraft = useCallback(async (draftId) => {
    if (!draftId) return null;
    const response = await client.request(`/api/v1/closeout/drafts/${encodeURIComponent(draftId)}`);
    setDraftResource(response);
    return response;
  }, [client]);

  const refreshPlan = useCallback(async ({ refreshCheckpoint = true } = {}) => {
    const response = await client.request("/api/v1/daily-plan");
    setPlanResource(response);
    if (
      refreshCheckpoint
      && response.data?.state === "ready"
      && response.data.cards?.length
      && response.data.cards[0]?.kind !== "review"
      && response.data.cards[0]?.kind !== "reinforcement"
    ) {
      await loadCheckpointResources();
    }
    return response;
  }, [client, loadCheckpointResources]);

  useEffect(() => {
    let active = true;
    const load = async () => {
      try {
        const [planResponse, timerResponse] = await Promise.all([
          client.request("/api/v1/daily-plan"),
          client.request("/api/v1/timer"),
        ]);
        if (!active) return;
        setPlanResource(planResponse);
        setTimerResource({
          ...timerResponse,
          data: timerForCard(timerResponse.data, planResponse.data?.cards?.[0]),
          syncedAt: Date.now(),
        });
        if (
          planResponse.data?.state === "ready"
          && planResponse.data.cards?.length
          && !["review", "reinforcement"].includes(planResponse.data.cards[0]?.kind)
        ) {
          await loadCheckpointResources();
          await recoverDraft(draftIdFromLocation());
        }
      } catch (requestError) {
        if (active) setError(requestError.message || "无法加载今日执行卡");
      }
    };
    load();
    return () => { active = false; };
  }, [client, loadCheckpointResources, recoverDraft]);

  useEffect(() => {
    const tick = globalThis.setInterval(() => setNow(Date.now()), 1000);
    const reconcile = globalThis.setInterval(reconcileTimer, 5000);
    const onFocus = () => reconcileTimer();
    globalThis.addEventListener("focus", onFocus);
    return () => {
      globalThis.clearInterval(tick);
      globalThis.clearInterval(reconcile);
      globalThis.removeEventListener("focus", onFocus);
    };
  }, [reconcileTimer]);

  useEffect(() => {
    if (conflictToken > 0) reconcileTimer();
  }, [conflictToken, reconcileTimer]);

  const runMutation = async (operation) => {
    setBusy(true);
    setError("");
    try {
      return await operation();
    } catch (requestError) {
      if (requestError?.status === 409) {
        await Promise.allSettled([refreshPlan(), reconcileTimer()]);
      }
      setError(requestError.message || "操作失败");
      throw requestError;
    } finally {
      setBusy(false);
    }
  };

  const timerAction = async (action) => {
    try {
      const response = await runMutation(() => client.request(`/api/v1/timer/${action}`, {
        method: "POST",
        etag: action === "start" ? planResource?.etag : timerResource.etag,
        ...(action === "start" ? { body: { stopAt: planResource?.data?.inputs?.stop_at || null } } : {}),
      }));
      setTimerResource({ ...response, syncedAt: Date.now() });
      await reconcileTimer();
    } catch {
      // runMutation already surfaced the sanitized API error and reconciled conflicts.
    }
  };

  const openLocalAction = async (kind, topicId = null) => {
    const path = kind === "theory"
      ? `/api/v1/local-actions/theory/${encodeURIComponent(topicId)}`
      : `/api/v1/local-actions/${kind}`;
    setLocalActionMessage("");
    try {
      const response = await runMutation(() => client.request(path, { method: "POST" }));
      setLocalActionMessage(`${response.data?.label || "本地入口"} 已打开`);
    } catch {
      // runMutation renders the sanitized server error.
    }
  };

  const saveEvidence = async (text) => {
    try {
      const response = await runMutation(() => client.request("/api/v1/evidence", {
        method: "PUT",
        etag: evidenceResource?.etag,
        body: { text },
      }));
      setEvidenceResource(response);
      const checked = await client.request("/api/v1/evidence/verification");
      setVerification(checked.data);
      await reconcileTimer();
    } catch {
      // runMutation reloads the complete current-checkpoint state after conflicts.
    }
  };

  const verifyEvidence = async () => {
    try {
      const response = await client.request("/api/v1/evidence/verification");
      setVerification(response.data);
    } catch (requestError) {
      setError(requestError.message || "无法校验 Green 证据");
    }
  };

  const prepareCloseout = async (useAi) => {
    setStaleDraft(false);
    setReceipt(null);
    try {
      const response = await runMutation(() => client.request("/api/v1/closeout/drafts", {
        method: "POST",
        etag: planResource?.etag,
        body: { useAi },
      }));
      setDraftResource(response);
      rememberDraft(response.data?.draft?.draft_id);
      await reconcileTimer();
    } catch {
      // Error state is rendered above the work surface.
    }
  };

  const confirmCloseout = async (payload) => {
    try {
      const response = await runMutation(() => client.request(
        `/api/v1/closeout/drafts/${draftResource.data.draft.draft_id}/confirm`,
        { method: "POST", etag: draftResource.etag, body: payload },
      ));
      setReceipt(response.data);
      setDraftResource(null);
      setStaleDraft(false);
      rememberDraft(null);
      await refreshPlan();
      await reconcileTimer();
    } catch (requestError) {
      if (requestError?.status === 409) {
        setStaleDraft(true);
        try {
          await recoverDraft(draftResource.data.draft.draft_id);
        } catch {
          setDraftResource(null);
          rememberDraft(null);
        }
      }
    }
  };

  const discardCloseout = async () => {
    const draftId = draftResource?.data?.draft?.draft_id;
    if (!draftId) return;
    try {
      await runMutation(() => client.request(
        `/api/v1/closeout/drafts/${encodeURIComponent(draftId)}`,
        { method: "DELETE", etag: draftResource.etag },
      ));
      setDraftResource(null);
      setStaleDraft(false);
      rememberDraft(null);
    } catch {
      // runMutation has already refreshed stale state and surfaced the error.
    }
  };

  const card = planResource?.data?.cards?.[0] || null;
  const showsCloseout = card && !["review", "reinforcement"].includes(card.kind);
  const stopAt = planResource?.data?.inputs?.stop_at;
  const timerProps = {
    state: timerResource.data?.state || "idle",
    elapsed: elapsedLabel(timerResource.data, timerResource.syncedAt, now),
    busy,
    startDisabled: Boolean(card?.new_action_blocked) || stopAtReached(stopAt, new Date(now)),
    onAction: timerAction,
  };

  if (!planResource && !error) {
    return (
      <>
        <div className="empty-region" role="status" aria-label="正在加载今日执行卡">正在加载今日执行卡</div>
        <TimerBar {...timerProps} />
      </>
    );
  }

  return (
    <>
      <section className="workspace-view today-workspace">
        <PageHeader
          eyebrow={planResource?.data?.date || "今日"}
          title="今日执行"
          actions={stopAt ? <span className="stop-at-label">停止扩展 {stopAt}</span> : null}
        />

        {error ? (
          <div className="inline-alert page-alert" role="alert">
            <AlertTriangle aria-hidden="true" size={18} />
            <span>{error}</span>
            <button className="icon-button" type="button" title="重新加载" aria-label="重新加载" onClick={() => refreshPlan()}>
              <RefreshCw aria-hidden="true" size={17} />
            </button>
          </div>
        ) : null}

        {stopAtReached(stopAt, new Date(now)) ? (
          <div className="stop-reminder" role="status" aria-label="停止扩展提醒">
            已到 {stopAt}，停止扩展并收尾；计时器不会自动停止。
          </div>
        ) : null}

        {planResource?.data?.flex_guidance ? <p className="guidance-row">{planResource.data.flex_guidance}</p> : null}
        {(planResource?.data?.warnings || []).map((warning) => <p className="warning-row" key={warning}>{warning}</p>)}

        {card ? (
          <div className={`today-columns${showsCloseout ? "" : " today-columns-single"}`}>
            <ExecutionCard
              card={card}
              onOpenTheory={(topicId) => openLocalAction("theory", topicId)}
              onOpenWorkspace={() => openLocalAction("workspace")}
              onOpenJoplin={() => openLocalAction("joplin")}
              actionBusy={busy}
              actionMessage={localActionMessage}
            />
            {showsCloseout ? (
              <div className="today-tools">
                <EvidenceEditor
                  evidence={evidenceResource?.data}
                  verification={verification}
                  onSave={saveEvidence}
                  onVerify={verifyEvidence}
                  busy={busy}
                />
                <CloseoutPanel
                  draft={draftResource?.data?.draft || null}
                  receipt={receipt}
                  staleDraft={staleDraft}
                  onPrepare={prepareCloseout}
                  onConfirm={confirmCloseout}
                  onDiscard={discardCloseout}
                  busy={busy}
                />
              </div>
            ) : null}
          </div>
        ) : (
          <div className="empty-region" role="status" aria-label={planResource?.data?.message || "当前没有可执行动作"}>
            {planResource?.data?.message || "当前没有可执行动作"}
          </div>
        )}
      </section>
      <TimerBar {...timerProps} />
    </>
  );
}
