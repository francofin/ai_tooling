import React, { useState } from 'react'
import { Button } from 'react-bootstrap'

/**
 * A long description, cut to a few lines below `lg` so the quote and chart are
 * not pushed several screens down. The full text stays in the page for search
 * engines and screen readers; larger screens always show all of it.
 */
const ClampedText = ({ children }) => {
  const [open, setOpen] = useState(false)
  return (
    <>
      <p className={`text-muted fw-light ${open ? '' : 'clamped-text'}`}>{children}</p>
      <Button
        variant="link"
        size="sm"
        className="d-block d-lg-none p-0 mb-3 clamped-text-toggle"
        aria-expanded={open}
        onClick={() => setOpen(!open)}
      >
        {open ? 'Show less' : 'Read more'}
      </Button>
    </>
  )
}

export default ClampedText
