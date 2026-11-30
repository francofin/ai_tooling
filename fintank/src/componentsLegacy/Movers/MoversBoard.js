import React from "react"
import Link from "next/link"
import { Row, Col, Table } from "react-bootstrap"
import { fmtPct, fmtVolume, SIZE_LABELS } from "../../utils/movers/format.mjs"

const MoverTable = ({ title, rows, n, emptyText }) => {
  const shown = (rows ?? []).slice(0, n)
  return (
    <div className="mb-4">
      <h4 className="h6 text-uppercase text-muted">{title}</h4>
      {shown.length === 0 ? (
        <p className="text-muted mb-0">{emptyText}</p>
      ) : (
        <Table responsive size="sm" className="mb-0 align-middle">
          <thead>
            <tr>
              <th>Symbol</th>
              <th>Name</th>
              <th className="text-end">Price</th>
              <th className="text-end">Change</th>
              <th className="text-end">Volume</th>
            </tr>
          </thead>
          <tbody>
            {shown.map((row) => (
              <tr key={row.symbol}>
                <td>
                  <Link href={`/stock-data/${encodeURIComponent(row.symbol)}`}>{row.symbol}</Link>
                </td>
                <td>{row.name}</td>
                <td className="text-end">
                  {row.close === null || row.close === undefined
                    ? "—"
                    : Number(row.close).toFixed(2)}
                </td>
                <td
                  className={`text-end ${Number(row.change_pct) >= 0 ? "text-success" : "text-danger"}`}
                >
                  {fmtPct(row.change_pct)}
                </td>
                <td className="text-end">{fmtVolume(row.volume)}</td>
              </tr>
            ))}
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
      {["large", "small"].map((size) => (
        <div key={size} className="mb-4">
          <h3 className="h5 mb-3">{labels[size]}</h3>
          <Row>
            <Col lg={6}>
              <MoverTable
                title="Gainers"
                rows={payload?.lists?.[size]?.gainers}
                n={n}
                emptyText="No gainers today."
              />
            </Col>
            <Col lg={6}>
              <MoverTable
                title="Losers"
                rows={payload?.lists?.[size]?.losers}
                n={n}
                emptyText="No losers today."
              />
            </Col>
          </Row>
        </div>
      ))}
    </>
  )
}

export default MoversBoard
