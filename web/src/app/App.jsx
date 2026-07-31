import { useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, LoaderCircle, RefreshCw } from "lucide-react";

import { api } from "../api/client";
import AnalysisPage from "../features/analysis/AnalysisPage";
import PlanPage from "../features/plan/PlanPage";
import RecordsPage from "../features/records/RecordsPage";
import TodayPage from "../features/today/TodayPage";
import ToolsPage from "../features/tools/ToolsPage";
import AppShell from "./AppShell";


const STATES = {
  loading: { icon: LoaderCircle, title: "正在连接本地服务", tone: "neutral" },
  degraded: { icon: AlertTriangle, title: "部分服务不可用", tone: "warning" },
  conflict: { icon: RefreshCw, title: "数据已在其他窗口更新", tone: "danger" },
  empty: { icon: CheckCircle2, title: "当前没有可显示内容", tone: "neutral" },
};

const ROUTE_TITLES = {
  "/": "今日",
  "/records": "记录",
  "/analysis": "分析",
  "/plan": "计划与复习",
  "/tools": "工具",
};

const ROUTE_COMPONENTS = {
  "/records": RecordsPage,
  "/analysis": AnalysisPage,
  "/plan": PlanPage,
  "/tools": ToolsPage,
};


function StateNotice({ status }) {
  const state = STATES[status];
  if (!state) {
    return null;
  }
  const Icon = state.icon;
  return (
    <section className={`state-notice state-${state.tone}`} aria-live="polite">
      <Icon aria-hidden="true" size={20} />
      <h1>{state.title}</h1>
    </section>
  );
}


function WorkspacePlaceholder({ title }) {
  return (
    <section className="workspace-view">
      <div className="view-heading">
        <h1>{title}</h1>
      </div>
      <div className="empty-region" role="status" aria-label="当前没有可显示内容">
        <CheckCircle2 aria-hidden="true" size={20} />
        <p>当前没有可显示内容</p>
      </div>
    </section>
  );
}


export default function App({ initialStatus }) {
  const [status, setStatus] = useState(initialStatus ?? "loading");
  const [currentPath, setCurrentPath] = useState(globalThis.location.pathname);
  const [conflictToken, setConflictToken] = useState(0);
  const FeaturePage = ROUTE_COMPONENTS[currentPath];

  useEffect(() => {
    api.setConflictHandler(() => setConflictToken((value) => value + 1));
    const updatePath = () => setCurrentPath(globalThis.location.pathname);
    globalThis.addEventListener("popstate", updatePath);
    if (initialStatus === undefined) {
      api.bootstrap().then(
        () => setStatus("ready"),
        () => setStatus("degraded"),
      );
    }
    return () => {
      api.setConflictHandler(null);
      globalThis.removeEventListener("popstate", updatePath);
    };
  }, [initialStatus]);

  return (
    <AppShell currentPath={currentPath} showDefaultTimer={currentPath !== "/" || status !== "ready"}>
      <StateNotice status={status} />
      {status === "ready" ? (
        currentPath === "/" ? <TodayPage conflictToken={conflictToken} /> : FeaturePage ? <FeaturePage conflictToken={conflictToken} /> : <WorkspacePlaceholder title={ROUTE_TITLES[currentPath] || "未找到页面"} />
      ) : null}
    </AppShell>
  );
}
