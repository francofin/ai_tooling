import React from 'react'
import Link from 'next/link'
import { Col, Row } from 'react-bootstrap'
import { useStockBiggestDays } from '@hooks/useMovers'
import { fmtPct, NO_REASON_COPY } from '@utils/movers/format.mjs'

const DayList = ({ title, days, market }) => (
  <Col md={6} className="mb-3 mb-md-0">
    <h6 className="mb-2">{title}</h6>
    <ul className="list-unstyled mb-0">
      {days.map((d) => (
        <li key={d.date} className="d-flex justify-content-between">
          <Link href={`/movers?date=${d.date}&market=${market}`}>{d.date}</Link>
          <span className={d.change_pct >= 0 ? 'text-success' : 'text-danger'}>{fmtPct(d.change_pct)}</span>
        </li>
      ))}
    </ul>
  </Col>
)

const BiggestDays = ({ symbol }) => {
  const { data, error, isLoading } = useStockBiggestDays(symbol)

  // Loading, 404 (not a member), any other error and empty lists all hide the panel.
  if (isLoading || error || !data) return null
  const best = data.best || []
  const worst = data.worst || []
  if (!best.length && !worst.length) return null

  return (
    <div className="text-block">
      <h4 className="mb-3">Biggest days, past year</h4>
      <div className="border rounded p-3">
        <Row>
          <DayList title="Best 10" days={best.slice(0, 10)} market={data.market} />
          <DayList title="Worst 10" days={worst.slice(0, 10)} market={data.market} />
        </Row>
      </div>
      <p className="text-muted text-xs mt-2 mb-0">{NO_REASON_COPY}</p>
    </div>
  )
}

export default BiggestDays
