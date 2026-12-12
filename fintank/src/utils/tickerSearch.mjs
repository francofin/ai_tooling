// Ranks ticker-search suggestions so the company you mean comes first.
//
// 1. The exact ticker, then the same ticker on another exchange or share
//    class on a main US/Canadian exchange (TD.TO, BRK-B for "td", "brk").
// 2. Then by listing: main US/Canadian exchanges (common shares, then
//    preferreds, whose tickers carry "-P"), OTC, foreign.
// 3. Within a listing: ticker starts with the text; name starts with it; a
//    later word of the name starts with it; name contains it (4+ letters
//    only, so short text does not match the middle of unrelated words).
// 4. Then shorter names (the closer match), then the universe's own order.
//
// Rows carry `exchange` (/fund-finder/symbols/) or `exchange_short_name`
// (the Stock table); without either, the ticker suffix decides.

const MAIN_EXCHANGES = new Set([
  'NASDAQ',
  'NYSE',
  'AMEX',
  'NYSEARCA',
  'BATS',
  'CBOE',
  'TSX',
  'TSXV',
  'NEO',
  'CNQ',
  'CSE',
])
const HOME_SUFFIXES = new Set(['TO', 'V', 'NE', 'CN'])

const isHomeSuffix = (symbol) => {
  const dot = symbol.lastIndexOf('.')
  return dot === -1 || HOME_SUFFIXES.has(symbol.slice(dot + 1))
}

const listingTier = (item, symbol) => {
  const exchange = (item.exchange_short_name ?? item.exchange ?? '').toUpperCase()
  const home = exchange ? MAIN_EXCHANGES.has(exchange) : isHomeSuffix(symbol)
  if (home) return /-P/.test(symbol) ? 1 : 0
  return exchange === 'OTC' ? 2 : 3
}

const words = (text) =>
  (text ?? '')
    .toUpperCase()
    .replace(/[^A-Z0-9&]+/g, ' ')
    .trim()

const matchOf = (symbol, name, term, termWords) => {
  if (symbol === term) return 0
  if (symbol.split(/[.-]/)[0] === term) return 1
  if (symbol.startsWith(term)) return 2
  if (!termWords) return -1
  if (name.startsWith(termWords)) return 3
  if (` ${name}`.includes(` ${termWords}`)) return 4
  if (termWords.length >= 4 && name.includes(termWords)) return 5
  return -1
}

export const rankSuggestions = (universe, query, { exclude = [], limit = 8 } = {}) => {
  const term = (query ?? '').trim().toUpperCase()
  if (!term || !Array.isArray(universe)) return []
  const termWords = words(term)
  const skip = new Set(exclude)
  const hits = []
  universe.forEach((item, order) => {
    const symbol = (item?.symbol ?? '').toUpperCase()
    if (!symbol || skip.has(symbol)) return
    const name = words(item.name)
    const match = matchOf(symbol, name, term, termWords)
    if (match < 0) return
    const tier = listingTier(item, symbol)
    const exact = match === 0 || (match === 1 && tier === 0) ? 0 : 1
    hits.push({ item, exact, tier, match, length: name.length, order })
  })
  hits.sort(
    (a, b) => a.exact - b.exact || a.tier - b.tier || a.match - b.match || a.length - b.length || a.order - b.order,
  )
  return hits.slice(0, limit).map((hit) => hit.item)
}
