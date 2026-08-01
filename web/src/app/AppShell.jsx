import { useEffect, useState } from "react";
import { BarChart3, CalendarCheck2, Menu, NotebookTabs, Settings2, X } from "lucide-react";

import TimerBar from "./TimerBar";


const NAVIGATION = [
  { to: "/", label: "今日", icon: CalendarCheck2, end: true },
  { to: "/records", label: "记录", icon: NotebookTabs },
  { to: "/analysis", label: "分析", icon: BarChart3 },
  { to: "/plan", label: "计划与复习", icon: CalendarCheck2 },
  { to: "/tools", label: "工具", icon: Settings2 },
];


function useNarrowLayout() {
  const query = "(max-width: 760px)";
  const [narrow, setNarrow] = useState(() => globalThis.matchMedia?.(query).matches ?? false);

  useEffect(() => {
    const media = globalThis.matchMedia?.(query);
    if (!media) {
      return undefined;
    }
    const update = (event) => setNarrow(event.matches);
    media.addEventListener("change", update);
    return () => media.removeEventListener("change", update);
  }, []);
  return narrow;
}


function navigate(event, path) {
  if (
    event.button !== 0
    || event.metaKey
    || event.ctrlKey
    || event.shiftKey
    || event.altKey
  ) {
    return;
  }
  event.preventDefault();
  globalThis.history.pushState({}, "", path);
  globalThis.dispatchEvent(new PopStateEvent("popstate"));
}


export default function AppShell({ children, currentPath = "/", showDefaultTimer = true }) {
  const narrow = useNarrowLayout();
  const [navOpen, setNavOpen] = useState(false);
  const collapsed = narrow && !navOpen;

  useEffect(() => {
    if (!narrow) {
      setNavOpen(false);
    }
  }, [narrow]);

  return (
    <div className="app-shell">
      <header className="mobile-header">
        <strong>study_trace</strong>
        <button
          className="icon-button"
          type="button"
          title={navOpen ? "关闭主导航" : "打开主导航"}
          aria-label={navOpen ? "关闭主导航" : "打开主导航"}
          onClick={() => setNavOpen((value) => !value)}
        >
          {navOpen ? <X aria-hidden="true" /> : <Menu aria-hidden="true" />}
        </button>
      </header>

      <aside
        className="app-sidebar"
        data-collapsed={String(collapsed)}
        aria-hidden={collapsed ? "true" : undefined}
        inert={collapsed}
        style={{ position: "fixed" }}
      >
        <div className="product-name">
          <strong>study_trace</strong>
          <span>本地学习工作台</span>
        </div>
        <nav aria-label="主导航" data-collapsed={String(collapsed)}>
          {NAVIGATION.map(({ to, label, icon: Icon, end }) => {
            const active = end ? currentPath === to : currentPath.startsWith(to);
            return (
              <a
                key={to}
                href={to}
                aria-current={active ? "page" : undefined}
                onClick={(event) => {
                  setNavOpen(false);
                  navigate(event, to);
                }}
                className={`nav-link${active ? " is-active" : ""}`}
              >
                <Icon aria-hidden="true" size={18} />
                <span>{label}</span>
              </a>
            );
          })}
        </nav>
      </aside>

      {narrow && navOpen ? (
        <button
          className="nav-backdrop"
          type="button"
          aria-label="关闭主导航"
          onClick={() => setNavOpen(false)}
        />
      ) : null}

      <main className="app-main">{children}</main>
      {showDefaultTimer ? <TimerBar /> : null}
    </div>
  );
}
