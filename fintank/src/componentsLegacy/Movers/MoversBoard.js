import React from 'react'
import Link from 'next/link'
import { Row, Col, Table } from 'react-bootstrap'
import { fmtName, fmtPct, fmtVolume, SIZE_LABELS } from '../../utils/movers/format.mjs'

const MoverTable = ({ title, rows, n, emptyText, direction }) => {
  const shown = (rows ?? []).slice(0, n)
  return (
    <div className="card border-0 shadow-sm mover-card mb-4">
      <h4 className="mover-card-head mb-0">
        <span className={`mover-dot ${direction}`} aria-hidden="true" />
        {title}
      </h4>
      {shown.length === 0 ? (
        <p className="mover-empty">{emptyText}</p>
      ) : (
        <Table responsive className="mover-table align-middle">
          <thead>
            <tr>
              <th>Symbol</th>
              <th className="d-none d-md-table-cell">Name</th>
              <th className="text-end">Price</th>
              <th className="text-end">Change</th>
              <th className="text-end">Volume</th>
            </tr>
          </thead>
          <tbody>
            {shown.map((row) => {
              const name = fmtName(row.name, row.symbol)
              return (
                <tr key={row.symbol}>
                  <td className="mover-symbol">
                    <Link href={`/stock-data/${encodeURIComponent(row.symbol)}`}>{row.symbol}</Link>
                    <div className="mover-name-below d-md-none">{name}</div>
                  </td>
                  <td className="mover-name d-none d-md-table-cell" title={name}>
                    {name}
                  </td>
                  <td className="text-end mover-num">
                    {row.close === null || row.close === undefined ? '—' : Number(row.close).toFixed(2)}
                  </td>
                  <td
                    className={`text-end mover-num mover-change ${Number(row.change_pct) >= 0 ? 'text-success' : 'text-danger'}`}
                  >
                    {fmtPct(row.change_pct)}
                  </td>
                  <td className="text-end mover-num">{fmtVolume(row.volume)}</td>
                </tr>
              )
            })}
          </tbody>
        </Table>
      )}
    </div>
  )
}

const MoversBoard = ({ payload, n, market }) => {
  const labels = SIZE_LABELS[market] ?? {}
  return (
    <>
      {['large', 'small'].map((size) => (
        <div key={size} className="mb-4">
          <h3 className="h5 mb-3">{labels[size]}</h3>
          <Row>
            <Col lg={6}>
              <MoverTable
                title="Gainers"
                rows={payload?.lists?.[size]?.gainers}
                n={n}
                emptyText="No gainers today."
                direction="up"
              />
            </Col>
            <Col lg={6}>
              <MoverTable
                title="Losers"
                rows={payload?.lists?.[size]?.losers}
                n={n}
                emptyText="No losers today."
                direction="down"
              />
            </Col>
          </Row>
        </div>
      ))}
    </>
  )
}

export default MoversBoard
