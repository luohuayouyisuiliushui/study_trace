# Frontend Visual Redesign Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rebuild all five `study_trace` Web pages as a consistent, desktop-first focus workspace without changing any backend, authority, timer, evidence, confirmation, or concurrency contract.

**Architecture:** Keep the existing React pages and API client, add a small shared presentation layer for Chinese labels, status semantics, technical fallbacks, metrics, comparisons, and accessible trends, then compose each page with the approved A1 split-workbench layout. Keep state and mutations in the owning feature modules; presentation helpers remain pure and cannot grant completion.

**Tech Stack:** React 19, Vite 8, Vitest, Testing Library, Lucide React, CSS custom properties, native HTML/CSS, accessible SVG, Playwright.

## Global Constraints

- Visual polish targets desktop viewports at 1024x768 and 1440x900; preserve the existing 390x844 fallback only as a no-overlap and reachability regression check.
- Follow system light/dark mode through CSS; do not add a theme setting or browser persistence.
- Use Chinese primary labels while keeping raw IDs and enum values available as secondary technical details.
- Do not add backend endpoints, request fields, chart dependencies, credential surfaces, or authoritative frontend state.
- Today continues to render only the server-selected first action; theory and practice remain independent.
- Phase two must not display percentages, a task checklist, weekly quotas, or automatic-advance language.
- Preserve ETags, 409 recovery, explicit confirmation controls, append-only writes, timer gates, Green gates, and danger-operation disabled conditions.
- Do not delete, skip, or weaken the existing 12 Vitest files / 47 tests.

---

### Task 1: Shared Presentation Layer and Theme Tokens

**Files:**
- Create: `web/src/features/shared/presentation.js`
- Create: `web/src/features/shared/presentation.test.js`
- Create: `web/src/features/shared/WorkspaceUI.jsx`
- Create: `web/src/features/shared/WorkspaceUI.test.jsx`
- Modify: `web/src/features/shared/StructuredData.jsx`
- Modify: `web/src/styles.css`

**Interfaces:**
- Produces: `displayLabel(value, labels) -> string`, `outcomeLabel(value) -> string`, `statusTone(value) -> "neutral" | "info" | "success" | "warning" | "danger"`.
- Produces: `PageHeader`, `StatusBadge`, `EmptyState`, `InlineState`, and `TechnicalDetails` React components.
- `TechnicalDetails` consumes any JSON-compatible value and delegates raw rendering to `StructuredData`.

- [ ] **Step 1: Write failing pure presentation tests**

```js
import { expect, it } from "vitest";
import { outcomeLabel, statusTone } from "./presentation";

it("maps authoritative enums to Chinese without inventing unknown values", () => {
  expect(outcomeLabel("done")).toBe("已完成");
  expect(outcomeLabel("partial")).toBe("部分完成");
  expect(outcomeLabel("custom_state")).toBe("custom_state");
});

it("uses stable semantic tones", () => {
  expect(statusTone("passed")).toBe("success");
  expect(statusTone("not_passed")).toBe("warning");
  expect(statusTone("blocked")).toBe("danger");
});
```

- [ ] **Step 2: Run the new test and verify RED**

Run: `npm test -- --run src/features/shared/presentation.test.js`

Expected: FAIL because `presentation.js` does not exist.

- [ ] **Step 3: Implement enum labels and tones**

```js
const OUTCOME_LABELS = {
  done: "已完成",
  partial: "部分完成",
  deferred: "已延期",
  blocked: "已阻塞",
};

export function displayLabel(value, labels = {}) {
  if (value === null || value === undefined || value === "") return "未记录";
  return labels[value] || String(value);
}

export function outcomeLabel(value) {
  return displayLabel(value, OUTCOME_LABELS);
}

export function statusTone(value) {
  if (["passed", "done", "ok", true].includes(value)) return "success";
  if (["failed", "blocked", "error", false].includes(value)) return "danger";
  if (["not_passed", "partial", "deferred", "unverified", "due"].includes(value)) return "warning";
  if (["running", "active", "in_progress"].includes(value)) return "info";
  return "neutral";
}
```

- [ ] **Step 4: Run the pure tests and verify GREEN**

Run: `npm test -- --run src/features/shared/presentation.test.js`

Expected: 2 tests pass.

- [ ] **Step 5: Write failing component tests for shared workspace UI**

```jsx
render(<StatusBadge value="partial" />);
expect(screen.getByText("部分完成")).toHaveAttribute("data-tone", "warning");

render(<TechnicalDetails value={{ task_id: "phase2-t0-01" }} />);
expect(screen.getByText("技术详情")).toBeVisible();
expect(screen.getByText("phase2-t0-01")).toBeInTheDocument();
```

Run: `npm test -- --run src/features/shared/WorkspaceUI.test.jsx`

Expected: FAIL because `WorkspaceUI.jsx` does not exist.

- [ ] **Step 6: Implement shared components and semantic CSS tokens**

Implement `PageHeader({ eyebrow, title, meta, actions })`, `StatusBadge({ value, label, tone })`, `EmptyState({ icon, title, detail, action })`, `InlineState({ tone, children })`, and `TechnicalDetails({ value, summary = "技术详情" })`. Add root tokens for canvas, surfaces, text, borders, primary, success, warning, danger, focus ring, sidebar width, timer height, and motion duration. Override tokens inside `@media (prefers-color-scheme: dark)` and disable transitions inside `@media (prefers-reduced-motion: reduce)`.

- [ ] **Step 7: Run shared tests and frontend regression**

Run: `npm test -- --run src/features/shared/presentation.test.js src/features/shared/WorkspaceUI.test.jsx`

Expected: new tests pass.

Run: `npm test -- --run`

Expected: all existing and new tests pass with zero skipped tests.

- [ ] **Step 8: Commit shared presentation work**

```powershell
git add web/src/features/shared/presentation.js web/src/features/shared/presentation.test.js web/src/features/shared/WorkspaceUI.jsx web/src/features/shared/WorkspaceUI.test.jsx web/src/features/shared/StructuredData.jsx web/src/styles.css
git commit -m "feat: add frontend presentation system"
```

---

### Task 2: Application Shell, Timer, and Today Workbench

**Files:**
- Modify: `web/src/app/AppShell.jsx`
- Modify: `web/src/app/App.test.jsx`
- Modify: `web/src/app/TimerBar.jsx`
- Modify: `web/src/app/TimerBar.test.jsx`
- Modify: `web/src/features/today/TodayPage.jsx`
- Modify: `web/src/features/today/TodayPage.test.jsx`
- Modify: `web/src/features/today/ExecutionCard.jsx`
- Modify: `web/src/features/today/ExecutionCard.test.jsx`
- Modify: `web/src/features/today/EvidenceEditor.jsx`
- Modify: `web/src/features/today/CloseoutPanel.jsx`
- Modify: `web/src/styles.css`

**Interfaces:**
- Consumes: `PageHeader`, `StatusBadge`, `EmptyState`, `InlineState`, `displayLabel`, and `statusTone` from Task 1.
- Preserves: all current props and API requests in `TodayPage`, `ExecutionCard`, `EvidenceEditor`, `CloseoutPanel`, and `TimerBar`.

- [ ] **Step 1: Add failing shell and Today assertions**

Add assertions that the shell exposes a `study_trace` product mark plus the five current routes, the timer exposes a Chinese state label, and `ExecutionCard` renders “理论未通过” and “实践未验证” without showing raw `not_passed` or `unverified` strings.

Run: `npm test -- --run src/app/App.test.jsx src/app/TimerBar.test.jsx src/features/today/ExecutionCard.test.jsx`

Expected: FAIL on the new semantic labels and workbench classes.

- [ ] **Step 2: Refactor the shell without changing routing**

Keep `navigate()` and the existing narrow fallback. Add a compact product mark, a secondary “本地学习工作台” label, consistent active navigation treatment, and a main content frame. Preserve `aria-current`, inert collapsed navigation, and the fixed-position sidebar assertion.

- [ ] **Step 3: Refine timer hierarchy without changing actions**

Keep the exact `start`, `pause`, `resume`, and `stop` dispatch values. Render the elapsed value as the stable primary element, place state and action IDs secondarily, and retain the existing accessible button names and disabled rules.

- [ ] **Step 4: Refactor Today into the A1 split workbench**

Use `PageHeader` for date, “今日执行”, track, and stop boundary. Keep `cards[0]` as the only card. Put `ExecutionCard` in the primary column and `EvidenceEditor` plus `CloseoutPanel` in the context column. Keep review/reinforcement cards single-column and preserve every existing API call, timer reconciliation, draft recovery, and conflict path.

- [ ] **Step 5: Localize action states and preserve independent dimensions**

Use three `StatusBadge` instances for theory, practice, and review. Map labels independently; never compute practice from theory or theory from practice. Keep current capability recovery guidance and theory/workspace/Joplin actions.

- [ ] **Step 6: Run Today tests and complete RED-GREEN cycle**

Run: `npm test -- --run src/app/App.test.jsx src/app/TimerBar.test.jsx src/features/today/*.test.jsx`

Expected: all targeted tests pass.

Run: `npm test -- --run`

Expected: full frontend suite passes.

- [ ] **Step 7: Commit shell and Today work**

```powershell
git add web/src/app web/src/features/today web/src/styles.css
git commit -m "feat: redesign daily focus workspace"
```

---

### Task 3: Records Workbench

**Files:**
- Modify: `web/src/features/records/RecordsPage.jsx`
- Modify: `web/src/features/records/RecordsPage.test.jsx`
- Modify: `web/src/features/records/GuidedCheckin.jsx`
- Modify: `web/src/features/records/GuidedCheckin.test.jsx`
- Modify: `web/src/styles.css`

**Interfaces:**
- Consumes: `PageHeader`, `StatusBadge`, `EmptyState`, `TechnicalDetails`, and `outcomeLabel` from Task 1.
- Preserves: request payloads for `/records/log`, `/records/checkin`, `/corrections`, and `/records/export` plus current ETag retry behavior.

- [ ] **Step 1: Add failing records presentation tests**

Assert that a record with `outcome: "partial"` displays “部分完成”, keeps `record-1` visible as secondary metadata, renders history inside the context column, and shows the correction editor next to the selected record. Keep all existing mutation-body assertions unchanged.

Run: `npm test -- --run src/features/records/RecordsPage.test.jsx src/features/records/GuidedCheckin.test.jsx`

Expected: FAIL because current records render raw structure and do not expose the new workbench hierarchy.

- [ ] **Step 2: Recompose RecordsPage**

Create a `records-workbench` with the active ordinary/guided form in the primary column and filter, history, selected correction form, and audit events in the context column. Keep the current segmented mode control and all controlled form state.

- [ ] **Step 3: Localize record summaries without changing stored values**

Display Chinese outcome and support labels, date, duration, and content in each row. Keep `record_id`, authority, checkpoint ID, and raw values inside secondary metadata or `TechnicalDetails`. Do not put closeout revocation controls on this page.

- [ ] **Step 4: Refine guided and ordinary form hierarchy**

Keep required fields visible and retain “更多记录字段” disclosure. Render guided questions one at a time exactly as supplied by the backend. Preserve the separate confirmation checkbox and disabled save behavior.

- [ ] **Step 5: Run records RED-GREEN and frontend regression**

Run: `npm test -- --run src/features/records/RecordsPage.test.jsx src/features/records/GuidedCheckin.test.jsx`

Expected: targeted tests pass.

Run: `npm test -- --run`

Expected: full suite passes.

- [ ] **Step 6: Commit records work**

```powershell
git add web/src/features/records web/src/styles.css
git commit -m "feat: redesign records workspace"
```

---

### Task 4: Analysis Metrics, Comparisons, and Trend Chart

**Files:**
- Create: `web/src/features/analysis/analysisPresentation.js`
- Create: `web/src/features/analysis/analysisPresentation.test.js`
- Create: `web/src/features/analysis/AnalysisVisuals.jsx`
- Create: `web/src/features/analysis/AnalysisVisuals.test.jsx`
- Modify: `web/src/features/analysis/AnalysisPage.jsx`
- Modify: `web/src/features/analysis/AnalysisPage.test.jsx`
- Modify: `web/src/styles.css`

**Interfaces:**
- Produces: `overviewMetrics(data) -> Array<{ key, label, value, unit? }>`, `comparisonMetrics(data, currentKey, previousKey) -> Array<{ key, label, current, previous }>`, and `trendPoints(data) -> Array<{ label, value }>`. All functions tolerate missing or unknown fields.
- Produces: `MetricGrid`, `ComparisonBars`, and `TrendChart` accessible presentation components.
- Consumes: `PageHeader`, `EmptyState`, `InlineState`, and `TechnicalDetails` from Task 1.

- [ ] **Step 1: Write failing transformation tests**

```js
expect(overviewMetrics({ total_records: 4, study_streak: 2 })).toEqual([
  { key: "total_records", label: "有效记录", value: 4, unit: "条" },
  { key: "study_streak", label: "连续学习", value: 2, unit: "天" },
]);

expect(comparisonMetrics({
  this_week: { total_hours: 3 },
  last_week: { total_hours: 2 },
}, "this_week", "last_week")).toContainEqual({
  key: "total_hours", label: "学习时长", current: 3, previous: 2, unit: "小时",
});

expect(trendPoints({ weekly_trend: [{ label: "本周", total_hours: 3 }] }))
  .toEqual([{ label: "本周", value: 3 }]);
```

Run: `npm test -- --run src/features/analysis/analysisPresentation.test.js`

Expected: FAIL because the module does not exist.

- [ ] **Step 2: Implement tolerant pure transformations**

Use an ordered allowlist of known metrics. Convert only finite numbers; return an empty array when no recognized values exist. Never infer a missing value as zero unless the backend explicitly supplies zero.

- [ ] **Step 3: Write failing visual component tests**

Assert `TrendChart` has `role="img"`, an accessible name, a visible text summary containing “本周 3 小时”, and no empty SVG when the point list is empty. Assert comparison bars show both current and previous values as text.

Run: `npm test -- --run src/features/analysis/AnalysisVisuals.test.jsx`

Expected: FAIL because the components do not exist.

- [ ] **Step 4: Implement accessible visuals**

Render metric peers in one un-nested grid. Render comparison bars against the maximum of the displayed values while printing both numbers. Render the trend as a viewBox SVG with points and a polyline; include a visible compact value list and `<title>` so meaning never depends on color or geometry.

- [ ] **Step 5: Recompose AnalysisPage**

Keep the four existing tab values and every request path. Display the domain visualization selected by `active`; place unknown data in `TechnicalDetails`. Keep summary/report buttons, generated summary, export refresh, download URLs, busy state, and errors unchanged semantically.

- [ ] **Step 6: Run analysis RED-GREEN and frontend regression**

Run: `npm test -- --run src/features/analysis/*.test.*`

Expected: transformation, visual, and page tests pass.

Run: `npm test -- --run`

Expected: full suite passes.

- [ ] **Step 7: Commit analysis work**

```powershell
git add web/src/features/analysis web/src/styles.css
git commit -m "feat: visualize learning analysis"
```

---

### Task 5: Plan, Review Queue, and Tools

**Files:**
- Create: `web/src/features/plan/planPresentation.js`
- Create: `web/src/features/plan/planPresentation.test.js`
- Modify: `web/src/features/plan/PlanPage.jsx`
- Modify: `web/src/features/plan/PlanPage.test.jsx`
- Modify: `web/src/features/tools/ToolsPage.jsx`
- Modify: `web/src/features/tools/ToolsPage.test.jsx`
- Modify: `web/src/styles.css`

**Interfaces:**
- Produces: `planSummary(plan) -> { version, phaseName, phaseStatus, requiredDone, requiredTotal, approvalLabel }` with no percentage field.
- Produces: `safePlanDetails(plan) -> object` that removes phase-two `tasks`, `task_states`, percentage-like progress values, and weekly quota structures from display data while retaining non-prohibited technical metadata.
- Consumes: Task 1 shared components.

- [ ] **Step 1: Write failing phase-two safety tests**

```js
const summary = planSummary({
  plan_version: "v7",
  current_phase: { id: 2, name: "Linux 并发与网络编程核心", status: "in_progress" },
  phase_two: { tasks_done: 0, tasks_total: 33, manual_approval: false },
});
expect(summary).toEqual(expect.objectContaining({ requiredDone: 0, requiredTotal: 33 }));
expect(summary).not.toHaveProperty("percentage");
expect(JSON.stringify(safePlanDetails({ phase_two: { tasks: { a: "done" } } })))
  .not.toContain('"tasks"');
```

Run: `npm test -- --run src/features/plan/planPresentation.test.js`

Expected: FAIL because the helper does not exist.

- [ ] **Step 2: Implement plan summary and display-safe detail projection**

Read only server-provided fields. Translate `in_progress`, `completed`, and approval booleans into Chinese labels. Do not calculate a percentage, create a checklist, or expose weekly quota fields.

- [ ] **Step 3: Recompose PlanPage and add failing page assertions**

Render approved/current phase facts in the primary column, knowledge-tree details next, and the first review form beside the review list. Add assertions that the page includes “已确认 0 / 33” for the supplied phase-two fixture and does not include `%`, “检查清单”, or “每周配额”. Keep plan check/export and review POST payload assertions unchanged.

Run: `npm test -- --run src/features/plan/*.test.*`

Expected: page tests pass only after the new composition and labels are implemented.

- [ ] **Step 4: Recompose ToolsPage with health and danger zones**

Convert known health booleans into labeled status rows while retaining raw keys in `TechnicalDetails` so current security assertions remain meaningful. Keep validation, preflight, revocation preview, typed checkpoint confirmation, exact `MIGRATE` value, and all disabled conditions unchanged.

- [ ] **Step 5: Add and satisfy Tools hierarchy tests**

Assert that normal health content is inside the workspace section, both destructive workflows are inside a region named “危险操作”, and buttons remain disabled until their current confirmations match.

Run: `npm test -- --run src/features/tools/ToolsPage.test.jsx`

Expected: targeted tests pass.

Run: `npm test -- --run`

Expected: full suite passes.

- [ ] **Step 6: Commit Plan and Tools work**

```powershell
git add web/src/features/plan web/src/features/tools web/src/styles.css
git commit -m "feat: redesign plan and maintenance views"
```

---

### Task 6: Desktop Visual Acceptance, Narrow Regression, and Full Verification

**Files:**
- Create: `web/e2e/visual-workspace.spec.js`
- Modify: `web/src/styles.css`
- Modify only if a discovered regression requires it: files changed in Tasks 1-5

**Interfaces:**
- Consumes: existing isolated Playwright server and all presentation components.
- Produces: screenshot attachments and machine checks for overflow, timer occlusion, theme application, and narrow fallback reachability.

- [ ] **Step 1: Add a failing desktop visual acceptance test**

For `/`, `/records`, `/analysis`, `/plan`, and `/tools`, test 1024x768 and 1440x900. Assert `document.documentElement.scrollWidth <= document.documentElement.clientWidth`, visible page heading, visible navigation, and no intersection between the fixed timer rectangle and the final page content after scrolling to the bottom. Attach one screenshot per page/viewport.

Run: `npm run test:e2e --prefix web -- visual-workspace.spec.js`

Expected: FAIL before the final CSS contract and fixture-specific selectors are complete.

- [ ] **Step 2: Add dark-mode and narrow fallback checks**

Use `page.emulateMedia({ colorScheme: "dark" })`, assert the root canvas and surface colors differ from light mode, and attach dark screenshots. At 390x844, assert no horizontal overflow, the menu opens, the current page remains reachable, and the timer controls remain visible; do not add phone-specific layout requirements.

- [ ] **Step 3: Finish CSS polish from real screenshots**

Correct only observed problems: text wrapping, stable grid tracks, timer padding, chart label space, focus rings, dark contrast, and fixed-region offsets. Do not add decorative surfaces, nested cards, gradients, oversized headings, or viewport-scaled typography.

- [ ] **Step 4: Run the complete frontend verification**

```powershell
npm run test --prefix web
npm run lint --prefix web
npm run build --prefix web
npm run test:e2e --prefix web
```

Expected: zero failures, zero skipped tests, successful production build.

- [ ] **Step 5: Run the repository verification required by AGENTS.md**

```powershell
python -m pytest -q
python -m compileall -q study_trace run.py
python tests\check_integration_raw.py
```

Expected: all commands exit 0 using isolated test data.

- [ ] **Step 6: Audit the specification requirement by requirement**

Confirm from source, tests, and screenshots that all five pages share the visual system; Today still uses `cards[0]`; theory and practice are independent; phase two has no percentage/checklist/quota; confirmation and danger gates are unchanged; raw technical values remain available; light/dark and supported viewports have no overlap.

- [ ] **Step 7: Run code review and commit final verification changes**

Use the repository `code-review` skill against the pre-implementation commit. Resolve every high-confidence regression, rerun affected tests, then commit only implementation-owned files:

```powershell
git add web/src web/e2e/visual-workspace.spec.js
git commit -m "feat: complete frontend visual redesign"
```
