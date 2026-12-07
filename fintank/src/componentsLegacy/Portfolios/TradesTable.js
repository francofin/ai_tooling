import React, { useMemo } from 'react'
import { Card, Table } from 'react-bootstrap'

import NotInBuild from './NotInBuild'
import { formatPct } from './format'

const keyOf = (row) => `${row.date}|${row.symbol}|${row.action}`

/** The heading names the latest trade date and its segment(s), e.g. "Trades on 2026-12-14 (live)". */
const headingOf = (latest, rows) => {
  if (!latest) return 'Latest trades'
  const segments = [...new Set(rows.map((row) => row.segment).filter(Boolean))]
  return `Trades on ${latest}${segments.length ? ` (${segments.join(', ')})` : ''}`
}

/** The latest trades: the rows on the latest trade date, with the reason merged in from the review file. */
const TradesTable = ({ trades, reasons }) => {
  const { rows, latest } = useMemo(() => {
    if (!trades?.rows) return { rows: null, latest: null }
    const last = trades.rows.reduce((max, row) => (row.date > max ? row.date : max), '')
    const reasonByKey = new Map((reasons?.rows || []).map((row) => [keyOf(row), row.rule]))
    return {
      latest: last,
      rows: trades.rows
        .filter((row) => row.date === last)
        .map((row) => ({ ...row, rule: reasonByKey.get(keyOf(row)) })),
    }
  }, [trades, reasons])

  if (!rows) return <NotInBuild title="Latest trades" file="trades.json" />

  return (
    <Card className="border-0 shadow-sm mb-4">
      <Card.Body>
        <h5 className="mb-1">{headingOf(latest, rows)}</h5>
        {!reasons?.rows ? (
          <p className="text-muted fs-13px">Reasons are not in this build (trade_reasons.json).</p>
        ) : null}
        {rows.length === 0 ? (
          <p className="text-muted mb-0">No trades.</p>
        ) : (
          <div className="table-responsive">
            <Table size="sm" className="align-middle">
              <thead>
                <tr>
                  <th>Date</th>
                  <th>Symbol</th>
                  <th>Action</th>
                  <th className="text-end">Weight before</th>
                  <th className="text-end">Weight after</th>
                  <th>Segment</th>
                  <th>Rule</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={keyOf(row)}>
                    <td>{row.date}</td>
                    <td>{row.symbol}</td>
                    <td>{row.action}</td>
                    <td className="text-end">{formatPct(row.weight_before)}</td>
                    <td className="text-end">{formatPct(row.weight_after)}</td>
                    <td>{row.segment}</td>
                    <td>{row.rule || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </Table>
          </div>
        )}
      </Card.Body>
    </Card>
  )
}

export default TradesTable
