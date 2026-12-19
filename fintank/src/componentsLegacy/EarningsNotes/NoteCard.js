import React, { useEffect, useRef, useState } from 'react'
import { Badge, Card } from 'react-bootstrap'
import photos from '@data/earningsCardPhotos.json'
import { photoFor } from '@utils/earningsNotesPage.mjs'
import { leanBadge, quarterLabel } from '@utils/earningsFormat.mjs'
import { formatCalendarDate } from '@utils/calendarDate.mjs'

const BANNER = { aspectRatio: '16 / 9', objectFit: 'cover', width: '100%', height: 'auto' }
const LOGO_TILE = {
  position: 'absolute',
  left: 16,
  bottom: -24,
  width: 56,
  height: 56,
  borderRadius: 12,
  background: '#fff',
  boxShadow: '0 2px 8px rgba(0, 0, 0, 0.15)',
  display: 'flex',
  alignItems: 'center',
  justifyContent: 'center',
  overflow: 'hidden',
}
const CLAMP_3 = { display: '-webkit-box', WebkitLineClamp: 3, WebkitBoxOrient: 'vertical', overflow: 'hidden' }

// Logo from FMP; when it fails to load, the tile shows the ticker instead.
const Logo = ({ src, symbol, name }) => {
  const [failed, setFailed] = useState(!src)
  const ref = useRef(null)
  // A server-rendered image can fail before React attaches onError: check once mounted.
  useEffect(() => {
    const img = ref.current
    if (img && img.complete && img.naturalWidth === 0) setFailed(true)
  }, [])
  if (failed) {
    return <span className="fw-bold text-dark text-xs text-center px-1">{symbol}</span>
  }
  return (
    // eslint-disable-next-line @next/next/no-img-element -- FMP-hosted logo; no Next image config for that host
    <img
      ref={ref}
      src={src}
      alt={`${name} logo`}
      width={44}
      height={44}
      loading="lazy"
      style={{ objectFit: 'contain' }}
      onError={() => setFailed(true)}
    />
  )
}

const NoteCard = ({ company, eager = false, onOpen }) => {
  const { symbol, name, region, sector, logo, quarter, report_date: reportDate, lean, headline } = company
  const photo = photoFor(symbol, sector, photos)
  const badge = leanBadge(lean)
  const open = () => onOpen(symbol)
  const onKeyDown = (e) => {
    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault()
      open()
    }
  }

  return (
    <Card
      className="border-0 shadow h-100"
      role="button"
      tabIndex={0}
      aria-label={`Read the ${name} earnings note`}
      onClick={open}
      onKeyDown={onKeyDown}
      style={{ cursor: 'pointer' }}
    >
      <div className="note-card-banner position-relative bg-gray-200" style={{ aspectRatio: '16 / 9' }}>
        {photo && (
          // eslint-disable-next-line @next/next/no-img-element -- already card-sized WebP (scripts/earnings_card_photos.py)
          <img
            src={photo}
            alt=""
            width={640}
            height={360}
            loading={eager ? 'eager' : 'lazy'}
            className="card-img-top"
            style={BANNER}
          />
        )}
        <div style={LOGO_TILE}>
          <Logo src={logo} symbol={symbol} name={name} />
        </div>
      </div>
      <Card.Body className="d-flex flex-column pt-5">
        <div className="d-flex justify-content-between align-items-start gap-2 mb-1">
          <h6 className="mb-0">
            {name} <span className="text-muted fw-normal">· {symbol}</span>
          </h6>
          <Badge bg="light" text="dark" className="border">
            {region === 'ca' ? 'CA' : 'US'}
          </Badge>
        </div>
        <p className="text-muted text-sm mb-2">
          {quarterLabel(quarter)}
          {reportDate ? ` · ${formatCalendarDate(reportDate)}` : ''}
        </p>
        <div className="mb-2">
          <Badge bg={badge.variant}>{badge.text}</Badge>
        </div>
        {headline && (
          <p className="text-sm mb-3" style={CLAMP_3}>
            {headline}
          </p>
        )}
        <span className="mt-auto text-primary text-sm fw-bold text-end">Read note →</span>
      </Card.Body>
    </Card>
  )
}

export default NoteCard
