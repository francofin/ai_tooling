import useSWR from 'swr'
import { fetchFundSymbols } from '@utils/stockApi'

// The fund symbol list changes with the weekly fund data: load it once per
// visit, and only where a picker asks for it (a null key fetches nothing).
const OPTIONS = { revalidateOnFocus: false, revalidateIfStale: false, revalidateOnReconnect: false }

export const useFundSymbols = (enabled = true) => useSWR(enabled ? 'fund-symbols' : null, fetchFundSymbols, OPTIONS)
