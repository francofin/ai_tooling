import test from 'node:test'
import assert from 'node:assert/strict'
import { dateTicks } from './chartTicks.mjs'

const at = (width) => ({ chart: { width } })

test('a phone-width chart gets a few level dates', () => {
  const ticks = dateTicks(8)
  assert.equal(ticks.maxTicksLimit(at(360)), 4)
  assert.equal(ticks.maxRotation(at(360)), 0)
})

test('the narrowest charts drop to three dates so they do not collide', () => {
  assert.equal(dateTicks(8).maxTicksLimit(at(340)), 3)
})

test('a wide chart keeps its own limit and the Chart.js rotation', () => {
  const ticks = dateTicks(8)
  assert.equal(ticks.maxTicksLimit(at(500)), 8)
  assert.equal(ticks.maxRotation(at(900)), 50)
  assert.equal(dateTicks().maxTicksLimit(at(900)), 11)
})

test('an unknown width is treated as wide', () => {
  assert.equal(dateTicks(8).maxTicksLimit(undefined), 8)
})
