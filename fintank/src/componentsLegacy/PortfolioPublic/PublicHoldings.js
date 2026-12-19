import React, { useMemo } from 'react'
import { Col, Row, Table } from 'react-bootstrap'

import { formatPct } from '@componentsLegacy/Portfolios/format'
import { placeName, weightTotals } from '@utils/portfolioPublic/public.mjs'
import Bars from './Bars'
import LockedCard from './LockedCard'
import Section from './Section'

const PublicHoldings = ({ holdings, subscriber }) => {
  const rows = useMemo(() => [...(holdings?.rows || [])].sort((a, b) => b.weight - a.weight), [holdings])
  const countries = useMemo(() => weightTotals(holdings, 'country').map(([k, v]) => [placeName(k), v]), [holdings])
  const sectors = useMemo(() => weightTotals(holdings, 'sector'), [holdings])
  if (!holdings) return null
  return (
    <Section
      title={`Holdings as of ${holdings.as_of}`}
      subtitle={subscriber ? 'All holdings.' : `The ${rows.length} largest holdings by weight.`}
    >
      <Row>
        <Col md={7}>
          <Table size="sm" className="align-middle">
            <thead>
              <tr>
                <th>Symbol</th>
                <th>Name</th>
                <th className="d-none d-md-table-cell">Country</th>
                <th className="d-none d-md-table-cell">Sector</th>
                <th className="text-end">Weight</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.symbol}>
                  <td>{r.symbol}</td>
                  <td className="wide-cell">
                    {r.name}
                    <div className="d-md-none text-muted fs-13px">
                      {placeName(r.country)} · {r.sector}
                    </div>
                  </td>
                  <td className="d-none d-md-table-cell">{placeName(r.country)}</td>
                  <td className="d-none d-md-table-cell">{r.sector}</td>
                  <td className="text-end">{formatPct(r.weight)}</td>
                </tr>
              ))}
            </tbody>
          </Table>
          {!subscriber ? <LockedCard what="The rest of the holdings" /> : null}
        </Col>
        <Col md={5}>
          <h6>Country</h6>
          <Bars entries={countries} format={formatPct} height={Math.max(130, countries.length * 36)} name="Weight" />
          <h6>Sector</h6>
          <Bars entries={sectors} format={formatPct} height={Math.max(200, sectors.length * 30)} name="Weight" />
        </Col>
      </Row>
    </Section>
  )
}

export default PublicHoldings
