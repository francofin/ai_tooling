import { useEffect, useState } from 'react'
import axios from 'axios'

// Logged-out and non-staff visitors must not learn the pages exist.
export const HIDDEN_STATUSES = [401, 403, 404]

/** Staged builds, newest first. */
export const usePortfolioReview = () => {
  const [builds, setBuilds] = useState([])
  const [loading, setLoading] = useState(true)
  const [notFound, setNotFound] = useState(false)
  const [error, setError] = useState(null)

  useEffect(() => {
    let cancelled = false
    axios
      .get('/api/portfolios/review')
      .then(({ data }) => {
        if (!cancelled) setBuilds(data.builds || [])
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
  }, [])

  return { builds, loading, notFound, error }
}

/** One staged build in full: { manifest, public, review }. */
export const usePortfolioBuild = (pid, buildId) => {
  const [build, setBuild] = useState(null)
  const [loading, setLoading] = useState(true)
  const [notFound, setNotFound] = useState(false)
  const [error, setError] = useState(null)

  useEffect(() => {
    if (!pid || !buildId) return undefined
    let cancelled = false
    setBuild(null)
    setLoading(true)
    setNotFound(false)
    setError(null)
    axios
      .get(`/api/portfolios/review/${encodeURIComponent(pid)}/${encodeURIComponent(buildId)}`)
      .then(({ data }) => {
        if (!cancelled) setBuild(data)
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
  }, [pid, buildId])

  return { build, loading, notFound, error }
}

export default usePortfolioReview
