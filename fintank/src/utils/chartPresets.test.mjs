import { test } from 'node:test'
import assert from 'node:assert/strict'
import {
  PRESETS,
  DETAIL_PRESETS,
  presetRange,
  hasVolume,
  fitZoomAxes,
  sliceWindow,
  windowKey,
} from './chartPresets.mjs'

const L = [
  '2025-12-30',
  '2025-12-31',
  '2026-01-02',
  '2026-06-16',
  '2026-09-16',
  '2026-11-16',
  '2026-11-17',
  '2026-12-16',
  '2026-12-17',
]

test('presets are listed in button order', () => {
  assert.deepEqual(PRESETS, ['1M', '3M', '6M', 'YTD', '1Y', 'All'])
})

test('presets count back from the latest label', () => {
  assert.deepEqual(presetRange(L, '1M'), [6, 8]) // target 2026-11-17
  assert.deepEqual(presetRange(L, '3M'), [5, 8]) // target 2026-09-17 -> first on/after is 11-16
  assert.deepEqual(presetRange(L, '6M'), [4, 8]) // target 2026-06-17
  assert.deepEqual(presetRange(L, 'YTD'), [2, 8]) // first label in 2026
  assert.deepEqual(presetRange(L, '1Y'), [0, 8]) // target 2025-12-17, before the first label
  assert.deepEqual(presetRange(L, 'All'), [0, 8])
})

test('month-end clamps instead of rolling over', () => {
  // 1M back from 03-31 is 02-28, so the window starts at 03-01. Rolling over to
  // 03-03 instead would start it at 03-10 ([3, 4]).
  assert.deepEqual(presetRange(['2026-02-27', '2026-03-01', '2026-03-02', '2026-03-10', '2026-03-31'], '1M'), [1, 4])
})

test('a window always spans two points when it can', () => {
  assert.deepEqual(presetRange(['2026-01-01', '2026-12-17'], '1M'), [0, 1])
})

test('empty, single and unknown inputs', () => {
  assert.deepEqual(presetRange([], '1M'), [0, 0])
  assert.deepEqual(presetRange(['2026-12-17'], 'YTD'), [0, 0])
  assert.deepEqual(presetRange(L, 'nope'), [0, 8])
})

test('hasVolume is true only with a non-zero value', () => {
  assert.equal(hasVolume(undefined), false)
  assert.equal(hasVolume([]), false)
  assert.equal(hasVolume([0, 0, null]), false)
  assert.equal(hasVolume([0, 5]), true)
})

test('fitZoomAxes lets the price axis start near the data, not at 0', () => {
  const options = {
    responsive: true,
    scales: { y: { position: 'left', title: { text: 'Price' } }, yVolume: { position: 'right' } },
  }
  const fitted = fitZoomAxes(options, [])
  assert.equal(fitted.scales.y.beginAtZero, false)
  assert.equal(fitted.scales.y.grace, '5%')
  assert.equal(fitted.scales.y.position, 'left')
  assert.equal(options.scales.y.beginAtZero, undefined) // the card's options are not changed
  assert.equal(fitZoomAxes(null, [1]), null)
})

test('fitZoomAxes keeps volume bars in the bottom third of the window', () => {
  const options = { scales: { y: {}, yVolume: { position: 'right' } } }
  const fitted = fitZoomAxes(options, [2e9, 6e9, null, 4e9])
  assert.equal(fitted.scales.yVolume.max, 18e9) // 3 x the tallest visible bar
  assert.equal(fitted.scales.yVolume.position, 'right')
  assert.equal(options.scales.yVolume.max, undefined)
})

test('fitZoomAxes leaves volume alone when there is none to fit', () => {
  assert.equal(fitZoomAxes({ scales: { y: {} } }, [5]).scales.yVolume, undefined) // no volume axis
  assert.equal(fitZoomAxes({ scales: { y: {}, yVolume: {} } }, [0, null]).scales.yVolume.max, undefined)
})

test('detail presets add 5Y and 10Y', () => {
  assert.deepEqual(DETAIL_PRESETS, ['1M', '3M', '6M', 'YTD', '1Y', '5Y', '10Y', 'All'])
  const D = ['2014-01-02', '2016-12-19', '2016-12-20', '2021-12-17', '2021-12-20', '2026-12-17']
  assert.deepEqual(presetRange(D, '5Y'), [3, 5]) // target 2021-12-17
  assert.deepEqual(presetRange(D, '10Y'), [1, 5]) // target 2016-12-17 -> first on/after is 12-19
})

test('a preset longer than the history gives the full series', () => {
  assert.deepEqual(presetRange(['2025-06-02', '2026-12-17'], '10Y'), [0, 1])
})

test('sliceWindow slices, clamps and tolerates missing input', () => {
  assert.deepEqual(sliceWindow([1, 2, 3, 4], [1, 2]), [2, 3])
  assert.deepEqual(sliceWindow([1, 2, 3], null), [1, 2, 3])
  assert.deepEqual(sliceWindow([1, 2, 3], [1, 99]), [2, 3])
  assert.deepEqual(sliceWindow(undefined, [0, 1]), [])
})

test('windowKey tells apart two tickers with the same dates', () => {
  const dates = ['2000-01-03', '2026-12-17']
  assert.notEqual(windowKey('AAPL', dates), windowKey('MSFT', dates))
  assert.equal(windowKey('AAPL', dates), windowKey('AAPL', [...dates]))
  assert.notEqual(windowKey('AAPL', dates), windowKey('AAPL', ['2000-01-03', '2026-12-18']))
  assert.equal(typeof windowKey(undefined, undefined), 'string')
})
