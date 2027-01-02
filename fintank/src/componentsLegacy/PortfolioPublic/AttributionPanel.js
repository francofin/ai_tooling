import React, { useMemo, useState } from 'react'
import { Col, Row, Table } from 'react-bootstrap'

import { contributors, horizonRows, placeName } from '@utils/portfolioPublic/public.mjs'
import Bars from './Bars'
import HorizonTable from './HorizonTable'
import Section from './Section'

const pct = (v) => `${v >= 0 ? '+' : ''}${(v * 100).toFixed(1)}%`

const ContributorTable = ({ rows, title }) => (
  <>
    <h6 className="mt-2">{title}</h6>
    <Table size="sm" className="align-middle">
      <tbody>
        {rows.map((r) => (
          <tr key={r.symbol}>
            <td className="fw-semibold">{r.symbol}</td>
            <td className="wide-cell">
              {r.name}
              <div className="d-md-none text-muted fs-13px">
                {placeName(r.country)} · {r.sector}
              </div>
            </td>
            <td className="d-none d-md-table-cell text-muted fs-13px">
              {placeName(r.country)} · {r.sector}
            </td>
            <td className={`text-end text-nowrap ${r.contrib >= 0 ? 'text-success' : 'text-danger'}`}>
              {pct(r.contrib)}
            </td>
          </tr>
        ))}
      </tbody>
    </Table>
  </>
)

const AttributionPanel = ({ attribution, flat, benchSeries, currency, subscriber }) => {
  const [horizon, setHorizon] = useState('1Y')
  const rows = useMemo(
    () => horizonRows(attribution, flat, benchSeries, attribution?.as_of, currency),
    [attribution, flat, benchSeries, currency],
  )
  const chosen = rows.find((r) => r.h === horizon) ? horizon : rows[0]?.h
  const block = attribution?.horizons?.[chosen]
  const part = block?.[currency]
  const { top, bottom } = useMemo(() => contributors(part?.holdings, subscriber ? 8 : 5), [part, subscriber])
  if (!rows.length || !block || !part) return null

  const countries = Object.entries(part.country || {}).map(([k, v]) => [placeName(k), v])
  const sectors = Object.entries(part.sector || {})
  return (
    <Section
      title="Returns and attribution"
      subtitle={`Returns for 2 years and longer are per year (annualized). Attribution below: ${chosen} from ${block.start}, as total contribution to return in % (not per year), approximate, in ${currency}.`}
    >
      <HorizonTable rows={rows} horizon={chosen} onChange={setHorizon} currency={currency} />
      <Row>
        <Col md={4}>
          <h6>By country</h6>
          <Bars entries={countries} format={pct} height={160} name="Contribution" />
        </Col>
        <Col md={8}>
          <h6>By sector</h6>
          <Bars entries={sectors} format={pct} height={320} name="Contribution" />
        </Col>
      </Row>
      <Row>
        <Col md={6}>
          <ContributorTable title="Top contributors" rows={top} />
        </Col>
        <Col md={6}>
          <ContributorTable title="Top detractors" rows={bottom} />
        </Col>
      </Row>
      {attribution?.method ? (
        <p className="text-muted fs-13px mb-0">Attribution method: {attribution.method}.</p>
      ) : null}
    </Section>
  )
}

export default AttributionPanel
