import React from 'react'
import { Card, Table } from 'react-bootstrap'

import NotInBuild from './NotInBuild'
import { formatPct, formatValue, titleCase } from './format'

const SEGMENTS = [
  ['full', 'Full period'],
  ['test', 'Test period'],
  ['live', 'Live'],
]
const PERCENT_KEYS = new Set(['cagr', 'annualized_volatility', 'max_drawdown'])

const cell = (stats, key) => {
  if (!stats) return '—'
  return PERCENT_KEYS.has(key) ? formatPct(stats[key]) : formatValue(stats[key])
}

const StatsGrid = ({ summary, currency }) => {
  const portfolio = summary?.stats?.[currency]
  if (!portfolio) return <NotInBuild title="Statistics" file="summary.json" />
  const benchmark = summary?.benchmark?.stats?.[currency] || {}

  // Scalar statistics only, taken from whatever the file carries.
  const keys = []
  SEGMENTS.forEach(([segment]) => {
    Object.entries(portfolio[segment] || {}).forEach(([key, value]) => {
      if (typeof value !== 'object' && !keys.includes(key)) keys.push(key)
    })
  })

  return (
    <Card className="border-0 shadow-sm mb-4">
      <Card.Body>
        <h5 className="mb-1">Statistics ({currency})</h5>
        <p className="text-muted fs-13px">Benchmark: {summary?.benchmark?.name || '—'}</p>
        <div className="table-responsive">
          <Table size="sm" className="align-middle text-end">
            <thead>
              <tr>
                <th className="text-start" rowSpan={2} />
                {SEGMENTS.map(([segment, label]) => (
                  <th key={segment} colSpan={2} className="text-center">
                    {label}
                  </th>
                ))}
              </tr>
              <tr>
                {SEGMENTS.map(([segment]) => (
                  <React.Fragment key={segment}>
                    <th>Portfolio</th>
                    <th>Benchmark</th>
                  </React.Fragment>
                ))}
              </tr>
            </thead>
            <tbody>
              {keys.map((key) => (
                <tr key={key}>
                  <td className="text-start text-capitalize">{titleCase(key)}</td>
                  {SEGMENTS.map(([segment]) => (
                    <React.Fragment key={segment}>
                      <td>{cell(portfolio[segment], key)}</td>
                      <td>{cell(benchmark[segment], key)}</td>
                    </React.Fragment>
                  ))}
                </tr>
              ))}
            </tbody>
          </Table>
        </div>
      </Card.Body>
    </Card>
  )
}

export default StatsGrid
