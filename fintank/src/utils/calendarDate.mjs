/**
 * Calendar dates ("2026-12-07") shown as "December 7, 2026".
 *
 * `new Date('2026-12-07')` is midnight UTC. The live server runs on UTC and
 * renders the 7th, but a visitor west of UTC (all of North America) gets the
 * 6th once the page loads, plus a hydration error. Formatting in UTC with a
 * fixed locale gives the same text on the server and in every browser.
 */
const LONG_DATE = { year: 'numeric', month: 'long', day: 'numeric', timeZone: 'UTC' }

const DATE_ONLY = /^(\d{4})-(\d{2})-(\d{2})/

/** "December 7, 2026" for "2026-12-07" (or an ISO time on that day); null if unusable. */
export const formatCalendarDate = (value) => {
  if (!value) return null
  const parts = DATE_ONLY.exec(String(value))
  const parsed = parts ? new Date(Date.UTC(Number(parts[1]), Number(parts[2]) - 1, Number(parts[3]))) : new Date(value)
  if (Number.isNaN(parsed.getTime())) return null
  return parsed.toLocaleDateString('en-US', LONG_DATE)
}
