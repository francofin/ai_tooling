// Run: node --test src/utils/movers/format.test.mjs
import { describe, it } from 'node:test'
import assert from 'node:assert/strict'

import { fmtPct, fmtVolume, fmtSessionLabel, MARKETS, SIZE_LABELS, NO_REASON_COPY } from './format.mjs'

describe('fmtPct', () => {
  it('signs and rounds to one decimal', () => {
    assert.equal(fmtPct(6.24), '+6.2%')
    assert.equal(fmtPct(-5.06), '-5.1%')
    assert.equal(fmtPct(0), '0.0%')
  })
  it('treats a value that rounds to zero as unsigned', () => {
    assert.equal(fmtPct(-0.04), '0.0%')
  })
  it('renders a dash for missing values', () => {
    assert.equal(fmtPct(null), '—')
    assert.equal(fmtPct(undefined), '—')
  })
})

describe('fmtVolume', () => {
  it('abbreviates with K/M/B', () => {
    assert.equal(fmtVolume(1234567), '1.2M')
    assert.equal(fmtVolume(950), '950')
    assert.equal(fmtVolume(12500), '12.5K')
    assert.equal(fmtVolume(3400000000), '3.4B')
  })
  it('renders a dash for missing values', () => {
    assert.equal(fmtVolume(null), '—')
    assert.equal(fmtVolume(undefined), '—')
  })
})

describe('fmtSessionLabel', () => {
  it('shows the update time in New York time while open', () => {
    const p = { is_open: true, as_of: '2026-11-30T19:15:00Z', session_date: '2026-11-30' }
    assert.equal(fmtSessionLabel(p), 'Updated 14:15 ET')
  })
  it('zero-pads the hour', () => {
    const p = { is_open: true, as_of: '2026-11-30T14:05:00Z', session_date: '2026-11-30' }
    assert.equal(fmtSessionLabel(p), 'Updated 09:05 ET')
  })
  it('shows the close date when closed', () => {
    const p = { is_open: false, as_of: null, session_date: '2026-11-27' }
    assert.equal(fmtSessionLabel(p), 'Close, Fri 27 Nov')
  })
  it('reads date from the day endpoint', () => {
    assert.equal(fmtSessionLabel({ date: '2026-11-27' }), 'Close, Fri 27 Nov')
  })
  it('labels a live day payload as an update, not the close', () => {
    const p = { date: '2026-11-30', source: 'live', is_open: true, as_of: '2026-11-30T19:15:00Z' }
    assert.equal(fmtSessionLabel(p), 'Updated 14:15 ET')
  })
  it('falls back to the closed form when open without as_of', () => {
    const p = { is_open: true, as_of: null, session_date: '2026-11-27' }
    assert.equal(fmtSessionLabel(p), 'Close, Fri 27 Nov')
  })
})

describe('constants', () => {
  it('exposes markets, size labels and copy', () => {
    assert.deepEqual(MARKETS, [{ value: 'us', label: 'US' }, { value: 'tsx', label: 'TSX' }])
    assert.equal(SIZE_LABELS.us.large, 'Large caps (S&P 500)')
    assert.equal(SIZE_LABELS.tsx.small, 'Small caps (TSX SmallCap)')
    assert.equal(NO_REASON_COPY, "Moves only. We don't say why a stock moved.")
  })
})
