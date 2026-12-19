/**
 * What the phone ticker shows, from the index quotes the desktop panel uses.
 * Curated and ordered: the feed arrives unsorted and mixes in total-return and
 * commodity-volatility indexes few people look for.
 */
const TICKER = [
  ['^GSPC', 'S&P 500'],
  ['^GSPTSE', 'TSX'],
  ['^IXIC', 'Nasdaq'],
  ['^DJI', 'Dow'],
  ['^RUT', 'Russell 2000'],
  ['TX60.TS', 'TSX 60'],
  ['^VIX', 'VIX'],
  ['^TNX', 'US 10Y'],
  ['DX-Y.NYB', 'US Dollar'],
  ['^FTSE', 'FTSE 100'],
  ['^N225', 'Nikkei 225'],
  ['^HSI', 'Hang Seng'],
]

// Indexes with a page of their own; the rest open the markets page.
const INDEX_PAGES = {
  '^GSPC': '/indexes/sp500',
  '^IXIC': '/indexes/nasdaq',
  '^RUT': '/indexes/r2000',
  '^GSPTSE': '/indexes/tsx',
}

export const indexHref = (symbol) => INDEX_PAGES[symbol] ?? '/markets'

/** Quotes in ticker order. Indexes missing from the feed, or without a price and change, are skipped. */
export const tickerItems = (quotes) => {
  const bySymbol = new Map((Array.isArray(quotes) ? quotes : []).map((q) => [q?.symbol, q]))
  return TICKER.flatMap(([symbol, label]) => {
    const quote = bySymbol.get(symbol)
    if (!Number.isFinite(quote?.price) || !Number.isFinite(quote?.changesPercentage)) return []
    return [{ symbol, label, price: quote.price, change: quote.changesPercentage, href: indexHref(symbol) }]
  })
}
