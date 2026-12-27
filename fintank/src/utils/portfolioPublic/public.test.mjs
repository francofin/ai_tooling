import { describe, it } from 'node:test'
import assert from 'node:assert/strict'
import {
  HORIZONS,
  cardFigures,
  cardLabels,
  heroLabels,
  kindLabel,
  trimPageData,
  roundDeep,
  windowKind,
  ANNUALIZED,
  WINDOWS,
  yearsBetween,
  annualizeIfLong,
  growthSince,
  annualGrowth,
  chainedGrowth,
  rolling,
  withBenchmark,
  horizonRows,
  benchmarkLine,
  benchmarkSeries,
  flatPerformance,
  alignSeries,
  chartPerformance,
  storyLine,
  lockedSections,
  contributors,
  weightTotals,
  placeName,
  phase,
  statsSummary,
  heroFigures,
  shortLiveStats,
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
    const perf = {
      dates: ['d1', 'd2', 'd3', 'd4'],
      segment: ['backtest', 'backtest', 'live', 'live'],
      CAD: [1, 2, 1, 1.5],
      USD: [1, 3, 1, 2],
    }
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
    assert.deepEqual(
      ret.map((p) => p.x),
      [new Date('2020-01-05').getTime(), new Date('2020-01-06').getTime()],
    )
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
    CAD: [1, 1.1, 1.21, 1.331],
    USD: [1, 1, 1, 1],
  }
  const bench = { CAD: [1, 1.05, 1.1025, 1.157625], USD: [1, 1, 1, 1] }
  const attribution = {
    horizons: {
      '1Y': { start: '2025-12-04', segment: 'backtest', portfolio_return: { CAD: 9.99, USD: 9.99 } },
      '2Y': { start: '2024-12-04', segment: 'mixed', portfolio_return: { CAD: 9.99, USD: 9.99 } },
    },
  }
  it('uses performance, not attribution.portfolio_return, and marks mixed', () => {
    const rows = horizonRows(attribution, performance, bench, '2026-12-04', 'CAD')
    assert.deepEqual(
      rows.map((r) => r.h),
      ['1Y', '2Y'],
    )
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

describe('flatPerformance and alignSeries', () => {
  it('flattens the file shape to portfolio arrays', () => {
    const p = {
      dates: ['a', 'b'],
      segment: ['backtest', 'live'],
      CAD: { portfolio: [1, 1], benchmark: [1, 2] },
      USD: { portfolio: [3, 4], benchmark: [] },
    }
    assert.deepEqual(flatPerformance(p), { dates: ['a', 'b'], segment: ['backtest', 'live'], CAD: [1, 1], USD: [3, 4] })
    assert.equal(flatPerformance(null), null)
  })
  it('aligns a series on other dates to the performance dates', () => {
    const out = alignSeries(['d1', 'd2', 'd3'], ['d2', 'd3'], { CAD: [5, 6], USD: [7, 8] })
    assert.deepEqual(out.CAD, [null, 5, 6])
    assert.deepEqual(out.USD, [null, 7, 8])
    const same = { CAD: [1], USD: [2] }
    assert.equal(alignSeries(['d1'], ['d1'], same), same)
    assert.equal(alignSeries(['d1'], ['d1'], null), null)
  })
})

describe('chartPerformance', () => {
  it('swaps in the chosen benchmark and restarts its live segment at 1', () => {
    const p = {
      dates: ['a', 'b', 'c'],
      segment: ['backtest', 'backtest', 'live'],
      CAD: { portfolio: [1, 1.1, 1], benchmark: [9] },
    }
    const out = chartPerformance(p, { CAD: [1, 2, 3], USD: [] })
    assert.deepEqual(out.CAD.portfolio, [1, 1.1, 1])
    assert.deepEqual(out.CAD.benchmark, [1, 2, 1.5])
  })
  it('keeps the file benchmark without a series', () => {
    const p = { dates: [], CAD: { portfolio: [], benchmark: [9] } }
    assert.equal(chartPerformance(p, null), p)
  })
})

describe('storyLine', () => {
  const buy = {
    bought: '2023-03-14',
    sold: '2024-11-02',
    months: 20,
    return: 0.45,
    contrib: 0.012,
    after_sale_6m: -0.05,
  }
  it('buys state dates, months, return, points', () => {
    assert.equal(
      storyLine('best_buys', buy),
      'Bought Mar 2023, sold Nov 2024 (20 months): +45.0% in CAD, about +1.2 pts for the portfolio.',
    )
    assert.equal(
      storyLine('worst_buys', { ...buy, sold: null, return: -0.3, contrib: -0.02, months: 1 }),
      'Bought Mar 2023, still held (1 month): -30.0% in CAD, about -2.0 pts for the portfolio.',
    )
  })
  it('sells state return and the move afterwards', () => {
    assert.equal(
      storyLine('good_sells', buy),
      'Sold Nov 2024 after 20 months, up 45.0% while held. Over the next six months it moved -5.0%.',
    )
    assert.equal(
      storyLine('early_sells', { ...buy, after_sale_6m: null }),
      'Sold Nov 2024 after 20 months, up 45.0% while held.',
    )
  })
  it('a sell at a loss says down, not up -', () => {
    assert.equal(
      storyLine('early_sells', { ...buy, return: -0.05, after_sale_6m: null }),
      'Sold Nov 2024 after 20 months, down 5.0% while held.',
    )
  })
  it('says nothing about scores or reasons', () => {
    for (const kind of ['best_buys', 'good_sells', 'worst_buys', 'early_sells']) {
      assert.doesNotMatch(storyLine(kind, buy), /score|rank|because|signal|momentum|rule/i)
    }
  })
  it('unknown kind gives an empty string', () => assert.equal(storyLine('nope', buy), ''))
})

describe('lockedSections', () => {
  const full = { 'trades.json': {}, 'holdings_history.json': {}, 'benchmarks.json': { stats: {} } }
  it('lists what a free response lacks', () => {
    assert.deepEqual(lockedSections({ 'benchmarks.json': {} }, 'free'), ['trades', 'statistics'])
    assert.deepEqual(lockedSections({ 'trades.json': {}, 'benchmarks.json': {} }, 'free'), ['statistics'])
  })
  it('is empty for subscribers and complete free-for-all responses', () => {
    assert.deepEqual(lockedSections({}, 'subscriber'), [])
    assert.deepEqual(lockedSections(full, 'free'), [])
  })
})

describe('contributors', () => {
  const rows = [3, -1, 5, 0.5, -4, 2].map((contrib, i) => ({ symbol: `S${i}`, contrib }))
  it('takes top and bottom n by contribution without overlap', () => {
    const { top, bottom } = contributors(rows, 2)
    assert.deepEqual(
      top.map((r) => r.symbol),
      ['S2', 'S0'],
    )
    assert.deepEqual(
      bottom.map((r) => r.symbol),
      ['S4', 'S1'],
    )
    const small = contributors(rows.slice(0, 3), 8)
    assert.equal(small.top.length + small.bottom.length, 3)
  })
  it('handles missing rows', () => assert.deepEqual(contributors(undefined, 5), { top: [], bottom: [] }))
})

describe('weightTotals and placeName', () => {
  const rows = [
    { country: 'US', sector: 'Tech', weight: 0.3 },
    { country: 'CA', sector: 'Energy', weight: 0.5 },
    { country: 'US', sector: 'Energy', weight: 0.1 },
  ]
  it('sums the rows when the response has no totals', () => {
    assert.deepEqual(weightTotals({ rows }, 'country'), [
      ['CA', 0.5],
      ['US', 0.4],
    ])
    assert.deepEqual(weightTotals({ rows }, 'sector'), [
      ['Energy', 0.6],
      ['Tech', 0.3],
    ])
  })
  it('prefers totals sent with the response', () => {
    const out = weightTotals({ rows: rows.slice(0, 1), country_totals: { US: 0.4, CA: 0.6 } }, 'country')
    assert.deepEqual(out, [
      ['CA', 0.6],
      ['US', 0.4],
    ])
  })
  it('names the unknown-country placeholder', () => {
    assert.equal(placeName('ZZ'), 'Unknown')
    assert.equal(placeName('US'), 'US')
    assert.equal(placeName(null), 'Unknown')
  })
})

describe('phase', () => {
  it('is backtest until the inception date', () => {
    assert.equal(phase({ inception_date: null, as_of: '2026-12-04' }), 'backtest')
    assert.equal(phase({ inception_date: '2026-12-20', as_of: '2026-12-11' }), 'backtest')
    assert.equal(phase({ inception_date: '2026-12-20', as_of: '2026-12-20' }), 'live')
  })
})

describe('statsSummary', () => {
  const node = { full: { portfolio: { cagr: 0.1 }, benchmark: { cagr: 0.05 } }, test: null, live: null }
  const summary = { name: 'x', stats: { CAD: { full: { cagr: 0.2 } } }, benchmark: { name: 'blend', stats: {} } }
  const benchmarks = { series: { AA: { name: 'AA fund' } }, stats: { AA: { CAD: node } } }
  it('builds the summary shape from the chosen benchmark', () => {
    const out = statsSummary(summary, benchmarks, 'AA')
    assert.equal(out.stats.CAD.full.cagr, 0.1)
    assert.equal(out.benchmark.stats.CAD.full.cagr, 0.05)
    assert.equal(out.benchmark.name, 'AA fund')
    assert.equal(out.stats.CAD.live, null)
  })
  it('falls back to the summary without stats for the key', () => {
    assert.equal(statsSummary(summary, { series: {} }, 'AA'), summary)
  })
})

describe('heroFigures', () => {
  const performance = {
    dates: ['2023-12-04', '2024-12-04', '2025-12-04', '2026-12-04'],
    segment: ['backtest', 'backtest', 'backtest', 'backtest'],
    CAD: { portfolio: [1, 1.1, 1.21, 1.331], benchmark: [] },
    USD: { portfolio: [1, 1, 1, 1], benchmark: [] },
  }
  const bench = { CAD: [1, 1.05, 1.1025, 1.157625], USD: [] }
  it('takes the figures from the chained lines', () => {
    const out = heroFigures(
      performance,
      bench,
      'CAD',
      { dates: [], horizons: { '1Y': { start: '2025-12-04', segment: 'backtest' } } },
      '2026-12-04',
    )
    close(out.annual, 0.1, 1e-3)
    close(out.benchmarkAnnual, 0.05, 1e-3)
    close(out.lastYear, 0.1)
  })
  it('gives nulls with no data', () => {
    assert.deepEqual(heroFigures(null, null, 'CAD', null, null), {
      annual: null,
      benchmarkAnnual: null,
      lastYear: null,
      benchmarkNote: null,
    })
  })
})

describe('benchmarkLine across inception', () => {
  // Blend restarts at 1 on the first live day, like the portfolio; the ETF line is continuous.
  const dates = ['2025-12-04', '2026-06-04', '2026-12-04', '2027-06-04']
  const performance = {
    dates,
    segment: ['backtest', 'backtest', 'live', 'live'],
    CAD: { portfolio: [1, 1.1, 1, 1.05], benchmark: [1, 1.2, 1, 1.1] },
    USD: { portfolio: [], benchmark: [] },
  }
  const benchmarks = { dates, series: { AA: { name: 'AA', CAD: [1, 1.2, 1.2, 1.32], USD: [] } } }
  it('chains the blend into one continuous line', () => {
    const line = benchmarkLine('blend', performance, benchmarks, 'CAD')
    assert.deepEqual(
      line.map((v) => Number(v.toFixed(6))),
      [1, 1.2, 1.2, 1.32],
    )
  })
  it('leaves a single ETF series as it is', () => {
    assert.deepEqual(benchmarkLine('AA', performance, benchmarks, 'CAD'), [1, 1.2, 1.2, 1.32])
    assert.deepEqual(benchmarkLine('nope', performance, benchmarks, 'CAD'), [])
  })
  it('gives the right horizon return across inception', () => {
    const attribution = { horizons: { '1Y': { start: '2025-12-04', segment: 'mixed' } } }
    const bench = benchmarkSeries('blend', performance, benchmarks)
    const rows = horizonRows(attribution, flatPerformance(performance), bench, '2027-06-04', 'CAD')
    close(rows[0].benchmark, 0.32)
    close(rows[0].portfolio, 1.1 * 1.05 - 1)
  })
  it('has no jump in rolling returns at inception', () => {
    const many = Array.from({ length: 30 }, (_, i) => `2026-01-${String(i + 1).padStart(2, '0')}`)
    const seg = many.map((_, i) => (i < 15 ? 'backtest' : 'live'))
    const raw = many.map((_, i) => (i < 15 ? 1 + i * 0.01 : 1 + (i - 15) * 0.01))
    const perf = {
      dates: many,
      segment: seg,
      CAD: { portfolio: raw, benchmark: raw },
      USD: { portfolio: [], benchmark: [] },
    }
    const line = benchmarkLine('blend', perf, null, 'CAD')
    const { ret } = rolling(
      many,
      line,
      many.map(() => 'backtest'),
      5,
      1,
    )
    assert.ok(ret.every((p) => Math.abs(p.y) < 0.2))
  })
  it('chart benchmark is rebased once', () => {
    const bench = benchmarkSeries('blend', performance, benchmarks)
    const out = chartPerformance(performance, bench)
    assert.deepEqual(
      out.CAD.benchmark.map((v) => Number(v.toFixed(6))),
      [1, 1.2, 1, 1.1],
    )
  })
})

describe('heroFigures like for like', () => {
  const performance = {
    dates: ['2023-12-04', '2024-12-04', '2025-12-04'],
    segment: ['backtest', 'backtest', 'backtest'],
    CAD: { portfolio: [1, 1.1, 1.21], benchmark: [] },
    USD: { portfolio: [], benchmark: [] },
  }
  it('uses the portfolio window and notes a late benchmark', () => {
    const late = { CAD: [null, 1, 1.1025], USD: [] }
    const out = heroFigures(performance, late, 'CAD', null, '2025-12-04')
    assert.equal(out.benchmarkAnnual, null)
    assert.equal(out.benchmarkNote, 'benchmark history starts 2024-12-04')
  })
  it('has no note when the benchmark covers the window', () => {
    const out = heroFigures(performance, { CAD: [1, 1.05, 1.1025], USD: [] }, 'CAD', null, '2025-12-04')
    close(out.benchmarkAnnual, 0.05, 1e-3)
    assert.equal(out.benchmarkNote, null)
  })
})

describe('cardFigures', () => {
  const entry = {
    headline: {
      CAD: { cagr: 0.123, benchmark_cagr: 0.08, one_year: -0.052 },
      USD: { cagr: null, benchmark_cagr: 0.07, one_year: 0.1 },
    },
  }
  it('formats the chosen currency', () => {
    assert.deepEqual(cardFigures(entry, 'CAD'), { annual: '12.3%', benchmark: '8.0%', lastYear: '-5.2%' })
  })
  it('shows a dash for nulls', () => {
    assert.deepEqual(cardFigures(entry, 'USD'), { annual: '—', benchmark: '7.0%', lastYear: '10.0%' })
  })
  it('survives a missing headline', () => {
    assert.deepEqual(cardFigures({}, 'CAD'), { annual: '—', benchmark: '—', lastYear: '—' })
    assert.deepEqual(cardFigures(null, 'USD'), { annual: '—', benchmark: '—', lastYear: '—' })
  })
})

describe('backtest labels', () => {
  const live = { inception_date: '2026-12-20', as_of: '2027-01-24' }
  const before = { inception_date: '2026-12-20', as_of: '2026-12-12' }
  const none = { inception_date: null, as_of: '2026-12-12' }
  it('windowKind: backtest before inception, mixed when a live window starts earlier, live after', () => {
    assert.equal(windowKind(before, '2025-12-12'), 'backtest')
    assert.equal(windowKind(none, '2025-12-12'), 'backtest')
    assert.equal(windowKind(live, '2007-01-03'), 'mixed')
    assert.equal(windowKind(live, '2026-12-20'), 'live')
  })
  it('kindLabel is never silent about backtest days', () => {
    assert.equal(kindLabel('backtest'), 'backtest')
    assert.equal(kindLabel('mixed'), 'includes backtest')
    assert.equal(kindLabel('live'), '')
  })
  it('hero keeps its labels after inception', () => {
    assert.deepEqual(heroLabels(live, '2007-01-03'), { annual: 'includes backtest', lastYear: 'includes backtest' })
    assert.deepEqual(heroLabels(before, '2007-01-03'), { annual: 'backtest', lastYear: 'backtest' })
    const old = { inception_date: '2026-12-20', as_of: '2028-01-05' }
    assert.deepEqual(heroLabels(old, '2007-01-03'), { annual: 'includes backtest', lastYear: '' })
  })
  it('card uses the page phase and labels its summary figures backtest', () => {
    assert.deepEqual(cardLabels(live), { live: true, annual: 'backtest', lastYear: 'includes backtest' })
    // an inception date in the future is not live yet, whatever the entry carries
    assert.deepEqual(cardLabels(before), { live: false, annual: 'backtest', lastYear: 'backtest' })
    assert.equal(cardLabels(none).live, false)
  })
})

describe('trimPageData', () => {
  const rows = Array.from({ length: 50 }, (_, i) => ({
    date: `d${i}`,
    symbol: 'A',
    action: i % 5 === 0 ? 'rebalance' : 'buy',
  }))
  const data = {
    tier: 'subscriber',
    entry: { name: 'x' },
    files: { 'summary.json': { a: 1 }, 'holdings_history.json': { rows: [1, 2, 3] }, 'trades.json': { rows } },
  }
  it('drops holdings history and keeps the last 30 non-rebalance trades', () => {
    const out = trimPageData(data)
    assert.equal('holdings_history.json' in out.files, false)
    const kept = out.files['trades.json'].rows
    assert.equal(kept.length, 30)
    assert.ok(kept.every((t) => t.action !== 'rebalance'))
    assert.equal(kept.at(-1).date, 'd49')
    assert.deepEqual(out.files['summary.json'], { a: 1 })
    assert.equal(data.files['trades.json'].rows.length, 50)
  })
  it('a free response without trades stays locked', () => {
    const free = { tier: 'free', files: { 'summary.json': {} } }
    const out = trimPageData(free)
    assert.equal(lockedSections(out.files, 'free').includes('trades'), true)
  })
  it('a subscriber with trimmed trades is not locked', () => {
    assert.deepEqual(lockedSections(trimPageData(data).files, 'subscriber'), [])
  })
  it('passes through data without files', () => {
    assert.equal(trimPageData(null), null)
  })
  it('rounds the series files to 5 significant figures and leaves the rest alone', () => {
    const out = trimPageData({
      files: {
        'performance.json': {
          dates: ['2026-12-04'],
          CAD: { portfolio: [0.9944967288761852, 1, null] },
          segment: ['live'],
        },
        'benchmarks.json': { default: 'blend', series: { blend: { etf_weights: { IWM: 0.6 }, CAD: [12345.6789] } } },
        'attribution.json': { horizons: { SI: { CAD: { country: { US: 5.3674294440991135 } } } } },
        'summary.json': { stats: { cagr: 0.11561672235724796 } },
      },
    })
    assert.deepEqual(out.files['performance.json'].CAD.portfolio, [0.9945, 1, null])
    assert.deepEqual(out.files['performance.json'].dates, ['2026-12-04'])
    assert.equal(out.files['benchmarks.json'].series.blend.CAD[0], 12346)
    assert.equal(out.files['benchmarks.json'].series.blend.etf_weights.IWM, 0.6)
    assert.equal(out.files['attribution.json'].horizons.SI.CAD.country.US, 5.3674)
    assert.equal(out.files['summary.json'].stats.cagr, 0.11561672235724796)
  })
})

describe('roundDeep', () => {
  it('keeps integers, NaN-free nulls, strings and booleans', () => {
    assert.deepEqual(roundDeep({ a: 3, b: null, c: 'x', d: true, e: [1.23456789] }), {
      a: 3,
      b: null,
      c: 'x',
      d: true,
      e: [1.2346],
    })
  })
})

describe('shortLiveStats', () => {
  const liveBlock = {
    cagr: -0.03,
    sharpe: -0.12,
    max_drawdown: -0.027,
    beta: 1.02,
    calendar_year_returns: { 2026: -0.001 },
  }
  const summary = {
    name: 'x',
    stats: { CAD: { full: { cagr: 0.11 }, live: liveBlock }, USD: { full: { cagr: 0.09 }, live: liveBlock } },
    benchmark: {
      name: 'B',
      stats: {
        CAD: { full: { cagr: 0.07 }, live: { cagr: 1.5, max_drawdown: -0.014 } },
        USD: { full: { cagr: 0.06 }, live: { cagr: 1.2, max_drawdown: -0.017 } },
      },
    },
  }
  const perf = (dates) => ({
    dates,
    segment: ['backtest', 'live', 'live', 'live'],
    CAD: { portfolio: [3, 1, 0.97, 0.999], benchmark: [2, 1, 0.99, 1.022] },
    USD: { portfolio: [3, 1, 0.98, 0.996], benchmark: [2, 1, null, 1.019] },
  })

  it('under a year: the live column keeps only total return since inception and the worst fall', () => {
    const out = shortLiveStats(summary, perf(['2026-12-10', '2026-12-11', '2026-12-14', '2026-12-18']))
    assert.equal(out.liveShort, true)
    assert.deepEqual(Object.keys(out.stats.CAD.live), ['total_return', 'max_drawdown'])
    close(out.stats.CAD.live.total_return, -0.001)
    close(out.stats.CAD.live.max_drawdown, -0.027)
    close(out.benchmark.stats.CAD.live.total_return, 0.022)
    close(out.benchmark.stats.CAD.live.max_drawdown, -0.014)
    close(out.benchmark.stats.USD.live.total_return, 0.019) // a missing day in between is skipped
    assert.equal(out.stats.CAD.full.cagr, 0.11) // other periods untouched
    assert.equal(out.benchmark.name, 'B')
    assert.equal(summary.stats.CAD.live.cagr, -0.03) // input not mutated
  })

  it('a year or more of live record: unchanged', () => {
    const out = shortLiveStats(summary, perf(['2025-12-01', '2025-12-02', '2026-06-01', '2026-12-11']))
    assert.equal(out, summary)
  })

  it('no live record, or missing inputs: unchanged', () => {
    const backtestOnly = { dates: ['2026-01-01'], segment: ['backtest'], CAD: { portfolio: [1] } }
    assert.equal(shortLiveStats(summary, backtestOnly), summary)
    assert.equal(shortLiveStats(summary, null), summary)
    assert.equal(shortLiveStats(null, perf(['a', 'b', 'c', 'd'])), null)
  })
})
