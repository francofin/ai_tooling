// Run: node --test src/utils/seo.test.mjs
import test, { describe, it } from 'node:test'
import assert from 'node:assert/strict'

import {
  DEFAULT_TITLE,
  SITE_URL,
  absoluteUrl,
  articleJsonLd,
  breadcrumbJsonLd,
  clampDescription,
  isNoindexRoute,
  organizationJsonLd,
  pageTitle,
  serializeJsonLd,
  stripQuery,
  websiteJsonLd,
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

test('organization and website point at the canonical origin', () => {
  assert.equal(organizationJsonLd().url, `${SITE_URL}/`)
  assert.equal(organizationJsonLd().logo, `${SITE_URL}/apple-touch-icon.png`)
  assert.equal(websiteJsonLd()['@type'], 'WebSite')
})

test('breadcrumbs are numbered from 1 with absolute URLs', () => {
  const b = breadcrumbJsonLd([
    { name: 'Home', path: '/' },
    { name: 'Insights', path: '/research-posts' },
  ])
  assert.deepEqual(
    b.itemListElement.map((i) => [i.position, i.item]),
    [
      [1, `${SITE_URL}/`],
      [2, `${SITE_URL}/research-posts`],
    ],
  )
})

test('article leaves out what the post does not have', () => {
  const a = articleJsonLd({ title: 'T', path: '/research-posts/t' })
  assert.equal(a.headline, 'T')
  assert.equal(a.mainEntityOfPage, `${SITE_URL}/research-posts/t`)
  for (const k of ['image', 'datePublished', 'dateModified', 'description']) assert.equal(k in a, false, k)
  const b = articleJsonLd({ title: 'T', path: '/x', image: 'https://cdn.example/i.jpg', published: '2026-12-07' })
  assert.deepEqual(b.image, ['https://cdn.example/i.jpg'])
  assert.equal(b.datePublished, '2026-12-07')
})

test('JSON-LD cannot close its script tag', () => {
  const out = serializeJsonLd({ headline: '</script><script>alert(1)</script>' })
  assert.equal(out.includes('</script'), false)
  assert.deepEqual(JSON.parse(out), { headline: '</script><script>alert(1)</script>' })
})
