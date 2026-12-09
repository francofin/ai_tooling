// Run: node --test src/utils/portfolioReview/review.test.mjs
import { describe, it } from 'node:test'
import assert from 'node:assert/strict'

import {
  gridParams,
  gridMetrics,
  pivotGrid,
  heatColor,
  finiteRange,
  drawdownSeries,
  yearlyRows,
  holdingsOverlap,
  parseCompareQuery,
  researchParts,
} from './review.mjs'

const grid = [
  { param_a: 1, param_b: 10, param_c: 5, metric_x: 0.1, metric_y: 'inf' },
  { param_a: 2, param_b: 10, param_c: 5, metric_x: 0.2, metric_y: 'inf' },
  { param_a: 1, param_b: 20, param_c: 5, metric_x: 0.3, metric_y: 'inf' },
  { param_a: 2, param_b: 20, param_c: 5, metric_x: 'inf', metric_y: 'inf' },
  { param_a: 1, param_b: 10, param_c: 6, metric_x: 0.9, metric_y: 'inf' },
]
const research = { chosen: { param_a: 1, param_b: 10, param_c: 5 }, grid }

describe('gridParams / gridMetrics', () => {
  it('params are the keys of chosen', () => {
    assert.deepEqual(gridParams(research), ['param_a', 'param_b', 'param_c'])
    assert.deepEqual(gridParams({}), [])
    assert.deepEqual(gridParams(null), [])
  })
  it('metrics are numeric non-param keys; never-numeric keys excluded', () => {
    assert.deepEqual(gridMetrics(research), ['metric_x'])
    assert.deepEqual(gridMetrics({ chosen: {}, grid: [] }), [])
    assert.deepEqual(gridMetrics({}), [])
  })
})

describe('pivotGrid', () => {
  it('filters on fixed params and sorts axes ascending', () => {
    const p = pivotGrid(grid, 'param_b', 'param_a', 'metric_x', { param_c: 5 })
    assert.deepEqual(p.x, [10, 20])
    assert.deepEqual(p.y, [1, 2])
    assert.deepEqual(p.values, [[0.1, 0.3], [0.2, null]])
  })
  it('other fixed value selects other rows', () => {
    const p = pivotGrid(grid, 'param_b', 'param_a', 'metric_x', { param_c: 6 })
    assert.deepEqual(p.x, [10])
    assert.deepEqual(p.values, [[0.9]])
  })
  it('missing cell is null; empty grid is empty', () => {
    const p = pivotGrid(grid.slice(0, 2), 'param_b', 'param_a', 'metric_x', { param_c: 5 })
    assert.deepEqual(p.values, [[0.1], [0.2]])
    assert.deepEqual(pivotGrid([], 'param_b', 'param_a', 'metric_x', {}), { x: [], y: [], values: [] })
    const q = pivotGrid([grid[0], grid[3]], 'param_b', 'param_a', 'metric_x', {})
    assert.deepEqual(q.values, [[0.1, null], [null, null]])
  })
})

describe('finiteRange', () => {
  it('ignores nulls and strings', () => {
    assert.deepEqual(finiteRange([[1, null], ['inf', -3], [2, undefined]]), { min: -3, max: 2 })
  })
  it('returns nulls when nothing finite', () => {
    assert.deepEqual(finiteRange([[null]]), { min: null, max: null })
    assert.deepEqual(finiteRange([]), { min: null, max: null })
  })
})

describe('heatColor', () => {
  it('null is grey', () => {
    assert.equal(heatColor(null, 0, 1, false), '#e9ecef')
    assert.equal(heatColor(undefined, 0, 1, true), '#e9ecef')
    assert.equal(heatColor('inf', 0, 1, false), '#e9ecef')
  })
  it('sequential differs low vs high and returns rgb', () => {
    const lo = heatColor(0, 0, 1, false)
    const hi = heatColor(1, 0, 1, false)
    assert.match(lo, /^rgb\(/)
    assert.notEqual(lo, hi)
  })
  it('min == max does not produce NaN', () => {
    assert.doesNotMatch(heatColor(5, 5, 5, false), /NaN/)
    assert.doesNotMatch(heatColor(0, 0, 0, true), /NaN/)
    assert.doesNotMatch(heatColor(1, null, null, false), /NaN/)
  })
  it('diverging: zero white, negative red-ish, positive green-ish', () => {
    assert.equal(heatColor(0, -2, 4, true), 'rgb(255, 255, 255)')
    const parse = (s) => s.match(/\d+/g).map(Number)
    const [nr, ng, nb] = parse(heatColor(-2, -2, 4, true))
    const [pr, pg, pb] = parse(heatColor(4, -2, 4, true))
    assert.ok(nr > ng && nr > nb)
    assert.ok(pg > pr && pg > pb)
  })
  it('diverging scales by max abs', () => {
    // same value, larger max |range| -> paler
    const parse = (c) => c.match(/\d+/g).map(Number)
    assert.ok(parse(heatColor(2, -2, 2, true))[0] < parse(heatColor(2, -8, 2, true))[0])
  })
})

describe('drawdownSeries', () => {
  it('value over running max minus one', () => {
    assert.deepEqual(drawdownSeries([1, 2, 1, 3]), [0, 0, -0.5, 0])
  })
  it('non-numbers become null and do not reset the max', () => {
    assert.deepEqual(drawdownSeries([1, null, 0.5, 'x']), [0, null, -0.5, null])
  })
  it('empty', () => assert.deepEqual(drawdownSeries([]), []))
})

describe('yearlyRows', () => {
  it('sorts years and nulls missing', () => {
    const r = yearlyRows({ name_1: { 2021: 1, 2020: 2 }, name_2: { 2021: 3 } })
    assert.deepEqual(r.years, ['2020', '2021'])
    assert.deepEqual(r.rows, [
      { year: '2020', name_1: 2, name_2: null },
      { year: '2021', name_1: 1, name_2: 3 },
    ])
  })
  it('empty or missing input', () => {
    assert.deepEqual(yearlyRows({}), { years: [], rows: [] })
    assert.deepEqual(yearlyRows(null), { years: [], rows: [] })
  })
})

describe('holdingsOverlap', () => {
  it('splits both / only', () => {
    const a = [{ symbol: 'AA' }, { symbol: 'BB' }]
    const b = [{ symbol: 'BB' }, { symbol: 'CC' }]
    assert.deepEqual(holdingsOverlap(a, b), { both: ['BB'], onlyA: ['AA'], onlyB: ['CC'] })
  })
  it('custom key, missing lists', () => {
    assert.deepEqual(holdingsOverlap([{ id: 1 }], [{ id: 1 }], 'id'), { both: [1], onlyA: [], onlyB: [] })
    assert.deepEqual(holdingsOverlap(null, undefined), { both: [], onlyA: [], onlyB: [] })
  })
})

describe('parseCompareQuery', () => {
  it('accepts a string or an array', () => {
    assert.deepEqual(parseCompareQuery({ b: 'group_1/20261207-1744' }), [{ pid: 'group_1', buildId: '20261207-1744' }])
    assert.equal(parseCompareQuery({ b: ['group_1/20261207-1744', 'group_2/20261207-1745'] }).length, 2)
  })
  it('drops invalid, dedupes, caps at four', () => {
    const out = parseCompareQuery({
      b: [
        'group_1/20261207-1744',
        'group_1/20261207-1744',
        '../x/20261207-1744',
        'Bad/20261207-1744',
        'group_1/2026',
        'nobuild',
        'g1/20261207-0001',
        'g2/20261207-0002',
        'g3/20261207-0003',
        'g4/20261207-0004',
      ],
    })
    assert.deepEqual(out.map((e) => e.pid), ['group_1', 'g1', 'g2', 'g3'])
  })
  it('no query', () => {
    assert.deepEqual(parseCompareQuery({}), [])
    assert.deepEqual(parseCompareQuery(undefined), [])
  })
})

describe('researchParts', () => {
  it('older build without trading or net_vs_gross', () => {
    assert.deepEqual(researchParts(research), { grid: true, trading: false, netVsGross: false, cash: false })
  })
  it('full build', () => {
    const r = {
      ...research,
      trading: { annual_mean_cash: { total: { 2020: 0.1 } } },
      net_vs_gross: { CAD: { full: {} } },
    }
    assert.deepEqual(researchParts(r), { grid: true, trading: true, netVsGross: true, cash: true })
  })
  it('empty or null', () => {
    assert.deepEqual(researchParts(null), { grid: false, trading: false, netVsGross: false, cash: false })
    assert.deepEqual(researchParts({ grid: [], trading: {} }), { grid: false, trading: true, netVsGross: false, cash: false })
  })
})
