import { test } from 'node:test'
import assert from 'node:assert/strict'
import { formatCalendarDate } from './calendarDate.mjs'

test('a calendar date keeps its day', () => {
  assert.equal(formatCalendarDate('2026-12-07'), 'December 7, 2026')
  assert.equal(formatCalendarDate('2026-01-01'), 'January 1, 2026')
})

test('a timestamp shows the day written in it', () => {
  assert.equal(formatCalendarDate('2026-12-07T23:30:00Z'), 'December 7, 2026')
  assert.equal(formatCalendarDate('2026-12-07T01:00:00-05:00'), 'December 7, 2026')
})

test('missing or unusable values give null', () => {
  assert.equal(formatCalendarDate(null), null)
  assert.equal(formatCalendarDate(''), null)
  assert.equal(formatCalendarDate('not a date'), null)
})
