// Pure display maths for the public portfolio page.
export const HORIZONS = ['YTD', '1Y', '2Y', '3Y', '5Y', 'SI']
export const ANNUALIZED = new Set(['2Y', '3Y', '5Y', 'SI'])
export const WINDOWS = [
  ['Quarter', 63],
  ['1 year', 252],
  ['3 years', 756],
  ['5 years', 1260],
]
const DAYS_PER_YEAR = 252
const MS_PER_YEAR = 365.25 * 24 * 3600 * 1000
const isNum = (v) => typeof v === 'number' && Number.isFinite(v)

export const yearsBetween = (a, b) => (new Date(b) - new Date(a)) / MS_PER_YEAR

/** Returns for 2Y and longer horizons are shown per year; shorter ones as total return. */
export const annualizeIfLong = (ret, horizon, start, asOf) => {
  if (!isNum(ret)) return null
  if (!ANNUALIZED.has(horizon)) return ret
  const years = yearsBetween(start, asOf)
  return years > 0 ? (1 + ret) ** (1 / years) - 1 : null
}

/** Growth from the last date <= start to the last date <= end (default: the last date). */
export const growthSince = (dates, values, start, end) => {
  let i = -1
  let j = -1
  for (let k = 0; k < dates.length; k += 1) {
    if (dates[k] <= start) i = k
    if (end === undefined || dates[k] <= end) j = k
  }
  const first = i >= 0 ? values[i] : null
  const last = j >= 0 ? values[j] : null
  return isNum(first) && isNum(last) && first !== 0 ? last / first - 1 : null
}

/** Annual growth over the series, from the first priced date to the last date. */
export const annualGrowth = (dates, values) => {
  const i = values.findIndex(isNum)
  const last = values[values.length - 1]
  if (i < 0 || !isNum(last)) return null
  const years = yearsBetween(dates[i], dates[dates.length - 1])
  return years > 0 ? (last / values[i]) ** (1 / years) - 1 : null
}

/**
 * One growth line across backtest and live: the live segment restarts at 1,
 * so each live value is multiplied by the last backtest value.
 */
export const chainedGrowth = (performance, currency) => {
  const { dates = [], segment = [] } = performance || {}
  const values = performance?.[currency] || []
  let base = null
  return dates.map((_, i) => {
    const v = values[i]
    if (!isNum(v)) return null
    if (segment[i] === 'live') return isNum(base) ? v * base : null
    base = v
    return v
  })
}

/** Rolling return (annualized past a year) and annualized volatility, O(n) with prefix sums. */
export const rolling = (dates, values, segment, days, drawEvery = 5) => {
  const chained = chainedGrowth({ dates, segment, X: values }, 'X')
  const idx = []
  chained.forEach((v, i) => {
    if (isNum(v)) idx.push(i)
  })
  const ret = []
  const vol = []
  const daily = idx.map((i, k) => (k ? chained[i] / chained[idx[k - 1]] - 1 : 0))
  let sum = 0
  let sumSq = 0
  for (let k = 1; k < idx.length; k += 1) {
    sum += daily[k]
    sumSq += daily[k] * daily[k]
    if (k > days) {
      sum -= daily[k - days]
      sumSq -= daily[k - days] * daily[k - days]
    }
    if (k >= days && (k % drawEvery === 0 || k === idx.length - 1)) {
      const x = new Date(dates[idx[k]]).getTime()
      const growth = chained[idx[k]] / chained[idx[k - days]]
      const r = days > DAYS_PER_YEAR ? growth ** (DAYS_PER_YEAR / days) - 1 : growth - 1
      const mean = sum / days
      const v = Math.sqrt(Math.max(sumSq / days - mean * mean, 0) * DAYS_PER_YEAR)
      ret.push({ x, y: r })
      vol.push({ x, y: v })
    }
  }
  return { ret, vol }
}

/** Performance with a chosen benchmark series attached as `benchmark: {CAD, USD}`. */
export const withBenchmark = (performance, series) => {
  if (!performance || !series) return performance
  return { ...performance, benchmark: { CAD: series.CAD, USD: series.USD } }
}

/** Horizon table rows; portfolio figures come from the live record, not the attribution re-run. */
export const horizonRows = (attribution, performance, benchSeries, asOf, currency) => {
  const portfolioLine = chainedGrowth(performance, currency)
  const benchLine = benchSeries?.[currency] || []
  const dates = performance?.dates || []
  const rows = []
  HORIZONS.forEach((h) => {
    const row = attribution?.horizons?.[h]
    if (!row) return
    const { start } = row
    const portfolio = annualizeIfLong(growthSince(dates, portfolioLine, start), h, start, asOf)
    const benchmark = annualizeIfLong(growthSince(dates, benchLine, start), h, start, asOf)
    rows.push({
      h,
      portfolio,
      benchmark,
      difference: portfolio === null || benchmark === null ? null : portfolio - benchmark,
      mixed: row.segment === 'mixed',
    })
  })
  return rows
}

/** The file's performance ({CAD: {portfolio, benchmark}}) as flat arrays ({CAD: [...]}) for the maths above. */
export const flatPerformance = (performance) => {
  if (!performance) return null
  return {
    dates: performance.dates || [],
    segment: performance.segment || [],
    CAD: performance.CAD?.portfolio || [],
    USD: performance.USD?.portfolio || [],
  }
}

/** A benchmark series ({CAD, USD}) on its own dates, laid on the performance dates (null where it has none). */
export const alignSeries = (dates, seriesDates, series) => {
  if (!series) return series
  if (!seriesDates || (seriesDates.length === dates.length && seriesDates.every((d, i) => d === dates[i])))
    return series
  const at = new Map(seriesDates.map((d, i) => [d, i]))
  const lay = (values = []) => dates.map((d) => (at.has(d) && isNum(values[at.get(d)]) ? values[at.get(d)] : null))
  return { CAD: lay(series.CAD), USD: lay(series.USD) }
}

/** Performance as the legacy charts read it, with the chosen benchmark; its live part restarts at 1 like the portfolio's. */
export const chartPerformance = (performance, series) => {
  if (!performance || !series) return performance
  const segment = performance.segment || []
  const out = { ...performance }
  ;['CAD', 'USD'].forEach((ccy) => {
    const values = series[ccy] || []
    let base = null
    const rebased = values.map((v, i) => {
      if (!isNum(v)) return null
      if (segment[i] === 'live') return isNum(base) ? v / base : null
      base = v
      return v
    })
    out[ccy] = { ...performance[ccy], benchmark: rebased }
  })
  return out
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
const month = (d) => {
  const m = /^(\d{4})-(\d{2})/.exec(d || '')
  return m ? `${MONTHS[Number(m[2]) - 1]} ${m[1]}` : ''
}
const pct = (v) => (isNum(v) ? `${v >= 0 ? '+' : ''}${(v * 100).toFixed(1)}%` : '—')
const pts = (v) => (isNum(v) ? `${v >= 0 ? '+' : ''}${(v * 100).toFixed(1)} pts` : '—')
const plainPct = (v) => (isNum(v) ? `${Math.abs(v * 100).toFixed(1)}%` : '—')
const held = (months) => (isNum(months) ? ` (${months} ${months === 1 ? 'month' : 'months'})` : '')

export const STORY_KINDS = {
  best_buys: 'Good buys',
  good_sells: 'Good sells',
  worst_buys: 'Mistakes: buys that hurt',
  early_sells: 'Mistakes: sold too early',
}

/** One story as price facts only: dates, months held, returns. No scores, ranks or reasons. */
export const storyLine = (kind, row) => {
  if (!row) return ''
  if (kind === 'best_buys' || kind === 'worst_buys') {
    const sold = row.sold ? `sold ${month(row.sold)}` : 'still held'
    return `Bought ${month(row.bought)}, ${sold}${held(row.months)}: ${pct(row.return)} in CAD, about ${pts(row.contrib)} for the portfolio.`
  }
  if (kind === 'good_sells' || kind === 'early_sells') {
    const months = isNum(row.months) ? ` after ${row.months} ${row.months === 1 ? 'month' : 'months'}` : ''
    const after = isNum(row.after_sale_6m) ? ` Over the next six months it moved ${pct(row.after_sale_6m)}.` : ''
    return `Sold ${month(row.sold)}${months}, ${isNum(row.return) && row.return < 0 ? 'down' : 'up'} ${plainPct(row.return)} while held.${after}`
  }
  return ''
}

/** Subscriber sections missing from a free response (for locked cards). */
export const lockedSections = (files, tier) => {
  if (tier !== 'free') return []
  const out = []
  if (!files?.['trades.json']) out.push('trades')
  if (!files?.['benchmarks.json']?.stats) out.push('statistics')
  return out
}

/** Top n and bottom n holdings by contribution, never the same row twice. */
export const contributors = (rows, n) => {
  const sorted = [...(rows || [])].filter((r) => isNum(r?.contrib)).sort((a, b) => b.contrib - a.contrib)
  const top = sorted.slice(0, n)
  const bottom = sorted.slice(top.length).slice(-n).reverse()
  return { top, bottom }
}

/** Country or sector weights, largest first: the response's totals when sent, else summed from the rows. */
export const weightTotals = (holdings, field) => {
  const sent = holdings?.[`${field}_totals`]
  let totals = sent
  if (!totals) {
    totals = {}
    ;(holdings?.rows || []).forEach((r) => {
      if (isNum(r.weight)) totals[r[field]] = (totals[r[field]] || 0) + r.weight
    })
  }
  return Object.entries(totals).sort((a, b) => b[1] - a[1])
}

/** ZZ is the placeholder for a country the data does not know. */
export const placeName = (code) => (!code || code === 'ZZ' ? 'Unknown' : code)

/** Backtest until the inception date, live from then on. */
export const phase = (entry) =>
  entry?.inception_date && entry.as_of && entry.as_of >= entry.inception_date ? 'live' : 'backtest'

/**
 * Where a figure's window sits. `start` is the window's first day: with no live record it is all
 * backtest; with one, a window that begins before the inception date still holds backtest days.
 */
export const windowKind = (entry, start) => {
  if (phase(entry) !== 'live') return 'backtest'
  return start && start >= entry.inception_date ? 'live' : 'mixed'
}

/** The label a figure carries: nothing for live days only, never silent about backtest days. */
export const kindLabel = (kind) => (kind === 'backtest' ? 'backtest' : kind === 'mixed' ? 'includes backtest' : '')

/** `n` days before an ISO date, as an ISO date. */
export const daysBefore = (iso, n) => new Date(new Date(iso).getTime() - n * 86400000).toISOString().slice(0, 10)

/** Labels for the three hero figures: the annual one spans the whole record, the last 12 months the final year. */
export const heroLabels = (entry, backtestStart) => ({
  annual: kindLabel(windowKind(entry, backtestStart)),
  lastYear: kindLabel(entry?.as_of ? windowKind(entry, daysBefore(entry.as_of, 365)) : 'backtest'),
})

/** The list card's labels: its annual figures come from the summary's backtest window, always labelled so. */
export const cardLabels = (entry) => ({
  live: phase(entry) === 'live',
  annual: 'backtest',
  lastYear: entry?.as_of ? kindLabel(windowKind(entry, daysBefore(entry.as_of, 365))) : 'backtest',
})

/**
 * The page's props from the API response: holdings_history.json is never read and trades.json is cut
 * to the rows the page shows, so the server-rendered page data stays small. Absent files stay absent
 * (a free response has no trades.json, which keeps its locked card).
 *
 * The daily series files (performance, benchmarks, attribution) are about 1.7 MB as sent by the API;
 * their numbers are rounded to 5 significant figures, finer than any chart or percentage the page
 * shows, which takes them to about 1.2 MB.
 */
export const RECENT_TRADES = 30
export const ROUNDED_FILES = ['performance.json', 'benchmarks.json', 'attribution.json']
export const SIGNIFICANT_FIGURES = 5
export const roundDeep = (value, figures = SIGNIFICANT_FIGURES) => {
  if (typeof value === 'number')
    return Number.isFinite(value) && !Number.isInteger(value) ? Number(value.toPrecision(figures)) : value
  if (Array.isArray(value)) return value.map((v) => roundDeep(v, figures))
  if (value && typeof value === 'object') {
    return Object.fromEntries(Object.entries(value).map(([k, v]) => [k, roundDeep(v, figures)]))
  }
  return value
}
export const trimPageData = (data) => {
  if (!data?.files) return data
  const files = { ...data.files }
  delete files['holdings_history.json']
  for (const name of ROUNDED_FILES) {
    if (files[name]) files[name] = roundDeep(files[name])
  }
  const trades = files['trades.json']
  if (trades?.rows) {
    files['trades.json'] = {
      ...trades,
      rows: trades.rows.filter((t) => t.action !== 'rebalance').slice(-RECENT_TRADES),
    }
  }
  return { ...data, files }
}

/** summary.json with its statistics replaced by the chosen benchmark's, when benchmarks.json has them. */
export const statsSummary = (summary, benchmarks, benchKey) => {
  const node = benchmarks?.stats?.[benchKey]
  if (!node || !summary) return summary
  const side = (which) =>
    Object.fromEntries(
      ['CAD', 'USD'].map((ccy) => [
        ccy,
        Object.fromEntries(['full', 'test', 'live'].map((seg) => [seg, node[ccy]?.[seg]?.[which] ?? null])),
      ]),
    )
  return {
    ...summary,
    stats: side('portfolio'),
    benchmark: { name: benchmarks.series?.[benchKey]?.name || summary.benchmark?.name, stats: side('benchmark') },
  }
}

/**
 * Under a year of live record, per-year figures and ratios from a few days mislead (one week can annualise
 * to +150%). The live column then keeps only the total return since inception and the worst fall.
 * `performance` is the chart view: each live part starts at 1 at inception.
 */
export const shortLiveStats = (summary, performance) => {
  if (!summary?.stats || !performance) return summary
  const { dates = [], segment = [] } = performance
  const liveDates = dates.filter((_, i) => segment[i] === 'live')
  if (!liveDates.length || yearsBetween(liveDates[0], liveDates[liveDates.length - 1]) >= 1) return summary
  const total = (values) => {
    const live = dates.map((_, i) => (segment[i] === 'live' ? values?.[i] : null)).filter(isNum)
    return live.length && live[0] !== 0 ? live[live.length - 1] / live[0] - 1 : null
  }
  const cut = (stats, side) =>
    Object.fromEntries(
      Object.entries(stats || {}).map(([ccy, block]) => [
        ccy,
        block?.live
          ? {
              ...block,
              live: { total_return: total(performance[ccy]?.[side]), max_drawdown: block.live.max_drawdown ?? null },
            }
          : block,
      ]),
    )
  return {
    ...summary,
    stats: cut(summary.stats, 'portfolio'),
    benchmark: summary.benchmark
      ? { ...summary.benchmark, stats: cut(summary.benchmark.stats, 'benchmark') }
      : summary.benchmark,
    liveShort: true,
  }
}

/**
 * One continuous benchmark line on the performance dates. The blend is the file's own benchmark column,
 * whose live part restarts at 1 like the portfolio's, so it is chained; a single ETF is continuous already.
 */
export const benchmarkLine = (key, performance, benchmarks, ccy) => {
  const flat = flatPerformance(performance)
  if (!flat) return []
  if (key === 'blend') {
    const values = performance?.[ccy]?.benchmark || []
    return chainedGrowth({ dates: flat.dates, segment: flat.segment, X: values }, 'X')
  }
  const series = benchmarks?.series?.[key]
  if (!series) return []
  return alignSeries(flat.dates, benchmarks.dates, series)[ccy] || []
}

/** {CAD, USD} continuous benchmark lines for the chosen key. */
export const benchmarkSeries = (key, performance, benchmarks) => ({
  CAD: benchmarkLine(key, performance, benchmarks, 'CAD'),
  USD: benchmarkLine(key, performance, benchmarks, 'USD'),
})

/**
 * Hero figures. The benchmark's annual growth covers the portfolio's own window (same first and last
 * priced day); with no benchmark value on the first day it is null and `benchmarkNote` says where it starts.
 */
export const heroFigures = (performance, benchSeries, currency, attribution, asOf) => {
  const none = { annual: null, benchmarkAnnual: null, lastYear: null, benchmarkNote: null }
  const flat = flatPerformance(performance)
  if (!flat) return none
  const line = chainedGrowth(flat, currency)
  const benchLine = benchSeries?.[currency] || []
  const first = line.findIndex(isNum)
  let last = -1
  line.forEach((v, i) => {
    if (isNum(v)) last = i
  })
  let benchmarkAnnual = null
  let benchmarkNote = null
  if (first >= 0 && benchLine.length) {
    if (isNum(benchLine[first]) && isNum(benchLine[last])) {
      benchmarkAnnual = annualGrowth(flat.dates.slice(first, last + 1), benchLine.slice(first, last + 1))
    } else {
      const start = benchLine.findIndex(isNum)
      benchmarkNote = start >= 0 ? `benchmark history starts ${flat.dates[start]}` : 'no benchmark history'
    }
  }
  const lastYear = horizonRows(attribution, flat, benchSeries, asOf, currency).find((r) => r.h === '1Y')
  return {
    annual: annualGrowth(flat.dates, line),
    benchmarkAnnual,
    lastYear: lastYear ? lastYear.portfolio : null,
    benchmarkNote,
  }
}

const cardPct = (v) => (isNum(v) ? `${(v * 100).toFixed(1)}%` : '—')

/** The three figures on a list card, formatted for one currency; "—" where the API sent null. */
export const cardFigures = (entry, currency) => {
  const h = entry?.headline?.[currency]
  return { annual: cardPct(h?.cagr), benchmark: cardPct(h?.benchmark_cagr), lastYear: cardPct(h?.one_year) }
}
