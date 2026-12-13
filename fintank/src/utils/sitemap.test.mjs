// Run: node --test src/utils/sitemap.test.mjs
import test from 'node:test'
import assert from 'node:assert/strict'

import { SITE_URL } from './seo.mjs'
import {
  STATIC_SITEMAP_PATHS,
  SITEMAP_UNIVERSE_SLUGS,
  buildSitemapEntries,
  renderRobotsTxt,
  renderSitemapXml,
  toLastmod,
} from './sitemap.mjs'

test('static pages, indexes and universes are always listed', () => {
  const paths = buildSitemapEntries({ indexSlugs: ['sp500', 'tsx'] }).map((e) => e.path)
  for (const p of STATIC_SITEMAP_PATHS) assert.ok(paths.includes(p), p)
  assert.ok(paths.includes('/indexes/sp500'))
  assert.ok(paths.includes('/universe/etfs'))
  assert.equal(paths.length, STATIC_SITEMAP_PATHS.length + 2 + SITEMAP_UNIVERSE_SLUGS.length)
})

test('stock, ETF, account and news pages are never listed', () => {
  const paths = buildSitemapEntries({ indexSlugs: ['sp500'] }).map((e) => e.path)
  for (const p of paths) {
    assert.ok(!/^\/(stock-data|etf-data|newsarticles|rankings|login|signup|profile|watchlist)/.test(p), p)
  }
  assert.ok(!paths.includes('/universe/allstocks'))
})

test('posts and portfolios carry their own dates; bad dates are dropped', () => {
  const entries = buildSitemapEntries({
    posts: [{ slug: 'ai_buildout', created_at: '2026-12-07' }, { slug: 'no_date' }, { title: 'no slug' }],
    portfolios: [{ portfolio_id: 'small_cap', as_of: 'not a date' }],
  })
  const by = Object.fromEntries(entries.map((e) => [e.path, e.lastmod]))
  assert.equal(by['/research-posts/ai_buildout'], '2026-12-07')
  assert.ok('/research-posts/no_date' in by)
  assert.equal(by['/research-posts/no_date'], undefined)
  assert.ok('/portfolios/small_cap' in by)
  assert.equal(by['/portfolios/small_cap'], undefined)
  assert.equal(entries.filter((e) => e.path.startsWith('/research-posts/')).length, 2)
})

test('duplicates are listed once', () => {
  const entries = buildSitemapEntries({ posts: [{ slug: 'a' }, { slug: 'a' }] })
  assert.equal(entries.filter((e) => e.path === '/research-posts/a').length, 1)
})

test('toLastmod accepts ISO dates only', () => {
  assert.equal(toLastmod('2026-12-07T10:00:00Z'), '2026-12-07T10:00:00Z')
  assert.equal(toLastmod('Dec 7'), undefined)
  assert.equal(toLastmod(''), undefined)
  assert.equal(toLastmod(null), undefined)
})

test('XML uses absolute URLs and escapes', () => {
  const xml = renderSitemapXml([{ path: '/a?b=1&c=2', lastmod: '2026-12-07' }, { path: '/' }])
  assert.ok(xml.startsWith('<?xml version="1.0" encoding="UTF-8"?>'))
  assert.ok(xml.includes(`<loc>${SITE_URL}/a?b=1&amp;c=2</loc><lastmod>2026-12-07</lastmod>`))
  assert.ok(xml.includes(`<url><loc>${SITE_URL}/</loc></url>`))
})

test('robots.txt points at the sitemap and keeps crawlers out of /api/', () => {
  const txt = renderRobotsTxt()
  assert.ok(txt.includes('User-agent: *'))
  assert.ok(txt.includes('Disallow: /api/'))
  assert.ok(txt.includes(`Sitemap: ${SITE_URL}/sitemap.xml`))
})
