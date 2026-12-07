import React, { useMemo } from 'react'
import { Card, Table } from 'react-bootstrap'

import NotInBuild from './NotInBuild'
import { formatPct, formatValue } from './format'

/** Current holdings; score and rank come from universe.json when the build has it. */
const HoldingsTable = ({ holdings, universe }) => {
  const rows = useMemo(() => {
    if (!holdings?.rows) return null
    const bySymbol = new Map((universe?.rows || []).map((row) => [row.symbol, row]))
    return holdings.rows.map((row) => ({
      ...row,
      score: bySymbol.get(row.symbol)?.score,
      rank: bySymbol.get(row.symbol)?.rank,
    }))
  }, [holdings, universe])

  if (!rows) return <NotInBuild title="Holdings" file="holdings.json" />

  return (
    <Card className="border-0 shadow-sm mb-4">
      <Card.Body>
        <h5 className="mb-1">Holdings{holdings.as_of ? ` as of ${holdings.as_of}` : ''}</h5>
        {!universe?.rows ? (
          <p className="text-muted fs-13px">Score and rank are not in this build (universe.json).</p>
        ) : null}
        <div className="table-responsive">
          <Table size="sm" className="align-middle">
            <thead>
              <tr>
                <th>Symbol</th>
                <th>Name</th>
                <th>Country</th>
                <th>Sector</th>
                <th className="text-end">Weight</th>
                <th className="text-end">Score</th>
                <th className="text-end">Rank</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.symbol}>
                  <td>{row.symbol}</td>
                  <td>{row.name}</td>
                  <td>{row.country}</td>
                  <td>{row.sector}</td>
                  <td className="text-end">{formatPct(row.weight)}</td>
                  <td className="text-end">{formatValue(row.score, 3)}</td>
                  <td className="text-end">{formatValue(row.rank, 0)}</td>
                </tr>
              ))}
            </tbody>
          </Table>
        </div>
        {holdings.cash ? (
          <p className="text-muted fs-13px mb-0">
            Cash:{' '}
            {Object.entries(holdings.cash)
              .map(([sleeve, weight]) => `${sleeve} ${formatPct(weight)}`)
              .join(', ')}
          </p>
        ) : null}
      </Card.Body>
    </Card>
  )
}

export default HoldingsTable
