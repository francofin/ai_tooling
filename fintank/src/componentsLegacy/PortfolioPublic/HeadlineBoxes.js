import React from 'react'
import { Card, Col, Row } from 'react-bootstrap'

import { formatPct } from '@componentsLegacy/Portfolios/format'

const HeadlineBoxes = ({ summary, currency }) => {
  const headline = summary?.stats?.[currency]?.full || {}
  const boxes = [
    [`Sharpe (${currency}), backtest`, typeof headline.sharpe === 'number' ? headline.sharpe.toFixed(2) : '—'],
    [`Worst fall (${currency}), backtest`, formatPct(headline.max_drawdown)],
    ['Since', summary?.backtest_start || '—'],
  ]
  return (
    <Row className="mb-3">
      {boxes.map(([label, value]) => (
        <Col xs={6} md={4} key={label}>
          <Card className="border-0 shadow-sm mb-2">
            <Card.Body className="py-2">
              <div className="text-muted fs-13px">{label}</div>
              <div className="fs-4 fw-semibold">{value}</div>
            </Card.Body>
          </Card>
        </Col>
      ))}
    </Row>
  )
}

export default HeadlineBoxes
