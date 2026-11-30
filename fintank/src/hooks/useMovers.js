import useSWR from 'swr'
import { fetchMoversDay, fetchStockBiggestDays } from '@utils/stockApi'
import { withIsLoading } from './swrLoading'

// Session data changes at most daily here: no refetch on focus. A 400/404 is a
// bad date or a non-member symbol and a retry cannot fix it.
const OPTIONS = {
  revalidateOnFocus: false,
  errorRetryCount: 3,
  errorRetryInterval: 30 * 1000,
  shouldRetryOnError: (err) => err?.status !== 400 && err?.status !== 404,
}

// `date` may be null/undefined for the latest session. swr@1 spreads an array
// key across the fetcher's arguments.
export const useMoversDay = (date, market) => {
  const key = market ? ['movers-day', market, date || ''] : null
  return withIsLoading(
    key,
    useSWR(key, (_, m, d) => fetchMoversDay(d || null, m), OPTIONS),
  )
}

export const useStockBiggestDays = (symbol) => {
  const key = symbol ? ['movers-stock', symbol] : null
  return withIsLoading(
    key,
    useSWR(key, (_, s) => fetchStockBiggestDays(s), OPTIONS),
  )
}
