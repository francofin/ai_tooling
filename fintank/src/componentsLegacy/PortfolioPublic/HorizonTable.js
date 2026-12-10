import React from 'react'
import { ButtonGroup, Table, ToggleButton } from 'react-bootstrap'

import { HORIZONS } from '@utils/portfolioPublic/public.mjs'

const pct = (v) => (typeof v === 'number' ? `${v >= 0 ? '+' : ''}${(v * 100).toFixed(1)}%` : '—')

const HorizonTable = ({ rows, horizon, onChange, currency }) => {
  const byHorizon = Object.fromEntries(rows.map((r) => [r.h, r]))
  const shown = HORIZONS.filter((h) => byHorizon[h])
  return (
    <>
      <div className="table-responsive">
        <Table size="sm" className="align-middle mb-2">
          <thead>
            <tr>
              <th />
              {shown.map((h) => (
                <th key={h} className="text-end">
                  {h}
                  {byHorizon[h].mixed ? <div className="fw-normal text-muted fs-13px">includes backtest</div> : null}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>Portfolio ({currency})</td>
              {shown.map((h) => (
                <td key={h} className="text-end fw-semibold">
                  {pct(byHorizon[h].portfolio)}
                </td>
              ))}
            </tr>
            <tr>
              <td>Benchmark</td>
              {shown.map((h) => (
                <td key={h} className="text-end text-muted">
                  {pct(byHorizon[h].benchmark)}
                </td>
              ))}
            </tr>
            <tr>
              <td>Difference</td>
              {shown.map((h) => {
                const d = byHorizon[h].difference
                return (
                  <td
                    key={h}
                    className={`text-end ${typeof d !== 'number' ? 'text-muted' : d >= 0 ? 'text-success' : 'text-danger'}`}
                  >
                    {pct(d)}
                  </td>
                )
              })}
            </tr>
          </tbody>
        </Table>
      </div>
      <ButtonGroup size="sm" className="mb-3">
        {shown.map((h) => (
          <ToggleButton
            key={h}
            id={`h-${h}`}
            type="radio"
            variant="outline-dark"
            name="horizon"
            value={h}
            checked={horizon === h}
            onChange={() => onChange(h)}
          >
            {h}
          </ToggleButton>
        ))}
      </ButtonGroup>
    </>
  )
}

export default HorizonTable
