import React from 'react'
import Link from 'next/link'

const LockedCard = ({ what }) => (
  <div className="text-center py-4 bg-light rounded mb-2">
    <p className="mb-1 fw-semibold">{what}</p>
    <p className="text-muted fs-13px mb-0">
      Available to subscribers. <Link href="/subscription">See the plans</Link>
    </p>
  </div>
)

export default LockedCard
