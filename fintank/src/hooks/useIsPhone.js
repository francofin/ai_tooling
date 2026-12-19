import { useEffect, useState } from 'react'

// Bootstrap's `md` breakpoint, the same line the phone rules in `_mobile.scss` use.
const PHONE_QUERY = '(max-width: 767.98px)'

/**
 * True on phone-width screens. Prefer CSS; use this only where the content
 * itself differs. It is false on the server and the first client render, so
 * both produce the same markup and hydration holds.
 */
export const useIsPhone = () => {
  const [isPhone, setIsPhone] = useState(false)
  useEffect(() => {
    const query = window.matchMedia(PHONE_QUERY)
    const update = () => setIsPhone(query.matches)
    update()
    query.addEventListener('change', update)
    return () => query.removeEventListener('change', update)
  }, [])
  return isPhone
}
