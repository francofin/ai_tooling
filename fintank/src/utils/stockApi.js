import axios from 'axios';

const API_URL = process.env.NEXT_PUBLIC_FINTANK_API_URL || 'http://localhost:8000/api';

export class StockApiError extends Error {
  constructor(message, { status, resource }) {
    super(message);
    this.name = 'StockApiError';
    this.status = status;
    this.resource = resource;
  }

  get isNotFound() {
    return this.status === 404;
  }
}

const request = async (path, resource) => {
  try {
    const res = await axios.get(`${API_URL}${path}`);
    return res.data;
  } catch (error) {
    const status = error.response?.status ?? null;
    const detail = error.response?.data?.detail || error.message;
    throw new StockApiError(`${resource} request failed: ${detail}`, { status, resource });
  }
};

export const fetchProfile = (symbol) =>
  request(`/stock-profile/${encodeURIComponent(symbol)}/`, 'profile');

// ETFs are absent from the long_profiles parquet that /stock-profile/ reads, so
// they resolve against the company-profiles blob instead. Same 404-on-unknown
// contract, different field set: no ceo/employees, but currency, ipo_date,
// last_dividend and last_range are populated.
export const fetchEtfProfile = (symbol) =>
  request(`/company-profiles/${encodeURIComponent(symbol)}/`, 'etf profile');

export const fetchPrices = (symbol) =>
  request(`/stock-prices/${encodeURIComponent(symbol)}/`, 'prices');

// Delayed quote, cached per symbol server-side (15 min while the market is
// open, until the next open when closed), so polling it costs no extra FMP
// calls. 404 unknown symbol, 502 provider down. `stale_cache: true` means the
// provider failed and the backend served its last good copy.
export const fetchQuote = (symbol) =>
  request(`/stock-quote/${encodeURIComponent(symbol)}/`, 'quote');

// Analyst estimates, ratings and price target. 404 no coverage, 502 provider
// down. Quarterly estimates are a separate call so the page only pays for them
// when the user asks.
export const fetchAnalystView = (symbol) =>
  request(`/analyst-view/${encodeURIComponent(symbol)}/`, 'analyst view');

export const fetchAnalystQuarterly = (symbol) =>
  request(`/analyst-view/${encodeURIComponent(symbol)}/quarterly/`, 'analyst quarterly');

// AI earnings notes. 404 means no note (or withdrawn). `quarter` is "2026-Q3".
export const fetchEarningsNotes = (symbol) =>
  request(`/earnings-notes/${encodeURIComponent(symbol)}/`, 'earnings notes');

export const fetchEarningsNote = (symbol, quarter) =>
  request(`/earnings-notes/${encodeURIComponent(symbol)}/${encodeURIComponent(quarter)}/`, 'earnings note');

// Covered companies reporting in the week starting `weekISO` (a Monday).
export const fetchEarningsCalendar = (weekISO) =>
  request(`/earnings-calendar/?week=${encodeURIComponent(weekISO)}`, 'earnings calendar');

// Funds live on their own route: /stock-data/ reads the equity-only
// long_profiles parquet and 404s for every ETF. stock-data/[ticker].js catches
// that and redirects, so this is purely an optimisation -- callers holding a
// record from all-stock-names (which carries is_etf) can route straight there
// and skip the extra round trip. Unknown is_etf falls through to /stock-data/,
// which still resolves funds correctly.
export const tickerHref = (symbol, isEtf) =>
  `/${isEtf ? 'etf-data' : 'stock-data'}/${encodeURIComponent(String(symbol ?? '').trim())}`;

// Universe is resolved server-side, so callers only need the symbol.
export const fetchStatements = (symbol, statementType) =>
  request(`/financial-statements/${encodeURIComponent(symbol)}/${statementType}/`, 'statements');

export const fetchSectorNews = (category) =>
  request(`/get_articles/${encodeURIComponent(category)}/`, 'news');

export const STATEMENT_TYPES = [
  { key: 'income_statements', label: 'Income Statement' },
  { key: 'balance_sheet_statements', label: 'Balance Sheet' },
  { key: 'cash_flow_statements', label: 'Cash Flow' },
];

// The news feed is keyed by topic, not ticker, so a stock's sector picks the
// closest available category. Categories come from GetNewsArticles.file_names.
const SECTOR_NEWS_CATEGORIES = {
  'Technology': 'tech',
  'Healthcare': 'pharmaceuticals',
  'Financial Services': 'financials',
  'Energy': 'energy',
  'Basic Materials': 'basic_materials',
  'Industrials': 'industrials',
  'Utilities': 'utilities',
  'Real Estate': 'real_estate',
  'Communication Services': 'communications',
  'Consumer Cyclical': 'consumer_trends',
  'Consumer Defensive': 'consumer_trends',
};

export const sectorNewsCategory = (sector) => SECTOR_NEWS_CATEGORIES[sector] || 'stock';

// Fund finder. `query` is the object from toQuery() (listed, include, exclude as strings).
export const fetchFundFinder = (query) =>
  request(`/fund-finder/?${new URLSearchParams(query).toString()}`, 'fund finder');

// Every symbol the fund finder can resolve, with its name: { symbols: [{ symbol, name }] }.
export const fetchFundSymbols = () => request('/fund-finder/symbols/', 'fund symbols');

export const fetchFundsHolding = (symbol, listed) =>
  request(
    `/funds-holding/${encodeURIComponent(symbol)}/?${new URLSearchParams(listed ? { listed } : {}).toString()}`,
    'funds holding',
  );

// Market movers. `market` is "us" | "tsx"; `date` is YYYY-MM-DD (omit for the latest session).
export const fetchMoversToday = (market) =>
  request(`/movers/today/?${new URLSearchParams({ market }).toString()}`, 'movers today');

export const fetchMoversDay = (date, market) =>
  request(
    `/movers/day/?${new URLSearchParams({ market, ...(date ? { date } : {}) }).toString()}`,
    'movers day',
  );

export const fetchStockBiggestDays = (symbol) =>
  request(`/movers/stock/${encodeURIComponent(symbol)}/`, 'biggest days');
