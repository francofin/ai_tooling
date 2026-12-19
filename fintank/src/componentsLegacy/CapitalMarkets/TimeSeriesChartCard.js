import React, { useMemo, useState } from 'react'
import { Button, Col } from 'react-bootstrap'
import TrendLine from '@componentsLegacy/TrendLine'
import FrequencySelect from './FrequencySelect'
import { buildLineChart } from '@utils/capitalMarkets/chartBuilders'
import { indexLineOptions } from '@utils/capitalMarkets/chartOptions'
import { describeSeries } from '@utils/capitalMarkets/spreadNarrative.mjs'

// Phones show this many bullets (what it shows, latest reading) until opened.
const PHONE_BULLETS = 2

/**
 * One titled chart: heading, bullet-point commentary written from the series
 * on screen (see spreadNarrative.mjs), an optional frequency selector, and the
 * line itself. Replaces 33 hand-written copies of this markup.
 */
const TimeSeriesChartCard = ({ id, title, narrative, label, color, series, frequency, onFrequencyChange }) => {
  const [open, setOpen] = useState(false)
  const bullets = useMemo(() => describeSeries(narrative, series, frequency), [narrative, series, frequency])
  const chart = useMemo(() => buildLineChart({ series, label, color }), [series, label, color])

  return (
    <Col lg="6">
      <div>
        <h3 className="mb-3">{title}</h3>
        {bullets.length > 0 && (
          <ul className="text-muted fw-light ps-3 mb-2 mb-md-3">
            {bullets.map((bullet, i) => (
              <li key={bullet.label} className={`mb-1 ${!open && i >= PHONE_BULLETS ? 'phone-folded' : ''}`}>
                <span className="fw-normal">{bullet.label}:</span> {bullet.text}
              </li>
            ))}
          </ul>
        )}
        {bullets.length > PHONE_BULLETS && (
          <Button
            variant="link"
            size="sm"
            className="d-block d-md-none p-0 mb-3 clamped-text-toggle"
            aria-expanded={open}
            aria-label={`${open ? 'Show less' : 'Read more'} about ${title}`}
            onClick={() => setOpen(!open)}
          >
            {open ? 'Show less' : 'Read more'}
          </Button>
        )}
      </div>
      {onFrequencyChange && <FrequencySelect id={`frequency-${id}`} value={frequency} onChange={onFrequencyChange} />}
      <TrendLine options={indexLineOptions} data={chart} />
    </Col>
  )
}

export default TimeSeriesChartCard
