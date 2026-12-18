/**
 * Period presets and volume detection for the index charts.
 *
 * Plain `.mjs` so `node --test` can load it; `chartRange.js` is bundler-only.
 * Labels are ascending `YYYY-MM-DD` strings, which sort and compare correctly
 * as strings, so no Date parsing is needed to search them.
 */

/** Button order in the chart pop-up. */
export const PRESETS = ['1M', '3M', '6M', 'YTD', '1Y', 'All']

const MONTHS_BACK = { '1M': 1, '3M': 3, '6M': 6, '1Y': 12 }

const pad = (n) => String(n).padStart(2, '0')

/**
 * The calendar date `months` before `label`, with the day clamped to the
 * target month's length (03-31 minus one month is 02-28, not 03-03).
 */
const monthsBefore = (label, months) => {
  const [y, m, d] = label.split('-').map(Number)
  const total = y * 12 + (m - 1) - months
  const ty = Math.floor(total / 12)
  const tm = (total % 12) + 1
  const lastDay = new Date(Date.UTC(ty, tm, 0)).getUTCDate()
  return `${ty}-${pad(tm)}-${pad(Math.min(d, lastDay))}`
}

/** Index of the first label on or after `target` (the last label if none is). */
const firstOnOrAfter = (labels, target) => {
  const i = labels.findIndex((label) => label >= target)
  return i === -1 ? labels.length - 1 : i
}

/**
 * The `[start, end]` label window (inclusive) for a preset, ending at the
 * latest label. Unknown presets and `All` give the full series. A window is
 * widened to two points when the series has them, so Chart.js has a line to draw.
 */
export const presetRange = (labels, preset) => {
  const end = Math.max(0, (labels?.length ?? 0) - 1)
  if (end === 0) return [0, 0]

  const latest = labels[end]
  let start = 0
  if (preset === 'YTD') {
    start = firstOnOrAfter(labels, `${latest.slice(0, 4)}-01-01`)
  } else if (MONTHS_BACK[preset]) {
    start = firstOnOrAfter(labels, monthsBefore(latest, MONTHS_BACK[preset]))
  }

  if (start >= end) start = end - 1
  return [start, end]
}

/** True when at least one volume value is a non-zero number. */
export const hasVolume = (volumes) => Array.isArray(volumes) && volumes.some((v) => Number(v) > 0)

/**
 * Chart options with the price axis (`y`) fitted to the data instead of
 * starting at 0. In a bar/line chart Chart.js anchors linear axes at 0, which
 * flattens an index that moves a few percent. Volume keeps its 0 base.
 * Returns a copy; the card's own options are left as they are.
 */
export const fitPriceAxis = (options) => {
  if (!options) return options
  const scales = options.scales ?? {}
  return {
    ...options,
    scales: { ...scales, y: { ...scales.y, beginAtZero: false, grace: '5%' } },
  }
}
