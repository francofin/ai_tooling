import { describe, it } from 'node:test'
import assert from 'node:assert/strict'
import {
  HORIZONS, ANNUALIZED, WINDOWS, yearsBetween, annualizeIfLong, growthSince,
  annualGrowth, chainedGrowth, rolling, withBenchmark, horizonRows,
} from './public.mjs'

const close = (a, b, eps = 1e-9) => assert.ok(Math.abs(a - b) < eps, `${a} !~ ${b}`)

describe('constants', () => {
  it('exports horizons, annualized set, windows', () => {
    assert.deepEqual(HORIZONS, ['YTD', '1Y', '2Y', '3Y', '5Y', 'SI'])
    assert.ok(ANNUALIZED.has('2Y') && !ANNUALIZED.has('1Y'))
    assert.deepEqual(WINDOWS[0], ['Quarter', 63])
  })
})

describe('annualizeIfLong', () => {
  it('annualizes 2Y and longer only', () => {
    assert.equal(annualizeIfLong(0.21, '1Y', '2025-12-04', '2026-12-04'), 0.21)
    assert.ok(Math.abs(annualizeIfLong(0.21, '2Y', '2024-12-04', '2026-12-04') - 0.1) < 1e-3)
    assert.equal(annualizeIfLong(null, '2Y', '2024-12-04', '2026-12-04'), null)
  })
  it('yearsBetween is calendar years', () => {
    close(yearsBetween('2025-01-01', '2026-01-01'), 365 / 365.25)
  })
})

describe('growthSince', () => {
  it('handles leading nulls', () => {
    assert.equal(growthSince(['a', 'b', 'c'], [null, null, 2], 'a'), null)
  })
  it('uses the last date at or before start', () => {
    close(growthSince(['2020-01-01', '2020-01-03', '2020-01-05'], [1, 2, 3], '2020-01-04'), 0.5)
  })
  it('is null when start precedes all dates', () => {
    assert.equal(growthSince(['2020-01-02'], [1], '2020-01-01'), null)
  })
})

describe('annualGrowth', () => {
  it('is null without a priced value', () => {
    assert.equal(annualGrowth(['a', 'b'], [null, null]), null)
  })
  it('two-year doubling approx 41%', () => {
    close(annualGrowth(['2020-01-01', '2022-01-01'], [1, 2]), 2 ** (1 / (731 / 365.25)) - 1)
  })
})

describe('chainedGrowth', () => {
  it('chains live onto the last backtest value', () => {
    const perf = { dates: ['d1', 'd2', 'd3', 'd4'], segment: ['backtest', 'backtest', 'live', 'live'], CAD: [1, 2, 1, 1.5], USD: [1, 3, 1, 2] }
    assert.deepEqual(chainedGrowth(perf, 'CAD'), [1, 2, 2, 3])
    assert.deepEqual(chainedGrowth(perf, 'USD'), [1, 3, 3, 6])
  })
  it('keeps nulls', () => {
    const perf = { dates: ['a', 'b', 'c'], segment: ['backtest', 'backtest', 'live'], CAD: [null, 2, 1.5], USD: [] }
    assert.deepEqual(chainedGrowth(perf, 'CAD'), [null, 2, 3])
  })
})

describe('rolling', () => {
  const dates = ['2020-01-01', '2020-01-02', '2020-01-03', '2020-01-04', '2020-01-05', '2020-01-06']
  const seg = Array(6).fill('backtest')
  it('matches a hand calculation', () => {
    const v = [1, 1.1, 1.21, 1.21, 1.331, 1.331]
    const { ret, vol } = rolling(dates, v, seg, 2, 1)
    assert.equal(ret.length, 4)
    const last = ret[ret.length - 1]
    // last window: points idx 4,5 -> daily returns 0.1, 0 ; growth over 2 days = 1.331/1.21 -1
    close(last.y, 1.331 / 1.21 - 1)
    const mean = 0.05
    close(vol[vol.length - 1].y, Math.sqrt((0.01 / 2 - mean * mean) * 252))
    assert.equal(last.x, new Date('2020-01-06').getTime())
  })
  it('draws every n points but always the last', () => {
    const v = [1, 1.1, 1.2, 1.3, 1.4, 1.5]
    const { ret } = rolling(dates, v, seg, 1, 4)
    assert.deepEqual(ret.map((p) => p.x), [new Date('2020-01-05').getTime(), new Date('2020-01-06').getTime()])
  })
  it('chains live onto backtest', () => {
    const d = ['2020-01-01', '2020-01-02', '2020-01-03', '2020-01-04']
    const { ret } = rolling(d, [1, 2, 1, 1.5], ['backtest', 'backtest', 'live', 'live'], 1, 1)
    close(ret[1].y, 0) // live day 1: chained 2 vs 2
    close(ret[2].y, 0.5)
  })
})

describe('withBenchmark', () => {
  it('attaches the series', () => {
    const p = { dates: [], CAD: [1], USD: [1] }
    const out = withBenchmark(p, { CAD: [2], USD: [3] })
    assert.deepEqual(out.benchmark, { CAD: [2], USD: [3] })
    assert.equal(withBenchmark(p, null), p)
  })
})

describe('horizonRows', () => {
  const performance = {
    dates: ['2023-12-04', '2024-12-04', '2025-12-04', '2026-12-04'],
    segment: ['backtest', 'backtest', 'backtest', 'backtest'],
    CAD: [1, 1.1, 1.21, 1.331], USD: [1, 1, 1, 1],
  }
  const bench = { CAD: [1, 1.05, 1.1025, 1.157625], USD: [1, 1, 1, 1] }
  const attribution = { horizons: {
    '1Y': { start: '2025-12-04', segment: 'backtest', portfolio_return: { CAD: 9.99, USD: 9.99 } },
    '2Y': { start: '2024-12-04', segment: 'mixed', portfolio_return: { CAD: 9.99, USD: 9.99 } },
  } }
  it('uses performance, not attribution.portfolio_return, and marks mixed', () => {
    const rows = horizonRows(attribution, performance, bench, '2026-12-04', 'CAD')
    assert.deepEqual(rows.map((r) => r.h), ['1Y', '2Y'])
    close(rows[0].portfolio, 0.1)
    close(rows[0].benchmark, 0.05)
    close(rows[0].difference, 0.05)
    assert.equal(rows[0].mixed, false)
    assert.equal(rows[1].mixed, true)
    close(rows[1].portfolio, 1.21 ** (1 / yearsBetween('2024-12-04', '2026-12-04')) - 1)
  })
  it('benchmark null when series starts after the horizon start', () => {
    const late = { CAD: [null, null, 1, 1.1], USD: [] }
    const rows = horizonRows(attribution, performance, late, '2026-12-04', 'CAD')
    close(rows[0].benchmark, 0.1)
    assert.equal(rows[1].benchmark, null)
    assert.equal(rows[1].difference, null)
  })
})
