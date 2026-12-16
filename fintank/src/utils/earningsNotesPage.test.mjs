import { test } from 'node:test'
import assert from 'node:assert/strict'
import {
  PAGE_SIZE,
  photoFolder,
  photoFor,
  filterCompanies,
  sortCompanies,
  sectorOptions,
  findCompany,
  PAGE_DISCLAIMER,
  serveFallbackPage,
} from './earningsNotesPage.mjs'

const card = (symbol, over = {}) => ({
  symbol,
  name: `${symbol} Corp`,
  region: symbol.endsWith('.TO') ? 'ca' : 'us',
  sector: 'Technology',
  logo: '',
  quarter: '2026-Q3',
  report_date: '2026-08-01',
  lean: 'neutral',
  headline: 'h',
  ...over,
})

const COMPANIES = [
  card('AAPL', { name: 'Apple Inc.', lean: 'bullish', report_date: '2026-11-02' }),
  card('RY.TO', { name: 'Royal Bank of Canada', sector: 'Financial Services', lean: 'bullish' }),
  card('BRK.B', { name: 'Berkshire Hathaway (Class B)', sector: 'Financial Services', lean: 'bearish' }),
  card('SHOP.TO', { name: 'Shopify Inc.', sector: null }),
  card('MSFT', { name: 'Microsoft Corporation', report_date: '2026-11-02' }),
]

const ALL = { query: '', listing: 'all', sector: 'all', lean: 'all' }
const symbols = (list) => list.map((c) => c.symbol)

const MANIFEST = {
  energy: ['en1.webp', 'en2.webp'],
  finance: ['fin1.webp', 'fin2.webp', 'fin3.webp'],
  markets: ['m1.webp', 'm2.webp'],
  technology: ['t1.webp', 't2.webp', 't3.webp', 't4.webp'],
  communications: ['c1.webp'],
  consumer: ['co1.webp'],
  health: ['h1.webp'],
  industrials: ['i1.webp'],
  materials: ['ma1.webp'],
}

test('page size is 48', () => {
  assert.equal(PAGE_SIZE, 48)
})

test('filters combine', () => {
  assert.deepEqual(symbols(filterCompanies(COMPANIES, { ...ALL, listing: 'ca', lean: 'bullish' })), ['RY.TO'])
  assert.deepEqual(symbols(filterCompanies(COMPANIES, { ...ALL, sector: 'Financial Services' })), ['RY.TO', 'BRK.B'])
  assert.deepEqual(symbols(filterCompanies(COMPANIES, { ...ALL, listing: 'us', lean: 'bearish' })), ['BRK.B'])
})

test('empty query matches every company, in input order', () => {
  assert.deepEqual(symbols(filterCompanies(COMPANIES, ALL)), symbols(COMPANIES))
  assert.deepEqual(symbols(filterCompanies(COMPANIES, { ...ALL, query: '   ' })), symbols(COMPANIES))
})

test('search by ticker prefix or name, case-insensitive', () => {
  assert.deepEqual(symbols(filterCompanies(COMPANIES, { ...ALL, query: 'app' })), ['AAPL'])
  assert.deepEqual(symbols(filterCompanies(COMPANIES, { ...ALL, query: 'bank' })), ['RY.TO'])
  assert.deepEqual(symbols(filterCompanies(COMPANIES, { ...ALL, query: ' ry.to ' })), ['RY.TO'])
  assert.deepEqual(symbols(filterCompanies(COMPANIES, { ...ALL, query: 'SOFT' })), ['MSFT'])
})

test('search text with regex characters matches literally', () => {
  assert.deepEqual(symbols(filterCompanies(COMPANIES, { ...ALL, query: 'brk.b' })), ['BRK.B'])
  assert.deepEqual(symbols(filterCompanies(COMPANIES, { ...ALL, query: '(' })), ['BRK.B'])
  assert.deepEqual(symbols(filterCompanies(COMPANIES, { ...ALL, query: '+' })), [])
  assert.deepEqual(symbols(filterCompanies(COMPANIES, { ...ALL, query: 'a.p' })), [])
})

test('newest report first, then symbol; input untouched', () => {
  const input = [...COMPANIES]
  assert.deepEqual(symbols(sortCompanies(input)), ['AAPL', 'MSFT', 'BRK.B', 'RY.TO', 'SHOP.TO'])
  assert.deepEqual(symbols(input), symbols(COMPANIES))
})

test('sector options are distinct, sorted, without null', () => {
  assert.deepEqual(sectorOptions(COMPANIES), ['Financial Services', 'Technology'])
})

test('sectors map to the owner folders', () => {
  const expected = {
    Technology: 'technology',
    'Communication Services': 'communications',
    'Consumer Cyclical': 'consumer',
    'Consumer Defensive': 'consumer',
    Healthcare: 'health',
    'Financial Services': 'finance',
    Industrials: 'industrials',
    'Basic Materials': 'materials',
    Energy: 'energy',
  }
  for (const [sector, folder] of Object.entries(expected)) assert.equal(photoFolder(sector, MANIFEST), folder, sector)
})

test('real estate and utilities use their own folder once it exists', () => {
  assert.equal(photoFolder('Real Estate', MANIFEST), 'markets')
  assert.equal(photoFolder('Utilities', MANIFEST), 'energy')
  const withFolders = { ...MANIFEST, realestate: ['r1.webp'], utilities: ['u1.webp'] }
  assert.equal(photoFolder('Real Estate', withFolders), 'realestate')
  assert.equal(photoFolder('Utilities', withFolders), 'utilities')
})

test('unknown or missing sector uses markets', () => {
  assert.equal(photoFolder('Space', MANIFEST), 'markets')
  assert.equal(photoFolder(null, MANIFEST), 'markets')
  assert.equal(photoFolder(undefined, MANIFEST), 'markets')
})

test('photo pick is a stable path in the right folder', () => {
  const first = photoFor('AAPL', 'Technology', MANIFEST)
  assert.match(first, /^\/images\/earnings-cards\/technology\/t[1-4]\.webp$/)
  assert.equal(photoFor('AAPL', 'Technology', MANIFEST), first)
  const picks = new Set(Array.from({ length: 20 }, (_, i) => photoFor(`SYM${i}`, 'Technology', MANIFEST)))
  assert.ok(picks.size > 1)
})

test('findCompany matches the symbol case-insensitively', () => {
  assert.equal(findCompany(COMPANIES, 'ry.to')?.symbol, 'RY.TO')
  assert.equal(findCompany(COMPANIES, 'NOPE'), null)
  assert.equal(findCompany(COMPANIES, undefined), null)
  assert.equal(findCompany(COMPANIES, ['AAPL', 'MSFT']), null)
})

test('page disclaimer names Claude and says it is not investment advice', () => {
  assert.match(PAGE_DISCLAIMER, /\(Claude\)/)
  assert.match(PAGE_DISCLAIMER, /not investment advice/)
})

test('a failed fetch falls back only during next build', () => {
  // During build the fallback page is the only page; on a refresh, throwing keeps the last good one.
  assert.equal(serveFallbackPage('phase-production-build'), true)
  assert.equal(serveFallbackPage(undefined), false)
  assert.equal(serveFallbackPage('phase-production-server'), false)
})
