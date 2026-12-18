# Index Chart Zoom Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Clicking any of the 15 homepage index charts opens it in a large pop-up with period buttons and a two-handle date slider. Charts whose series has no volume drop the volume bars and axis.

**Architecture:** Pure date-window maths goes in a new tested `.mjs` helper. The `react-range` slider moves out of `Markets/IndexChartPicker` into a shared component. A new `IndexChartModal` reuses `IndexChartView` and `sliceChartData` on the data the card already fetched. The no-volume rule sits in `useIndexCharter`, so cards, the pop-up and the research post picker all get it.

**Tech Stack:** Next.js Pages Router, React, react-bootstrap `Modal`/`Button`, Chart.js 3.9 via react-chartjs-2, `react-range`, SCSS, `node:test`.

**Spec:** `fintank/docs/superpowers/specs/2026-12-17-index-chart-zoom-design.md`

Paths in **Files** and the run commands are relative to `fintank/` in the worktree `/home/franc/projects/ai_agents/ai_tooling-worktrees/index-chart-zoom`; `git add`/`git commit` run from the worktree root (paths start with `fintank/`).

## Global Constraints

- No backend change. History stays at what `/api/index-history/<key>/` serves (2021-12-20 to now).
- No new npm dependency (no `chartjs-plugin-zoom`).
- The cards look the same as today, except for the hidden empty volume axis on the no-volume indexes.
- The pop-up does not fetch; it uses the card's `chartData`/`chartOptions`.
- Presets, in this order and with these labels: `1M`, `3M`, `6M`, `YTD`, `1Y`, `All`.
- Prettier + eslint on changed files. Reformats of files that already failed go in their own commit.
- Never `git commit -a`; stage exact paths. Never run `next build` in the main folder. Franc starts all servers.

## Review Focus

1. **Click while the card is still loading:** nothing opens (no empty pop-up). Pinned in Task 4, Step 4.
2. **Reopening the pop-up, or opening another card:** it always opens on `All`, never on a window left over from last time. Pinned in Task 4, Step 4.
3. **A preset that would leave one point** (e.g. `1M` when only the last label is within a month): the window still spans two points, so Chart.js draws a line. Pinned by a test in Task 1.
4. **Month-end dates** (1M back from 03-31): clamp to 02-28 instead of rolling over into March. Pinned by a test in Task 1.
5. **Dragging the slider after picking a preset:** the preset button no longer shows as active. Pinned in Task 4, Step 4.

---

### Task 1: Preset and volume helpers

**Files:**
- Create: `src/utils/chartPresets.mjs`
- Test: `src/utils/chartPresets.test.mjs`
- Modify: `../.github/workflows/fintank-deploy.yml` (add a test step after "Earnings notes page helpers test")

**Interfaces:**
- Produces: `PRESETS: string[]` = `['1M','3M','6M','YTD','1Y','All']`; `presetRange(labels: string[], preset: string) -> [number, number]` (inclusive label indices); `hasVolume(volumes: Array<number|null|undefined> | undefined) -> boolean`.

- [ ] **Step 1: Write the failing tests** in `src/utils/chartPresets.test.mjs` (`node:test` + `node:assert/strict`, same style as `calendarDate.test.mjs`):

```js
const L = ['2025-12-30','2025-12-31','2026-01-02','2026-06-16','2026-09-16','2026-11-16','2026-11-17','2026-12-16','2026-12-17']

test('presets count back from the latest label', () => {
  assert.deepEqual(presetRange(L, '1M'), [6, 8])   // target 2026-11-17
  assert.deepEqual(presetRange(L, '3M'), [5, 8])   // target 2026-09-17 -> first on/after is 11-16
  assert.deepEqual(presetRange(L, '6M'), [4, 8])   // target 2026-06-17
  assert.deepEqual(presetRange(L, 'YTD'), [2, 8])  // first label in 2026
  assert.deepEqual(presetRange(L, '1Y'), [0, 8])   // target 2025-12-17, before the first label
  assert.deepEqual(presetRange(L, 'All'), [0, 8])
})
test('month-end clamps instead of rolling over', () => {
  assert.deepEqual(presetRange(['2026-02-27','2026-03-02','2026-03-31'], '1M'), [1, 2]) // target 02-28
})
test('a window always spans two points when it can', () => {
  assert.deepEqual(presetRange(['2026-01-01','2026-12-17'], '1M'), [0, 1])
})
test('empty, single and unknown inputs', () => {
  assert.deepEqual(presetRange([], '1M'), [0, 0])
  assert.deepEqual(presetRange(['2026-12-17'], 'YTD'), [0, 0])
  assert.deepEqual(presetRange(L, 'nope'), [0, 8])
})
test('hasVolume', () => {
  assert.equal(hasVolume(undefined), false)
  assert.equal(hasVolume([]), false)
  assert.equal(hasVolume([0, 0, null]), false)
  assert.equal(hasVolume([0, 5]), true)
})
```

- [ ] **Step 2: Run it and see it fail.** Run `node --test src/utils/chartPresets.test.mjs`. Expected: FAIL (cannot find module `./chartPresets.mjs`).

- [ ] **Step 3: Implement `src/utils/chartPresets.mjs`.** Labels are `YYYY-MM-DD`, ascending; compare them as strings. For `nM`/`1Y` (12 months), take the latest label, step back n months in UTC, and clamp the day to the last day of the target month. Start = the first index whose label is `>=` the target (0 if none is earlier). For `YTD`, start = the first label with the latest label's year. `All` or an unknown preset gives `fullRange` (`[0, len-1]`, `[0,0]` when empty; re-implement locally, since `chartRange.js` is not importable from `node --test`). If `start === end && len > 1`, then `start = end - 1`.

- [ ] **Step 4: Run it and see it pass.** Run `node --test src/utils/chartPresets.test.mjs`. Expected: all 5 pass.

- [ ] **Step 5: Add the CI step** to `.github/workflows/fintank-deploy.yml` after "Earnings notes page helpers test":
```yaml
      - name: Chart preset helpers test
        run: node --test fintank/src/utils/chartPresets.test.mjs
```

- [ ] **Step 6: Commit**
```bash
git add fintank/src/utils/chartPresets.mjs fintank/src/utils/chartPresets.test.mjs .github/workflows/fintank-deploy.yml
git commit -m "feat(index-charts): preset window and has-volume helpers"
```

### Task 2: Hide volume when a series has none

**Files:**
- Modify: `src/hooks/useIndexChart.js`

**Interfaces:**
- Consumes: `hasVolume` from Task 1 (`import { hasVolume } from '../utils/chartPresets.mjs'`).
- Produces: unchanged return shape `{ chartData, chartOptions, indexName, loading }`. When there is no volume, `chartData.datasets` holds only the price line (index 0) and `chartOptions.scales` has no `yVolume` key.

- [ ] **Step 1: Change the hook.** Build the volume dataset and the `yVolume` scale only when `hasVolume(volumes)`. Everything else stays as it is, including the price dataset at index 0, which `IndexChartView` reads for the banner.

- [ ] **Step 2: Lint.** Run `npx eslint src/hooks/useIndexChart.js`. Expected: no new errors. The browser check is in Task 5.

- [ ] **Step 3: Commit**
```bash
git add fintank/src/hooks/useIndexChart.js
git commit -m "fix(index-charts): drop the empty volume axis when FMP sends no volume"
```

### Task 3: Shared range slider

**Files:**
- Create: `src/componentsLegacy/Homepage/IndexRangeSlider.js`
- Create: `src/scss/user/_index-chart-range.scss`
- Modify: `src/scss/user/_user.scss` (add `@import 'index-chart-range';`)
- Modify: `src/scss/user/_profile-page.scss` (remove the `& .index-chart-range { … }` block, about lines 385–422)
- Modify: `src/componentsLegacy/Markets/IndexChartPicker.js` (render `IndexRangeSlider` in place of its inline `Range` markup)

**Interfaces:**
- Produces: `IndexRangeSlider({ labels: string[], range: [number, number], onChange: (range) => void })`, the default export. It renders the `react-range` `Range` (step 1, min 0, max `labels.length - 1`), the track fill (`#0d6efd` on `#d5d8dc`), thumbs, and the start/end date labels, inside `<div className="index-chart-range">`. It renders nothing if `labels.length < 2`.

- [ ] **Step 1: Create the component** by moving the `Range` markup, the colour constants and the date labels out of `IndexChartPicker`.
- [ ] **Step 2: Move the styles.** Copy the `.index-chart-range` block into `_index-chart-range.scss` as a top-level rule (not nested under `.profile-page`), because the homepage and the modal portal sit outside `.profile-page`. Then delete it from `_profile-page.scss`.
- [ ] **Step 3: Switch the picker** to `<IndexRangeSlider labels={labels} range={range} onChange={setRange} />` and drop its now-unused imports (`Range`, `getTrackBackground`, the colour constants).
- [ ] **Step 4: Lint.** Run `npx eslint src/componentsLegacy/Homepage/IndexRangeSlider.js src/componentsLegacy/Markets/IndexChartPicker.js`. Expected: clean.
- [ ] **Step 5: Commit**
```bash
git add fintank/src/componentsLegacy/Homepage/IndexRangeSlider.js fintank/src/scss/user/_index-chart-range.scss fintank/src/scss/user/_user.scss fintank/src/scss/user/_profile-page.scss fintank/src/componentsLegacy/Markets/IndexChartPicker.js
git commit -m "refactor(index-charts): share the date-range slider and its styles"
```

### Task 4: Pop-up and clickable cards

**Files:**
- Create: `src/componentsLegacy/Homepage/IndexChartModal.js`
- Modify: `src/componentsLegacy/Homepage/IndexChartCard.js`
- Modify: `src/scss/user/_index-chart-range.scss` (card hover/expand-icon and modal sizing)

**Interfaces:**
- Consumes: `PRESETS`, `presetRange` (Task 1); `IndexRangeSlider` (Task 3); `sliceChartData` from `src/utils/chartRange.js`; `IndexChartView` (existing, `height` prop in px).
- Produces: `IndexChartModal({ show: boolean, onHide: () => void, chartData, chartOptions, indexName: string })`.

- [ ] **Step 1: Build `IndexChartModal`.** react-bootstrap `<Modal show onHide centered dialogClassName="index-chart-modal">` with `<Modal.Header closeButton><Modal.Title>{indexName}</Modal.Title></Modal.Header>`. Its body has, from top to bottom: a row of `size="sm"` `Button`s, one per `PRESETS` entry (`variant="primary"` when active, else `"outline-primary"`; not `outline-secondary`, which is white on white in this theme); `IndexChartView` with `chartData={sliceChartData(chartData, range)}` and `height` = `Math.round(window.innerHeight * 0.6)`, read when the modal opens; and `IndexRangeSlider`. State: `range` and `activePreset`. On every `show` false→true, reset to `presetRange(labels, 'All')` with `activePreset = 'All'`. A preset click sets both. A slider `onChange` sets `range` and `activePreset = null`. Wrap the body in `<div className="index-chart-panel">`, so the chart keeps its light surface.
- [ ] **Step 2: Make the card clickable.** In `IndexChartCard`, wrap `IndexChartView` in a `div` with `role="button"`, `tabIndex={0}`, `className="index-chart-card"`, `aria-label={`Open a larger ${indexName} chart`}`. It opens the modal on `onClick` and on `onKeyDown` Enter/Space (`preventDefault` on Space). While `loading`, it does nothing and has no `role`/`tabIndex`. Add a small inline-SVG expand icon (top-right, `aria-hidden="true"`), shown only when loaded. Render `<IndexChartModal show={open} onHide={() => setOpen(false)} … />` with the hook's values.
- [ ] **Step 3: Styles.** `.index-chart-card { position: relative; cursor: pointer; }`, plus a focus-visible outline in `$primary` and the icon absolutely placed top-right at 0.6 opacity (1 on hover). `.index-chart-modal { max-width: min(80vw, 1400px); }`, and on screens narrower than 768px, `max-width: 100%`.
- [ ] **Step 4: Self-check the Review Focus items in code:** no handler and no role while `loading`; range reset on every open; a slider drag clears `activePreset`; a one-point preset is already handled by Task 1.
- [ ] **Step 5: Lint.** Run `npx eslint src/componentsLegacy/Homepage/IndexChartModal.js src/componentsLegacy/Homepage/IndexChartCard.js`. Expected: clean.
- [ ] **Step 6: Commit**
```bash
git add fintank/src/componentsLegacy/Homepage/IndexChartModal.js fintank/src/componentsLegacy/Homepage/IndexChartCard.js fintank/src/scss/user/_index-chart-range.scss
git commit -m "feat(index-charts): click a chart to open it large with period buttons and a slider"
```

### Task 5: Format, browser check, hand-over

- [ ] **Step 1: Prettier.** Run `npx prettier --check` on every file changed on the branch (`git diff --name-only 037a9f8 -- fintank/src`). Files that were already failing before this branch get their reformat in a separate `style:` commit.
- [ ] **Step 2: Unit tests.** Run `node --test src/utils/chartPresets.test.mjs`. Expected: pass.
- [ ] **Step 3: Franc starts the servers** (Claude gives the commands; the backend runs from the main folder, since there is no backend change):
  - `cd /home/franc/projects/ai_agents/ai_tooling/fintank/backend && python manage.py runserver`
  - `cd /home/franc/projects/ai_agents/ai_tooling-worktrees/index-chart-zoom/fintank && npm run dev`
- [ ] **Step 4: Browser check (Playwright, http://localhost:8020/).** Confirm: all 15 cards render as before. Russell 1000, VIX and the 3 Treasury cards have no volume axis or legend entry. S&P 500 keeps its volume. Clicking S&P 500 opens the pop-up on `All`, and `1M`/`YTD` narrow the dates under the slider. Dragging a handle clears the active button. Esc closes the pop-up, and reopening shows `All` again. Enter on a focused card opens it. The research post chart (a post with `indexChart`) still shows its slider styled as before. No console errors.
- [ ] **Step 5: Hand-over.** Give Franc the branch, the push command, and a ready-to-paste PR title and description. After the merge: remove the worktree's `node_modules` and `.env` symlinks, `git worktree remove`, delete the branch, and check the live homepage.
