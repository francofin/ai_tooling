// Run: node --test src/utils/tickerSearch.test.mjs
import { describe, it } from 'node:test'
import assert from 'node:assert/strict'

import { rankSuggestions } from './tickerSearch.mjs'

// Shaped like /fund-finder/symbols/ rows (taken from the real list).
const U = [
  { symbol: 'AAPX', name: 'T-Rex 2X Long Apple Daily Target ETF', exchange: 'NASDAQ' },
  { symbol: 'APLE', name: 'Apple Hospitality REIT, Inc.', exchange: 'NYSE' },
  { symbol: 'MLP', name: 'Maui Land & Pineapple Company, Inc.', exchange: 'NYSE' },
  { symbol: 'AAPL', name: 'Apple Inc.', exchange: 'NASDAQ' },
  { symbol: 'APC.DE', name: 'Apple Inc.', exchange: 'XETRA' },
  { symbol: 'CORE-B.ST', name: 'Corem Property Group AB', exchange: 'STO' },
  { symbol: 'CRWV', name: 'CoreWeave, Inc. Class A Common Stock', exchange: 'NASDAQ' },
  { symbol: 'CRWV.TO', name: 'CoreWeave, Inc.', exchange: 'TSX' },
  { symbol: 'LCDS', name: 'JPMorgan Fundamental Data Science Large Core ETF', exchange: 'NYSE' },
  { symbol: 'EBBGF', name: 'Enbridge Inc.', exchange: 'OTC' },
  { symbol: 'ENB-PFK.TO', name: 'Enbridge Inc.', exchange: 'TSX' },
  { symbol: 'ENB.TO', name: 'Enbridge Inc.', exchange: 'TSX' },
  { symbol: 'ENB', name: 'Enbridge Inc.', exchange: 'NYSE' },
  { symbol: '0KTI.L', name: 'Enbridge Inc.', exchange: 'LSE' },
  { symbol: 'RY.TO', name: 'Royal Bank of Canada', exchange: 'TSX' },
  { symbol: 'RY', name: 'Royal Bank of Canada', exchange: 'NYSE' },
  { symbol: 'RYAAY', name: 'Ryanair Holdings plc', exchange: 'OTC' },
  { symbol: 'NONAME', name: null, exchange: 'NYSE' },
]
const syms = (rows) => rows.map((r) => r.symbol)

describe('rankSuggestions', () => {
  it('treats a listing of the same ticker on another exchange or share class as exact', () => {
    const rows = [
      { symbol: 'TDUP', name: 'ThredUp Inc.', exchange: 'NASDAQ' },
      { symbol: 'TDW', name: 'Tidewater Inc.', exchange: 'NYSE' },
      { symbol: 'TD.TO', name: 'The Toronto-Dominion Bank', exchange: 'TSX' },
      { symbol: 'TD', name: 'The Toronto-Dominion Bank', exchange: 'NYSE' },
      { symbol: 'BRKR', name: 'Bruker Corporation', exchange: 'NASDAQ' },
      { symbol: 'BRK-B', name: 'Berkshire Hathaway Inc.', exchange: 'NYSE' },
      { symbol: 'BRK-A', name: 'Berkshire Hathaway Inc.', exchange: 'NYSE' },
      { symbol: 'BHLB', name: 'Berkshire Hills Bancorp, Inc.', exchange: 'NYSE' },
    ]
    assert.deepEqual(syms(rankSuggestions(rows, 'td')), ['TD', 'TD.TO', 'TDUP', 'TDW'])
    assert.deepEqual(syms(rankSuggestions(rows, 'brk')), ['BRK-B', 'BRK-A', 'BRKR'])
    assert.deepEqual(syms(rankSuggestions(rows, 'berkshire')), ['BRK-B', 'BRK-A', 'BHLB'])
  })
  it('puts an exact ticker first', () => {
    assert.deepEqual(syms(rankSuggestions(U, 'ry')), ['RY', 'RY.TO', 'RYAAY'])
  })
  it('puts main US/Canadian listings first, then share classes, OTC and foreign listings', () => {
    assert.deepEqual(syms(rankSuggestions(U, 'enbridge')), ['ENB.TO', 'ENB', 'ENB-PFK.TO', 'EBBGF', '0KTI.L'])
  })
  it('within a listing tier: names that start with the text, shortest first, before names that contain it', () => {
    assert.deepEqual(syms(rankSuggestions(U, 'apple')), ['AAPL', 'APLE', 'AAPX', 'MLP', 'APC.DE'])
  })
  it('lets a home-listed name beat a foreign ticker that starts with the text', () => {
    assert.deepEqual(syms(rankSuggestions(U, 'core')), ['CRWV.TO', 'CRWV', 'LCDS', 'CORE-B.ST'])
    assert.deepEqual(syms(rankSuggestions(U, 'coreweave')), ['CRWV.TO', 'CRWV'])
  })
  it('only matches inside a word from 4 letters up', () => {
    const rows = [
      { symbol: 'GBX', name: 'The Greenbrier Companies, Inc.', exchange: 'NYSE' },
      { symbol: 'ENB', name: 'Enbridge Inc.', exchange: 'NYSE' },
    ]
    assert.deepEqual(syms(rankSuggestions(rows, 'enb')), ['ENB'])
    assert.deepEqual(syms(rankSuggestions(rows, 'brier')), ['GBX'])
  })
  it('matches several words and ignores case and outer spaces', () => {
    assert.deepEqual(syms(rankSuggestions(U, '  Royal Bank ')), ['RY.TO', 'RY'])
  })
  it('falls back to the ticker suffix, and reads exchange_short_name, when rows come from the Stock table', () => {
    const stocks = [
      { symbol: 'X.L', name: 'Shop Direct' },
      { symbol: 'SHOP.TO', name: 'Shopify Inc.' },
      { symbol: 'SHPW', name: 'Shopping World', exchange_short_name: 'OTC' },
    ]
    assert.deepEqual(syms(rankSuggestions(stocks, 'shop')), ['SHOP.TO', 'SHPW', 'X.L'])
  })
  it('skips symbols already picked and caps the list', () => {
    assert.deepEqual(syms(rankSuggestions(U, 'apple', { exclude: ['AAPL'], limit: 2 })), ['APLE', 'AAPX'])
  })
  it('returns nothing for empty text or a missing universe', () => {
    assert.deepEqual(rankSuggestions(U, '   '), [])
    assert.deepEqual(rankSuggestions(undefined, 'apple'), [])
  })
})
