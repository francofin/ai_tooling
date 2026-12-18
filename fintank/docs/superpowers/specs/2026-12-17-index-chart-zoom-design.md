# Index chart zoom: design (short)

Date: 2026-12-17 · Size: small change · Branch `feat/index-chart-zoom`

## Intent
Visitors to the homepage want a closer look at any of the 15 index charts and want to see a chosen stretch of time, not only the full 5 years.

## Goals
- Clicking any index card opens it large in a pop-up (react-bootstrap `Modal`, about 80% of the screen).
- In the pop-up, a two-handle slider narrows the chart to a date window. Dragging the shaded middle moves the window along the history, and the axes rescale to what is visible.
- Quick buttons: **1M · 3M · 6M · YTD · 1Y · All**. Each one sets the slider handles, ending at the latest point.
- The start and end dates are shown under the slider. The level banner reports the last point in the window.
- **No volume → no volume axis**, on the cards and in the pop-up. FMP sends volume 0 on every day for Russell 1000 (`^RUI`), VIX, and the 10-year and 30-year Treasury yields; the 13-week Treasury yield has 1 non-zero day. When a series has no non-zero volume, drop the volume bars, the right axis and the "Volume" legend entry. Checked against FMP stable on 2026-12-17. FTSE has volume on only 698 of 1,265 days, so it keeps its volume.

## Non-goals
- No backend change. History stays at what the API serves today (2021-12-20 to now). Owner chose 2026-12-17 to keep 5 years.
- No wheel, pinch or drag-to-zoom on the canvas (`chartjs-plugin-zoom`): it adds a library and works badly on phones.
- No change to the research post picker (`Markets/IndexChartPicker`) beyond sharing its slider.

## Anti-goals
- The cards must look the same as today, apart from the hidden empty volume axis on the 5 indexes above.
- The pop-up must not fetch again: it reuses the data the card already has.

## Approaches
1. **Pop-up with the existing slider (picked).** Reuse `IndexChartView`, the `react-range` slider from `IndexChartPicker`, and `sliceChartData`/`fullRange` from `src/utils/chartRange.js`. No new dependency.
2. Canvas zoom with `chartjs-plugin-zoom`. A new dependency and poor on touch screens; rejected.
3. Expand the card in place instead of a pop-up. It breaks the 3-column grid layout; rejected.

## How (builder's calls, all mine)
- Pull the slider out of `IndexChartPicker` into a shared `IndexRangeSlider` component that both the picker and the pop-up use. Move its styles from `scss/user/_profile-page.scss` into a shared partial, so the slider looks the same on the homepage.
- Preset maths is a pure helper in `chartRange.js` (`presetRange(labels, preset)` → `[start, end]`), with unit tests. YTD starts at the first label in the latest label's calendar year. 1M, 3M, 6M and 1Y count back calendar months or a year from the latest label, then take the first label on or after that date. If the history is too short, the preset falls back to All.
- The no-volume rule lives in `useIndexCharter`: if every volume value is 0 or missing, leave out the volume dataset and the `yVolume` scale.
- The card gets a pointer cursor and a small "expand" icon. It opens on a click and on Enter or Space (keyboard), and has an `aria-label`.
- The pop-up chart is taller (about 60% of the window height).
- Prettier and eslint on changed files; reformats of already-failing files in their own commit.
