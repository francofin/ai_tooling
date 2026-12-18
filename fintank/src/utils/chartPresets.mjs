/**
 * Period presets and volume detection for the index charts.
 *
 * Plain `.mjs` so `node --test` can load it; `chartRange.js` is bundler-only.
 * Labels are ascending `YYYY-MM-DD` strings, which sort and compare correctly
 * as strings, so no Date parsing is needed to search them.
 */

/** Button order in the chart pop-up. */
export const PRESETS = ['1M', '3M', '6M', 'YTD', '1Y', 'All']

/** Button order on stock and ETF pages, whose history can reach back to 1999. */
export const DETAIL_PRESETS = ['1M', '3M', '6M', 'YTD', '1Y', '5Y', '10Y', 'All']

const MONTHS_BACK = { '1M': 1, '3M': 3, '6M': 6, '1Y': 12, '5Y': 60, '10Y': 120 }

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
 * Chart options for the zoomed pop-up, fitted to the visible window.
 *
 * - Price (`y`) starts near the data instead of at 0. In a bar/line chart
 *   Chart.js anchors linear axes at 0, which flattens an index that moves a
 *   few percent.
 * - Volume (`yVolume`, when present) tops out at 3x the tallest visible bar,
 *   so the bars stay in the bottom third under the price line.
 *
 * Returns a copy; the card's own options are left as they are.
 *
 * @param options  Chart.js options as built by `useIndexCharter`
 * @param volumes  the volume values in the visible window
 */
export const fitZoomAxes = (options, volumes) => {
  if (!options) return options
  const scales = { ...(options.scales ?? {}) }
  scales.y = { ...scales.y, beginAtZero: false, grace: '5%' }

  const tallest = Math.max(0, ...(volumes ?? []).map((v) => Number(v) || 0))
  if (scales.yVolume && tallest > 0) {
    scales.yVolume = { ...scales.yVolume, max: tallest * 3 }
  }
  return { ...options, scales }
}

/**
 * The inclusive `[start, end]` slice of one series, clamped to its length.
 * A null range gives a copy of everything; a missing series gives `[]`.
 */
export const sliceWindow = (values, range) => {
  if (!Array.isArray(values)) return []
  if (!range) return values.slice()
  const last = values.length - 1
  const lo = Math.max(0, Math.min(range[0], last))
  const hi = Math.max(lo, Math.min(range[1], last))
  return values.slice(lo, hi + 1)
}

/**
 * Identity of a page's series for resetting its date window. The symbol is part
 * of it because many large caps share both history length and first date
 * (AAPL and MSFT), so the dates alone can't tell two tickers apart.
 */
export const windowKey = (symbol, dates) => {
  const labels = dates ?? []
  return `${symbol ?? ''}:${labels.length}:${labels[0] ?? ''}:${labels[labels.length - 1] ?? ''}`
}
