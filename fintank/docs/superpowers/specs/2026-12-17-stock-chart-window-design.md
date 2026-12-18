# Stock page date window: design (short)

Date: 2026-12-17 · Size: small change · Branch `feat/stock-chart-window`

## Intent
On stock and ETF pages, 20+ years of daily history squeezes recent moves into the right edge (MRVL 2025 in the owner's screenshot). Readers should be able to zoom every chart to a period.

## Goals
- **One shared date window** for the page (owner's choice 2026-12-17). Period buttons **1M · 3M · 6M · YTD · 1Y · 5Y · 10Y · All** and the two-handle slider sit under the Price & Moving Averages chart. They narrow that chart and the 4 Momentum & Risk panels together.
- When the window is not the full history, the Momentum & Risk heading shows a "Showing <start> → <end>" line, so the reader knows why those panels changed.
- Same on `/stock-data/<ticker>` and `/etf-data/<ticker>` (they share the components).
- The page opens on **All**, so first load and server HTML stay as today. A new ticker resets to All.

## Non-goals
- Financial statements keep their own range buttons.
- No backend or data change; no new dependency; the index detail page is not touched.

## Anti-goals
- Legend entries must not come and go while zooming. Which MAs and panels show is decided on the full history, then the data is sliced.
- No hydration mismatch: the server render is the All window.

## Approaches
1. **One window state at page level (picked by the owner).** The page owns the window; the charts take `range` and slice.
2. Each chart has its own controls: 5 sets of controls, and dates don't line up. Rejected.

## How (builder's calls, mine)
- Reuse `Homepage/IndexRangeSlider` and `src/utils/chartPresets.mjs`. Add `5Y` (60 months) and `10Y` (120 months) to `presetRange`. Export `DETAIL_PRESETS`. Add a pure `sliceWindow(values, range)` with tests.
- New hook `useDateWindow(dates)` → `{ range, activePreset, pickPreset, dragRange }`, as in the homepage pop-up: a drag clears the active button, and it resets to All when the series changes.
- New `StockDetail/DateWindowControls` (buttons + slider).
- `PriceChart` and `MomentumCharts` take an optional `range` (default: full history).
- Prettier + eslint on changed files; reformats of already-failing files in their own commit.
