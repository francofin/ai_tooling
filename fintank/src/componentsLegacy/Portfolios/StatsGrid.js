import React from 'react'
import { Card, Table } from 'react-bootstrap'

import NotInBuild from './NotInBuild'
import { formatPct, formatValue, titleCase } from './format'

const SEGMENTS = [
  ['full', 'Full period'],
  ['test', 'Test period'],
  ['live', 'Live'],
]
export const PERCENT_KEYS = new Set(['cagr', 'annualized_volatility', 'max_drawdown', 'total_return'])
const ROW_LABELS = { total_return: 'return since inception' }

export const statCell = (stats, key) => {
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
      if ((value === null || typeof value !== 'object') && !keys.includes(key)) keys.push(key)
    })
  })

  const portfolioYears = portfolio.full?.calendar_year_returns || {}
  const benchmarkYears = benchmark.full?.calendar_year_returns || {}
  const years = Array.from(new Set([...Object.keys(portfolioYears), ...Object.keys(benchmarkYears)])).sort()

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
                  <td className="text-start text-capitalize">{ROW_LABELS[key] || titleCase(key)}</td>
                  {SEGMENTS.map(([segment]) => (
                    <React.Fragment key={segment}>
                      <td>{statCell(portfolio[segment], key)}</td>
                      <td>{statCell(benchmark[segment], key)}</td>
                    </React.Fragment>
                  ))}
                </tr>
              ))}
            </tbody>
          </Table>
        </div>
        {summary?.liveShort ? (
          <p className="text-muted fs-13px mb-0">
            Live results cover less than a year, so the live column shows the return since inception and the worst fall
            only. Per-year figures and ratios for the live period appear once it reaches a year.
          </p>
        ) : null}
        {years.length ? (
          <>
            <h6 className="mt-3">Calendar-year returns ({currency}, full period)</h6>
            <div className="table-responsive">
              <Table size="sm" className="align-middle text-end">
                <thead>
                  <tr>
                    <th className="text-start">Year</th>
                    <th>Portfolio</th>
                    <th>Benchmark</th>
                  </tr>
                </thead>
                <tbody>
                  {years.map((year) => (
                    <tr key={year}>
                      <td className="text-start">{year}</td>
                      <td>{formatPct(portfolioYears[year])}</td>
                      <td>{formatPct(benchmarkYears[year])}</td>
                    </tr>
                  ))}
                </tbody>
              </Table>
            </div>
          </>
        ) : null}
      </Card.Body>
    </Card>
  )
}

export default StatsGrid
