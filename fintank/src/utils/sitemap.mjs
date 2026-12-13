// robots.txt and sitemap.xml for the public site. Pure functions so they can be
// tested with `node --test`; the pages in src/pages/ fetch the data and call them.
import { SITE_URL, UNIVERSE_SEO_NAMES, absoluteUrl } from './seo.mjs'

// Public pages with fixed URLs. Account, sign-in and staff pages are left out
// (they are noindex), and so are stock and ETF pages: they stay indexable but
// are not listed until the FMP Data Display licence is signed.
export const STATIC_SITEMAP_PATHS = [
  '/',
  '/about',
  '/faq',
  '/markets',
  '/movers',
  '/capital-markets',
  '/factor-performance',
  '/fund-finder',
  '/backtest-portfolio',
  '/build-comparison',
  '/research-posts',
  '/portfolios',
]

export const SITEMAP_UNIVERSE_SLUGS = Object.keys(UNIVERSE_SEO_NAMES)

const xmlEscape = (s) =>
  String(s)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&apos;')

// "2026-12-07", "2026-12-07T10:00:00Z" -> kept; anything else -> undefined, so a
// bad date in a manifest drops <lastmod> instead of publishing a wrong one.
export const toLastmod = (value) => {
  if (typeof value !== 'string' || !value.trim()) return undefined
  const v = value.trim()
  if (!/^\d{4}-\d{2}-\d{2}/.test(v) || Number.isNaN(Date.parse(v))) return undefined
  return v
}

// indexSlugs: keys of data/index-meta.json. posts: [{ slug, created_at }] from
// /api/journals/. portfolios: [{ portfolio_id, as_of }] from /api/portfolios/.
export const buildSitemapEntries = ({ indexSlugs = [], posts = [], portfolios = [] } = {}) => {
  const entries = [
    ...STATIC_SITEMAP_PATHS.map((path) => ({ path })),
    ...indexSlugs.map((slug) => ({ path: `/indexes/${encodeURIComponent(slug)}` })),
    ...SITEMAP_UNIVERSE_SLUGS.map((slug) => ({ path: `/universe/${encodeURIComponent(slug)}` })),
    ...posts
      .filter((p) => p && p.slug)
      .map((p) => ({ path: `/research-posts/${encodeURIComponent(p.slug)}`, lastmod: toLastmod(p.created_at) })),
    ...portfolios
      .filter((p) => p && p.portfolio_id)
      .map((p) => ({ path: `/portfolios/${encodeURIComponent(p.portfolio_id)}`, lastmod: toLastmod(p.as_of) })),
  ]
  const seen = new Set()
  return entries.filter((e) => (seen.has(e.path) ? false : seen.add(e.path)))
}

export const renderSitemapXml = (entries) => {
  const urls = entries
    .map(({ path, lastmod }) => {
      const loc = `<loc>${xmlEscape(absoluteUrl(path))}</loc>`
      return `  <url>${loc}${lastmod ? `<lastmod>${xmlEscape(lastmod)}</lastmod>` : ''}</url>`
    })
    .join('\n')
  return `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${urls}\n</urlset>\n`
}

// /api/ here is Next's own route handlers (auth, billing, proxies), not pages.
export const renderRobotsTxt = () => `User-agent: *\nDisallow: /api/\n\nSitemap: ${SITE_URL}/sitemap.xml\n`
