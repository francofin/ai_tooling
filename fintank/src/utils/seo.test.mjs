// Run: node --test src/utils/seo.test.mjs
import { describe, it } from 'node:test'
import assert from 'node:assert/strict'

import {
  DEFAULT_TITLE,
  SITE_URL,
  absoluteUrl,
  clampDescription,
  isNoindexRoute,
  pageTitle,
  stripQuery,
} from './seo.mjs'

describe('pageTitle', () => {
  it('suffixes the site name', () => {
    assert.equal(pageTitle('Fund Finder'), 'Fund Finder | Fintank')
  })
  it('falls back to the default title for empty, missing or bare-site titles', () => {
    assert.equal(pageTitle(undefined), DEFAULT_TITLE)
    assert.equal(pageTitle('  '), DEFAULT_TITLE)
    assert.equal(pageTitle('Fintank'), DEFAULT_TITLE)
  })
})

describe('stripQuery', () => {
  it('drops query strings, hashes and trailing slashes', () => {
    assert.equal(stripQuery('/stock-data/AAPL?tab=1#x'), '/stock-data/AAPL')
    assert.equal(stripQuery('/about/'), '/about')
  })
  it('keeps the root path', () => {
    assert.equal(stripQuery('/'), '/')
    assert.equal(stripQuery('/?utm_source=x'), '/')
    assert.equal(stripQuery(undefined), '/')
  })
})

describe('absoluteUrl', () => {
  it('prefixes the canonical origin', () => {
    assert.equal(SITE_URL, 'https://www.thefintank.com')
    assert.equal(absoluteUrl('/faq'), 'https://www.thefintank.com/faq')
    assert.equal(absoluteUrl('faq'), 'https://www.thefintank.com/faq')
  })
  it('leaves absolute URLs alone', () => {
    const banner = 'https://thetradingfloor.s3.amazonaws.com/journal/x/images/banner.png'
    assert.equal(absoluteUrl(banner), banner)
  })
})

describe('clampDescription', () => {
  it('keeps short text and collapses whitespace', () => {
    assert.equal(clampDescription('  a\n  b '), 'a b')
  })
  it('cuts long text on a word boundary within the limit', () => {
    const long = 'word '.repeat(60)
    const out = clampDescription(long)
    assert.ok(out.length <= 160, `length ${out.length}`)
    assert.ok(out.endsWith('word…'))
  })
})

describe('isNoindexRoute', () => {
  it('flags account, staff and third-party routes', () => {
    for (const route of [
      '/login',
      '/watchlist',
      '/rankings/[slug]',
      '/newsarticles/[slug]',
      '/portfolios/review/compare',
    ]) {
      assert.equal(isNoindexRoute(route), true, route)
    }
  })
  it('leaves public research pages indexable', () => {
    for (const route of ['/', '/stock-data/[ticker]', '/portfolios', '/portfolios/[pid]', '/research-posts/[slug]']) {
      assert.equal(isNoindexRoute(route), false, route)
    }
  })
})
