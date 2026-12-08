import { useEffect, useState } from 'react'
import axios from 'axios'

import { HIDDEN_STATUSES } from './usePortfolioReview'

/**
 * Several staged builds fetched in parallel: [{ pid, buildId }] -> builds in the same order.
 * notFound if any one of them answers 401/403/404.
 */
export const usePortfolioBuilds = (ids) => {
  const key = (ids || []).map(({ pid, buildId }) => `${pid}/${buildId}`).join(',')
  const [builds, setBuilds] = useState([])
  const [loading, setLoading] = useState(true)
  const [notFound, setNotFound] = useState(false)
  const [error, setError] = useState(null)

  useEffect(() => {
    if (!key) {
      setBuilds([])
      setLoading(false)
      return undefined
    }
    let cancelled = false
    setBuilds([])
    setLoading(true)
    setNotFound(false)
    setError(null)
    Promise.all(
      key.split(',').map((id) => {
        const [pid, buildId] = id.split('/')
        return axios.get(`/api/portfolios/review/${encodeURIComponent(pid)}/${encodeURIComponent(buildId)}`)
      })
    )
      .then((responses) => {
        if (!cancelled) setBuilds(responses.map(({ data }) => data))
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
  }, [key])

  return { builds, loading, notFound, error }
}

export default usePortfolioBuilds
