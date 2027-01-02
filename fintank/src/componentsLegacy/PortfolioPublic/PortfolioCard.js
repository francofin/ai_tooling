import React from 'react'
import Link from 'next/link'
import { Badge, Card, Col, Row } from 'react-bootstrap'

import { cardFigures, cardLabels } from '@utils/portfolioPublic/public.mjs'

const PortfolioCard = ({ entry, currency }) => {
  const figures = cardFigures(entry, currency)
  const labels = cardLabels(entry)
  const tag = (text) => (text ? `, ${text}` : '')
  const { live } = labels
  return (
    <Card className="h-100 border-0 shadow-sm">
      <Card.Body className="d-flex flex-column">
        <div className="d-flex justify-content-between align-items-start gap-2 mb-2">
          <h2 className="h4 mb-0">{entry.name}</h2>
          {live ? <Badge bg="success">Live</Badge> : <Badge bg="dark">Backtest</Badge>}
        </div>
        {entry.tagline ? <p className="text-muted">{entry.tagline}</p> : null}
        <Row className="g-3 my-2">
          {[
            [`Annualized since inception${tag(labels.annual)} (${currency})`, figures.annual],
            [`Annualized since inception, Benchmark${tag(labels.annual)} (${currency})`, figures.benchmark],
            [`Last 12 months${tag(labels.lastYear)} (${currency})`, figures.lastYear],
          ].map(([label, value]) => (
            <Col xs="4" key={label}>
              <div className="fs-4 fw-bold lh-1">{value}</div>
              <div className="text-muted fs-13px">{label}</div>
            </Col>
          ))}
        </Row>
        <div className="mt-auto pt-3">
          <Link
            href={`/portfolios/${encodeURIComponent(entry.portfolio_id)}`}
            className="btn btn-outline-primary btn-sm"
          >
            View portfolio
          </Link>
          {entry.as_of ? <span className="text-muted fs-13px ms-3">As of {entry.as_of}</span> : null}
        </div>
      </Card.Body>
    </Card>
  )
}

export default PortfolioCard
