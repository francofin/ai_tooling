import axios from 'axios'
import cookie from 'cookie'

/**
 * Server-side proxy for the staff-only /api/portfolios/* review calls (GET only).
 *
 * Same pattern as /api/backtester: the JWT lives in an httpOnly cookie, so this
 * route attaches it. A visitor with no cookie gets the same 404 Django would
 * give a non-staff user, so nothing hints that the review pages exist.
 */
const NOT_FOUND = { detail: 'Not found.' }

export default async function handler(req, res) {
  if (req.method !== 'GET') {
    res.setHeader('Allow', 'GET')
    return res.status(405).json({ detail: `${req.method} is not supported here.` })
  }

  const cookies = cookie.parse(req.headers.cookie || '')
  const access = cookies.access || false
  if (!access) {
    return res.status(404).json(NOT_FOUND)
  }

  const segments = Array.isArray(req.query.path) ? req.query.path : [req.query.path]
  // Only the staff review routes are reachable, and no path tricks.
  if (segments[0] !== 'review' || segments.some((s) => !s || s === '.' || s === '..' || /[\\/]/.test(s))) {
    return res.status(404).json(NOT_FOUND)
  }
  const url = `${process.env.NEXT_PUBLIC_FINTANK_API_URL}/portfolios/${segments.join('/')}/`

  try {
    const response = await axios({
      method: 'GET',
      url,
      headers: { Authorization: `Bearer ${access}` },
      // Django's status and body go straight through; a 404 must stay a 404.
      validateStatus: () => true,
    })
    if (response.status === 401 || response.status === 403) {
      return res.status(404).json(NOT_FOUND)
    }
    return res.status(response.status).json(response.data)
  } catch (error) {
    const status = error?.response?.status || 502
    return res.status(status).json(error?.response?.data || { detail: 'The review service is unreachable.' })
  }
}
