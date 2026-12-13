// Site-wide search and link-preview settings, shared by the <Seo> component,
// the sitemap and robots.txt. Every description here must stay true of the
// site today: no figures that are not on the page itself.

export const SITE_NAME = 'Fintank'

// Canonical origin. Production is the only host that should ever be indexed,
// so canonical and og:url point here even on a local or preview build.
export const SITE_URL = (process.env.NEXT_PUBLIC_SITE_URL || 'https://www.thefintank.com').replace(/\/+$/, '')

export const DEFAULT_TITLE = 'Fintank | Stock and market research for US and Canadian investors'

export const DEFAULT_DESCRIPTION =
  'Stock and market research for US and Canadian investors: index dashboards, stock and ETF screeners, factor research, Fund Finder and model portfolios.'

export const DEFAULT_OG_IMAGE = '/images/homepageImages/fintank-og.png'

// Pages that should never appear in search: account and sign-in flows, pages
// built only from the visitor's own browser state, staff review pages, and
// third-party news. Matched against router.pathname (the route, not the URL).
export const NOINDEX_ROUTES = [
  '/404',
  '/login',
  '/signup',
  '/completesignup',
  '/profile',
  '/personal-info',
  '/security',
  '/user-account',
  '/watchlist',
  '/subscription',
  '/create-alerts',
  '/rankings/[slug]',
  '/newsarticles/[slug]',
]
export const NOINDEX_ROUTE_PREFIXES = ['/portfolios/review']

export const isNoindexRoute = (pathname = '') =>
  NOINDEX_ROUTES.includes(pathname) || NOINDEX_ROUTE_PREFIXES.some((prefix) => pathname.startsWith(prefix))

export const absoluteUrl = (pathOrUrl = '/') => {
  if (/^https?:\/\//i.test(pathOrUrl)) return pathOrUrl
  const path = pathOrUrl.startsWith('/') ? pathOrUrl : `/${pathOrUrl}`
  return `${SITE_URL}${path}`
}

// "/stock-data/AAPL?tab=x#y" -> "/stock-data/AAPL"; "/" stays "/".
export const stripQuery = (asPath = '/') => {
  const path = asPath.split(/[?#]/)[0] || '/'
  return path.length > 1 ? path.replace(/\/+$/, '') : path
}

export const pageTitle = (title) => {
  const clean = typeof title === 'string' ? title.trim() : ''
  if (!clean || clean === SITE_NAME) return DEFAULT_TITLE
  return `${clean} | ${SITE_NAME}`
}

// Meta descriptions are cut at ~155-160 characters in results; trim on a word.
export const clampDescription = (text, max = 160) => {
  const clean = String(text || '')
    .replace(/\s+/g, ' ')
    .trim()
  if (clean.length <= max) return clean
  const cut = clean.slice(0, max - 1)
  const lastSpace = cut.lastIndexOf(' ')
  return `${(lastSpace > 80 ? cut.slice(0, lastSpace) : cut).replace(/[\s,;:.]+$/, '')}…`
}

// Display names for the screened universes, for titles and descriptions.
// Keep in step with EQUITY_SCREEN_SLUGS in pages/universe/[slug].js plus 'etfs'.
export const UNIVERSE_SEO_NAMES = {
  sp500: 'S&P 500',
  nasdaq: 'Nasdaq',
  tsx: 'S&P/TSX Composite',
  tsx_small_cap: 'S&P/TSX SmallCap',
  r2000: 'Russell 2000',
  rmicro: 'Russell Microcap',
  msci_eafe: 'MSCI EAFE',
  msci_sm: 'MSCI EAFE Small Cap',
  etfs: 'ETF',
}

// ---------------------------------------------------------------------------
// Structured data (JSON-LD). Only facts the page itself shows: names, URLs,
// dates and images. No ratings, prices or figures.

export const SITE_LOGO = '/apple-touch-icon.png' // 180x180, square

export const organizationJsonLd = () => ({
  '@context': 'https://schema.org',
  '@type': 'Organization',
  name: SITE_NAME,
  url: `${SITE_URL}/`,
  logo: absoluteUrl(SITE_LOGO),
})

export const websiteJsonLd = () => ({
  '@context': 'https://schema.org',
  '@type': 'WebSite',
  name: SITE_NAME,
  url: `${SITE_URL}/`,
  description: DEFAULT_DESCRIPTION,
})

// items: [{ name, path }], first to last; the last is the current page.
export const breadcrumbJsonLd = (items) => ({
  '@context': 'https://schema.org',
  '@type': 'BreadcrumbList',
  itemListElement: items.map((item, i) => ({
    '@type': 'ListItem',
    position: i + 1,
    name: item.name,
    item: absoluteUrl(item.path),
  })),
})

// A research post. Published by Fintank itself, so author and publisher are
// the organisation; dates and image are left out when the article lacks them.
export const articleJsonLd = ({ title, description, path, image, published, modified }) => {
  const org = { '@type': 'Organization', name: SITE_NAME, url: `${SITE_URL}/` }
  const data = {
    '@context': 'https://schema.org',
    '@type': 'Article',
    headline: String(title || '').slice(0, 110),
    mainEntityOfPage: absoluteUrl(path),
    author: org,
    publisher: { ...org, logo: { '@type': 'ImageObject', url: absoluteUrl(SITE_LOGO) } },
  }
  if (description) data.description = clampDescription(description)
  if (image) data.image = [absoluteUrl(image)]
  if (published) data.datePublished = published
  if (modified) data.dateModified = modified
  return data
}

// JSON for a <script type="application/ld+json">: "<" is escaped so text in
// the data can never close the script tag.
export const serializeJsonLd = (data) => JSON.stringify(data).replace(/</g, '\\u003c')
