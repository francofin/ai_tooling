export const MARKETS = [
  { value: 'us', label: 'US' },
  { value: 'tsx', label: 'TSX' },
]

export const SIZE_LABELS = {
  us: { large: 'Large caps (S&P 500)', small: 'Small caps (Russell 2000)' },
  tsx: { large: 'Large caps (TSX Composite)', small: 'Small caps (TSX SmallCap)' },
}

export const NO_REASON_COPY = "Moves only. We don't say why a stock moved."

const DASH = '—'

export const fmtPct = (x) => {
  if (x === null || x === undefined || Number.isNaN(Number(x))) return DASH
  const s = Number(x).toFixed(1)
  if (Number(s) === 0) return '0.0%'
  return `${Number(s) > 0 ? '+' : ''}${s}%`
}

export const fmtVolume = (n) => {
  if (n === null || n === undefined || Number.isNaN(Number(n))) return DASH
  const v = Number(n)
  if (v >= 1e9) return `${(v / 1e9).toFixed(1)}B`
  if (v >= 1e6) return `${(v / 1e6).toFixed(1)}M`
  if (v >= 1e3) return `${(v / 1e3).toFixed(1)}K`
  return String(Math.round(v))
}

// Dates are calendar days: format in UTC so the viewer's timezone cannot shift them.
const closeLabel = (isoDay) => {
  if (!isoDay) return DASH
  const d = new Date(`${isoDay}T00:00:00Z`)
  const parts = new Intl.DateTimeFormat('en-GB', {
    timeZone: 'UTC',
    weekday: 'short',
    day: 'numeric',
    month: 'short',
  }).formatToParts(d)
  const get = (t) => parts.find((p) => p.type === t).value
  return `Close, ${get('weekday')} ${get('day')} ${get('month')}`
}

const etTime = (iso) => {
  const parts = new Intl.DateTimeFormat('en-GB', {
    timeZone: 'America/New_York',
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
  }).formatToParts(new Date(iso))
  const get = (t) => parts.find((p) => p.type === t).value
  return `${get('hour')}:${get('minute')}`
}

// Accepts the today payload (session_date) or the day payload (date).
export const fmtSessionLabel = (payload) => {
  if (!payload) return DASH
  if (payload.is_open && payload.as_of) return `Updated ${etTime(payload.as_of)} ET`
  return closeLabel(payload.session_date ?? payload.date)
}
