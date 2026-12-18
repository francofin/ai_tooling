# Stock Page Date Window Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** One shared date window (period buttons + slider) under the stock/ETF price chart that narrows the price chart and the 4 momentum panels together.

**Architecture:** Window state lives in a hook used by the page. `PriceChart` and `MomentumCharts` take a `range` and slice their data after deciding, on the full history, which series to show. Presets and slicing are pure helpers in `chartPresets.mjs`.

**Tech Stack:** Next.js Pages Router, React, react-chartjs-2 (Chart.js 3.9), react-bootstrap, react-range, `node:test`.

**Spec:** `fintank/docs/superpowers/specs/2026-12-17-stock-chart-window-design.md`

Paths are relative to `fintank/` in the worktree `/home/franc/projects/ai_agents/ai_tooling-worktrees/stock-chart-window`; git commands run from the worktree root.

## Global Constraints
- Presets in this order: `1M`, `3M`, `6M`, `YTD`, `1Y`, `5Y`, `10Y`, `All`. The homepage pop-up keeps its `PRESETS` (no 5Y/10Y).
- The page opens on All; the server render is unchanged.
- No backend change, no new dependency; statements and the index page are untouched.
- Prettier + eslint on changed files; reformats of already-failing files in their own commit. Never `git commit -a`.

## Review Focus
1. **Zooming into a stretch where an MA is all null** (early history, 200-day MA): the legend keeps the same entries. Pinned in Task 3, Step 1.
2. **Switching ticker** (client navigation between stock pages): the window resets to All, with no stale out-of-range indices. Pinned in Task 2 (the hook resets on a new first date or length; `sliceWindow` clamps).
3. **History shorter than a preset** (a 2-year-old listing, 5Y/10Y): falls back to the full series; no crash. Pinned by a test in Task 1.
4. **ETF page**: the same controls work. Pinned in Task 4.
5. **Hydration:** the first client render equals the server render (All). Pinned in Task 2 (initial state is derived, not read from `window`).

---

### Task 1: 5Y/10Y presets and `sliceWindow`

**Files:** Modify `src/utils/chartPresets.mjs`, `src/utils/chartPresets.test.mjs`

**Interfaces:**
- Produces: `DETAIL_PRESETS: string[]`; `presetRange` accepts `'5Y'` (60 months) and `'10Y'` (120 months); `sliceWindow(values: any[] | undefined, range: [number, number] | null) -> any[]` (clamped inclusive slice; `range` null → a copy of all; non-array → `[]`).

- [ ] **Step 1: Failing tests**
```js
test('detail presets add 5Y and 10Y', () => {
  assert.deepEqual(DETAIL_PRESETS, ['1M', '3M', '6M', 'YTD', '1Y', '5Y', '10Y', 'All'])
  const D = ['2014-01-02', '2016-12-19', '2016-12-20', '2021-12-17', '2021-12-20', '2026-12-17']
  assert.deepEqual(presetRange(D, '5Y'), [3, 5]) // target 2021-12-17
  assert.deepEqual(presetRange(D, '10Y'), [1, 5]) // target 2016-12-17 -> first on/after is 12-19
})
```
```js
test('a preset longer than the history gives the full series', () => {
  assert.deepEqual(presetRange(['2025-06-02', '2026-12-17'], '10Y'), [0, 1])
})
test('sliceWindow', () => {
  assert.deepEqual(sliceWindow([1, 2, 3, 4], [1, 2]), [2, 3])
  assert.deepEqual(sliceWindow([1, 2, 3], null), [1, 2, 3])
  assert.deepEqual(sliceWindow([1, 2, 3], [1, 99]), [2, 3])   // clamped
  assert.deepEqual(sliceWindow(undefined, [0, 1]), [])
})
```
- [ ] **Step 2:** `node --test src/utils/chartPresets.test.mjs`. Expected: FAIL (no export `DETAIL_PRESETS`).
- [ ] **Step 3:** Implement: add `'5Y': 60, '10Y': 120` to `MONTHS_BACK`; export `DETAIL_PRESETS`; add `sliceWindow`.
- [ ] **Step 4:** Same command. Expected: all pass (9 old + 3 new).
- [ ] **Step 5:** Commit `feat(stock-charts): 5Y/10Y presets and sliceWindow helper`.

### Task 2: Window hook and controls

**Files:** Create `src/hooks/useDateWindow.js`, `src/componentsLegacy/StockDetail/DateWindowControls.js`

**Interfaces:**
- Consumes: `presetRange`, `DETAIL_PRESETS` (Task 1); `IndexRangeSlider({ labels, range, onChange })` (existing, `Homepage/IndexRangeSlider`).
- Produces: `useDateWindow(dates: string[]) -> { range: [number, number], activePreset: string|null, pickPreset(p), dragRange(r), isFull: boolean }`. The initial and reset value is `presetRange(dates, 'All')`, reset when `dates.length` or `dates[0]` changes. `DateWindowControls({ dates, window })`, where `window` is the hook's return value: the `DETAIL_PRESETS` buttons (`size="sm"`, `primary` when active else `outline-primary`, `aria-pressed`, group `aria-label="Period"`), then `IndexRangeSlider`.

- [ ] **Step 1:** Write the hook. The initial state comes from `presetRange(dates, 'All')` (pure, same on server and client). A ticker change resets via a `key` of `${dates.length}:${dates[0]}` compared in an effect.
- [ ] **Step 2:** Write the controls. Buttons wrap; styles reuse `.index-chart-modal-presets` (rename it to the shared `.chart-window-presets` in `_index-chart-range.scss` and update `IndexChartModal`).
- [ ] **Step 3:** eslint on both files plus `IndexChartModal.js`; the sass compile passes.
- [ ] **Step 4:** Commit `feat(stock-charts): shared date window hook and controls`.

### Task 3: Charts take a window

**Files:** Modify `src/componentsLegacy/StockDetail/PriceChart.js`, `src/componentsLegacy/StockDetail/MomentumCharts.js`

**Interfaces:**
- Consumes: `sliceWindow` (Task 1).
- Produces: `PriceChart({ dates, series, range?, children? })` renders `children` (the controls) under the chart; `MomentumCharts({ dates, series, range? })` shows `Showing <dates[start]> → <dates[end]>` under its heading when `range` is set and isn't the full history.

- [ ] **Step 1:** Keep `useAvailableSeries` and the panel filter on the **full** `series`. Slice `labels` and each dataset's `data` with `sliceWindow(…, range)` in the `useMemo` (add `range` to the deps).
- [ ] **Step 2:** eslint on both files.
- [ ] **Step 3:** Commit `feat(stock-charts): price and momentum charts draw a date window`.

### Task 4: Wire the pages

**Files:** Modify `src/pages/stock-data/[ticker].js`, `src/pages/etf-data/[ticker].js`

- [ ] **Step 1:** In both page components: `const dateWindow = useDateWindow(dates)` (never name it `window`: it would shadow the browser global). Render `<PriceChart dates series range={dateWindow.range}><DateWindowControls dates={dates} dateWindow={dateWindow} /></PriceChart>`, and `<MomentumCharts … range={dateWindow.range} />`. Call the hook before any early return (rules of hooks).
- [ ] **Step 2:** eslint on both pages.
- [ ] **Step 3:** Commit `feat(stock-charts): one date window for the stock and ETF page charts`.

### Task 5: Checks and hand-over
- [ ] Prettier check on changed files; `node --test src/utils/chartPresets.test.mjs`; the sass compile.
- [ ] Franc starts the servers (Django from the main folder; `npm run dev` from the worktree); the owner checks MRVL and one ETF: buttons, slider, the momentum "Showing" line, ticker switch, no console or hydration errors.
- [ ] A fresh reviewer on the whole branch; fix Critical/Important test-first.
- [ ] Hand over: push command, PR title and description.
