// Run: node --test src/utils/indexDetail/barClick.test.mjs
import { describe, it } from 'node:test'
import assert from 'node:assert/strict'

import { barRowAt, clickableBarOptions } from './barClick.mjs'

// A horizontal bar chart with 3 rows, each 20px tall, plotted between x 60 and 300.
const fakeChart = () => ({
  chartArea: { top: 0, bottom: 60, left: 60, right: 300 },
  scales: { y: { getValueForPixel: (py) => (py - 10) / 20 } },
  data: { labels: ['AAA', 'BBB', 'CCC'] },
  canvas: { style: {} },
})

describe('barRowAt', () => {
  it('finds the row under the pointer, on the bar or on its axis label', () => {
    assert.equal(barRowAt(fakeChart(), { x: 150, y: 12 }), 0)
    assert.equal(barRowAt(fakeChart(), { x: 150, y: 49 }), 2)
    assert.equal(barRowAt(fakeChart(), { x: 20, y: 31 }), 1)
  })
  it('returns -1 above, below or to the right of the plot', () => {
    assert.equal(barRowAt(fakeChart(), { x: 150, y: -5 }), -1)
    assert.equal(barRowAt(fakeChart(), { x: 150, y: 75 }), -1)
    assert.equal(barRowAt(fakeChart(), { x: 320, y: 30 }), -1)
  })
  it('returns -1 when the chart or event is not ready', () => {
    assert.equal(barRowAt(null, { x: 1, y: 1 }), -1)
    assert.equal(barRowAt(fakeChart(), null), -1)
  })
})

describe('clickableBarOptions', () => {
  it('keeps the base options and passes the clicked label on', () => {
    const base = { indexAxis: 'y', plugins: { legend: { position: 'bottom' } } }
    const clicked = []
    const options = clickableBarOptions(base, (label) => clicked.push(label))
    assert.equal(options.indexAxis, 'y')
    assert.deepEqual(options.plugins, base.plugins)
    const chart = fakeChart()
    options.onClick({ x: 150, y: 30 }, [], chart)
    options.onClick({ x: 150, y: 90 }, [], chart)
    assert.deepEqual(clicked, ['BBB'])
  })
  it('shows a pointer only over a row', () => {
    const options = clickableBarOptions({}, () => {})
    const chart = fakeChart()
    options.onHover({ x: 150, y: 30 }, [], chart)
    assert.equal(chart.canvas.style.cursor, 'pointer')
    options.onHover({ x: 150, y: 90 }, [], chart)
    assert.equal(chart.canvas.style.cursor, 'default')
  })
})
