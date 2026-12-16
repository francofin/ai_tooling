/**
 * The earnings call notes page: search, filters, order and the card photo.
 * A company card is one entry of GET /api/earnings-notes/:
 * { symbol, name, region: 'ca'|'us', sector, logo, quarter, report_date, lean, headline }.
 */

export const PAGE_SIZE = 48

// FMP sector names -> folders of public/images/earnings-cards (see scripts/earnings_card_photos.py).
export const SECTOR_FOLDERS = {
  Technology: 'technology',
  'Communication Services': 'communications',
  'Consumer Cyclical': 'consumer',
  'Consumer Defensive': 'consumer',
  Healthcare: 'health',
  'Financial Services': 'finance',
  Industrials: 'industrials',
  'Basic Materials': 'materials',
  Energy: 'energy',
  'Real Estate': 'realestate',
  Utilities: 'utilities',
}

// Used until the owner adds a folder of their own for these sectors.
const STAND_INS = { realestate: 'markets', utilities: 'energy' }
const DEFAULT_FOLDER = 'markets'

export const photoFolder = (sector, manifest) => {
  const folder = SECTOR_FOLDERS[sector]
  if (!folder) return DEFAULT_FOLDER
  if (manifest[folder]?.length) return folder
  return STAND_INS[folder] || DEFAULT_FOLDER
}

// Same number on the server and in every browser, so a company keeps its photo.
const hash = (text) => {
  let h = 7
  for (let i = 0; i < text.length; i += 1) h = (h * 31 + text.charCodeAt(i)) >>> 0
  return h
}

export const photoFor = (symbol, sector, manifest) => {
  const folder = photoFolder(sector, manifest)
  const files = manifest[folder] || []
  if (!files.length) return null
  return `/images/earnings-cards/${folder}/${files[hash(symbol) % files.length]}`
}

/** Ticker starts with the query, or the name contains it; plain text, never a pattern. */
export const filterCompanies = (companies, { query = '', listing = 'all', sector = 'all', lean = 'all' }) => {
  const q = query.trim().toLowerCase()
  return companies.filter(
    (c) =>
      (listing === 'all' || c.region === listing) &&
      (sector === 'all' || c.sector === sector) &&
      (lean === 'all' || c.lean === lean) &&
      (!q || c.symbol.toLowerCase().startsWith(q) || (c.name || '').toLowerCase().includes(q)),
  )
}

export const sortCompanies = (companies) =>
  [...companies].sort(
    (a, b) => (b.report_date || '').localeCompare(a.report_date || '') || a.symbol.localeCompare(b.symbol),
  )

export const sectorOptions = (companies) => [...new Set(companies.map((c) => c.sector).filter(Boolean))].sort()

export const findCompany = (companies, symbol) => {
  if (typeof symbol !== 'string' || !symbol) return null
  const wanted = symbol.toUpperCase()
  return companies.find((c) => c.symbol === wanted) || null
}

// The page-level disclosure next to the headlines (the pop-up carries the full one).
export const PAGE_DISCLAIMER =
  "Notes written by AI (Claude) from each company's earnings call transcript. One opinion, not investment advice, and may contain errors."

// getStaticProps on a failed fetch: during `next build` serve the fallback page (there is
// no other); on a background refresh throw instead, so Next keeps the last good page.
export const serveFallbackPage = (phase) => phase === 'phase-production-build'
