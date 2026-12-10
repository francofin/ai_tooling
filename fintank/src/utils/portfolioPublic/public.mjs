// Pure display maths for the public portfolio page.
export const HORIZONS = ['YTD', '1Y', '2Y', '3Y', '5Y', 'SI']
export const ANNUALIZED = new Set(['2Y', '3Y', '5Y', 'SI'])
export const WINDOWS = [['Quarter', 63], ['1 year', 252], ['3 years', 756], ['5 years', 1260]]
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
  chained.forEach((v, i) => { if (isNum(v)) idx.push(i) })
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
      h, portfolio, benchmark,
      difference: portfolio === null || benchmark === null ? null : portfolio - benchmark,
      mixed: row.segment === 'mixed',
    })
  })
  return rows
}
