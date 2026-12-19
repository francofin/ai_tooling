import test from 'node:test'
import assert from 'node:assert/strict'
import { indexHref, tickerItems } from './marketTicker.mjs'

const quote = (symbol, price = 10, changesPercentage = 1) => ({ symbol, price, changesPercentage })

test('items follow the ticker order, not the feed order', () => {
  const items = tickerItems([quote('^VIX'), quote('^IXIC'), quote('^GSPTSE')])
  assert.deepEqual(
    items.map((i) => i.label),
    ['TSX', 'Nasdaq', 'VIX'],
  )
})

test('unlisted indexes and quotes without numbers are skipped', () => {
  assert.deepEqual(tickerItems([quote('^OVX'), quote('^DJI', null), quote('^FTSE', 10, NaN)]), [])
})

test('a missing feed gives no items', () => {
  assert.deepEqual(tickerItems(undefined), [])
  assert.deepEqual(tickerItems({ error: 'x' }), [])
})

test('links go to the index page when there is one, otherwise markets', () => {
  assert.equal(indexHref('^GSPTSE'), '/indexes/tsx')
  assert.equal(indexHref('^N225'), '/markets')
})
