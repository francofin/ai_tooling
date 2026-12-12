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

// Company names arrive in capitals ("UNITED AIRLINES HOLDINGS INC"). Show them
// in title case, keeping tickers, acronyms and roman numerals in capitals.
const KEEP_UPPER = new Set([
  'ADR',
  'AG',
  'AB',
  'ASA',
  'BDC',
  'ETF',
  'LLC',
  'LP',
  'NA',
  'NV',
  'PLC',
  'REIT',
  'SA',
  'SE',
  'SPA',
  'UK',
  'US',
  'USA',
])
const SMALL_WORDS = new Set(['OF', 'AND', 'THE', 'DE', 'DU', 'LA', 'LE', 'DES', 'FOR', 'IN', 'ON'])
const ROMAN = /^(II|III|IV|VI|VII|VIII|IX|XI|XII)$/

const capPart = (part) => {
  if (/^MC[A-Z]{3,}/.test(part)) return `Mc${part[2]}${part.slice(3).toLowerCase()}`
  return part.charAt(0) + part.slice(1).toLowerCase()
}

const fmtWord = (word, index, symbol) => {
  const bare = word.replace(/[.,]/g, '')
  if (!/[A-Z]/.test(word)) return word
  // Short tickers that are also the name are acronyms (APA); longer ones are words (META).
  if ((bare === symbol && bare.length <= 3) || KEEP_UPPER.has(word) || KEEP_UPPER.has(bare)) return word
  if (word.includes('&') || ROMAN.test(bare)) return word
  if (bare.length === 1) return word
  if (!/[AEIOUY]/.test(bare)) return word
  if (index > 0 && SMALL_WORDS.has(word)) return word.toLowerCase()
  return word.split('-').map(capPart).join('-')
}

export const fmtName = (name, symbol) => {
  if (!name) return DASH
  if (/[a-z]/.test(name)) return name
  const sym = (symbol ?? '').toUpperCase()
  return name
    .split(/\s+/)
    .map((w, i) => fmtWord(w, i, sym))
    .join(' ')
}
