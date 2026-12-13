// The daily price series as the stock and ETF pages send it to the browser.
// The backend returns 20 columns since 1999 (~1.7 MB of page data per page);
// the charts read 13 of them, and 5 significant figures is finer than a chart
// can show. History is kept in full (owner decision 2026-12-13).

// Read by StockDetail/PriceChart.js (price and moving averages) and
// StockDetail/MomentumCharts.js (returns, volatility, return-to-risk,
// up/down days). Add a key here when a chart starts reading a new one.
export const CHART_SERIES_KEYS = [
  'adjClose',
  '10_day_ma',
  '20_day_ma',
  '50_day_ma',
  '200_day_ma',
  '30_day_returns',
  '30_day_volatility',
  '30_day_return_to_risk',
  'up_down_days_30',
  '60_day_returns',
  '60_day_volatility',
  '60_day_return_to_risk',
  'up_down_days_60',
]

export const SIGNIFICANT_FIGURES = 5

export const roundSignificant = (value, figures = SIGNIFICANT_FIGURES) => {
  if (typeof value !== 'number' || !Number.isFinite(value)) return null
  if (value === 0) return 0
  return Number(value.toPrecision(figures))
}

// series: { column: [values...] } aligned with the page's dates. Columns the
// backend did not send stay absent, so the charts' own missing-data handling
// still applies.
export const slimSeries = (series) => {
  if (!series || typeof series !== 'object') return null
  const out = {}
  for (const key of CHART_SERIES_KEYS) {
    if (Array.isArray(series[key])) out[key] = series[key].map((v) => roundSignificant(v))
  }
  return out
}
