// Run: node --test src/utils/priceSeries.test.mjs
import test from 'node:test'
import assert from 'node:assert/strict'

import { CHART_SERIES_KEYS, roundSignificant, slimSeries } from './priceSeries.mjs'

test('rounds to 5 significant figures at any scale', () => {
  assert.equal(roundSignificant(351.13800000000003), 351.14)
  assert.equal(roundSignificant(0.21381319999999998), 0.21381)
  assert.equal(roundSignificant(-0.006006437521554497), -0.0060064)
  assert.equal(roundSignificant(345.87), 345.87)
  assert.equal(roundSignificant(0), 0)
})

test('non-numbers and NaN become null', () => {
  for (const v of [null, undefined, NaN, Infinity, '1.2']) assert.equal(roundSignificant(v), null)
})

test('keeps only the columns the charts read, in full length', () => {
  const series = { adjClose: [1.234567, 2], up_days: [0, 1], '120_day_ma': [1, 2], '30_day_returns': [0.0123456, null] }
  const slim = slimSeries(series)
  assert.deepEqual(Object.keys(slim).sort(), ['30_day_returns', 'adjClose'])
  assert.deepEqual(slim.adjClose, [1.2346, 2])
  assert.deepEqual(slim['30_day_returns'], [0.012346, null])
})

test('every chart column survives', () => {
  const series = Object.fromEntries(CHART_SERIES_KEYS.map((k) => [k, [1]]))
  assert.deepEqual(Object.keys(slimSeries(series)), CHART_SERIES_KEYS)
})

test('missing series stays missing', () => {
  assert.equal(slimSeries(null), null)
  assert.equal(slimSeries(undefined), null)
})
