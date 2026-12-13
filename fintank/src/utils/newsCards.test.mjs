// Run: node --test src/utils/newsCards.test.mjs
import test from 'node:test'
import assert from 'node:assert/strict'

import { NEWS_CARD_LIMIT, TEASER_LENGTH, toNewsCards } from './newsCards.mjs'

const article = (i) => ({
  title: `Headline ${i}`,
  date: '2026-12-11 14:03:41',
  published_at: '2026-12-11T14:03:41',
  content: `<ul>\n<li>${'Long body text '.repeat(200)}</li></ul>`,
  tickers: 'NASDAQ:CELC',
  image: `https://images.example/${i}.jpg`,
  link: `https://news.example/${i}`,
  author: 'Someone',
  site: 'Financial Modeling Prep',
})

test('keeps at most 64 cards, in order', () => {
  const cards = toNewsCards(Array.from({ length: 300 }, (_, i) => article(i)))
  assert.equal(cards.length, NEWS_CARD_LIMIT)
  assert.equal(cards[0].title, 'Headline 0')
})

test('a card carries only what it shows, with a plain-text teaser', () => {
  const [card] = toNewsCards([article(1)])
  assert.deepEqual(Object.keys(card).sort(), ['content', 'image', 'link', 'published_at', 'site', 'title'])
  assert.ok(card.content.length <= TEASER_LENGTH)
  assert.equal(card.content.includes('<'), false)
  assert.ok(card.content.startsWith('Long body text'))
  assert.equal(card.published_at, '2026-12-11T14:03:41')
})

test('falls back to url and date, and tolerates junk input', () => {
  const [card] = toNewsCards([{ title: 'T', url: 'https://x.example', date: '2026-12-01 09:00:00' }])
  assert.equal(card.link, 'https://x.example')
  assert.equal(card.published_at, '2026-12-01 09:00:00')
  assert.equal(card.content, '')
  assert.deepEqual(toNewsCards(null), [])
})

test('the slim cards are a small fraction of the full feed', () => {
  const full = Array.from({ length: 300 }, (_, i) => article(i))
  assert.ok(JSON.stringify(toNewsCards(full)).length < JSON.stringify(full).length / 20)
})
