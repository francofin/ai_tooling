import React, { useEffect, useState } from 'react'
import OrionSprite from '../assets/svg/orion-svg-sprite.svg'

// The icon sprite is ~180 KB of inline SVG. It is already in the JavaScript
// bundle, so mount it in the browser only rather than also sending it in every
// server-rendered page's HTML.
const SvgIcons = () => {
  const [mounted, setMounted] = useState(false)
  useEffect(() => setMounted(true), [])
  if (!mounted) return null
  return (
    <div style={{ position: 'absolute' }}>
      <OrionSprite />
    </div>
  )
}

export default SvgIcons
