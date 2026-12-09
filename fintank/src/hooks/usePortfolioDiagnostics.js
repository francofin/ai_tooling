import { useEffect, useState } from 'react'
import axios from 'axios'

import { HIDDEN_STATUSES } from './usePortfolioReview'

/** Generic request state: a hidden status (401/403/404) means notFound. */
const useDiagnosticsRequest = (url) => {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [notFound, setNotFound] = useState(false)
  const [error, setError] = useState(null)

  useEffect(() => {
    if (!url) return undefined
    let cancelled = false
    setData(null)
    setLoading(true)
    setNotFound(false)
    setError(null)
    axios
      .get(url)
      .then((response) => {
        if (!cancelled) setData(response.data)
      })
      .catch((err) => {
        if (cancelled) return
        if (HIDDEN_STATUSES.includes(err?.response?.status)) setNotFound(true)
        else setError(err)
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [url])

  return { data, loading, notFound, error }
}

/** Diagnostics runs, newest first: [{ run_id, title, kind, created_at }]. */
export const usePortfolioDiagnostics = () => {
  const { data, loading, notFound, error } = useDiagnosticsRequest('/api/portfolios/review/diagnostics')
  return { runs: data?.runs || [], loading, notFound, error }
}

/** One diagnostics run: the generic view object. */
export const usePortfolioDiagnosticsRun = (runId) => {
  const url = runId ? `/api/portfolios/review/diagnostics/${encodeURIComponent(runId)}` : null
  const { data, loading, notFound, error } = useDiagnosticsRequest(url)
  return { view: data, loading, notFound, error }
}

export default usePortfolioDiagnostics
