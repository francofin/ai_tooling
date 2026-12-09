import React, { useMemo } from 'react'
import dynamic from 'next/dynamic'
import { Alert, Table } from 'react-bootstrap'

import HeatmapTable from './HeatmapTable'
import { formatPct, formatValue } from './format'

const ReactApexChart = dynamic(() => import('react-apexcharts'), { ssr: false })

const COLORS = ['#0d6efd', '#198754', '#fd7e14', '#6f42c1', '#20c997', '#dc3545', '#6c757d']

const formatBy = (value, format, digits = 3) => {
  if (format === 'pct') return formatPct(value)
  if (format === 'int') return typeof value === 'number' ? String(Math.round(value)) : formatValue(value)
  if (format === 'text') return value === null || value === undefined || value === '' ? '—' : String(value)
  return formatValue(value, Number.isInteger(digits) && digits >= 0 && digits <= 10 ? digits : 3)
}

const Unavailable = ({ kind }) => (
  <p className="text-muted fs-13px">This section cannot be drawn here (kind: {String(kind)})</p>
)

const ViewTable = ({ section }) => {
  const { rows, highlight } = section
  const columns = Array.isArray(section.columns) ? section.columns.filter(Boolean) : null
  if (!columns || !Array.isArray(rows)) return <Unavailable kind={section.kind} />
  const numeric = (format) => format === 'pct' || format === 'num' || format === 'int'
  return (
    <div className="table-responsive">
      <Table size="sm" className="align-middle fs-13px">
        <thead>
          <tr>
            {columns.map((column) => (
              <th key={column.key} className={numeric(column.format) ? 'text-end' : undefined}>
                {column.label ?? column.key}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, index) => (
            <tr
              key={index}
              className={highlight && row?.[highlight.key] === highlight.value ? 'table-primary' : undefined}
            >
              {columns.map((column) => (
                <td key={column.key} className={numeric(column.format) ? 'text-end' : undefined}>
                  {formatBy(row?.[column.key], column.format, column.digits)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </Table>
    </div>
  )
}

const ViewChart = ({ section }) => {
  const { kind, x, format, digits } = section
  const series = Array.isArray(section.series) ? section.series.filter(Boolean) : null
  const valid = Array.isArray(x) && Array.isArray(series)
  const options = useMemo(() => {
    const fmt = (v) => (format === 'pct' ? formatPct(v) : formatValue(v, Number.isInteger(digits) && digits >= 0 && digits <= 10 ? digits : 3))
    return {
      chart: { type: kind === 'lines' ? 'line' : 'bar', height: 280, toolbar: { show: false }, zoom: { enabled: false } },
      colors: COLORS,
      stroke: kind === 'lines' ? { width: 2, curve: 'straight' } : { width: 0 },
      dataLabels: { enabled: false },
      xaxis: { categories: x || [], tickAmount: Math.min((x || []).length, 12) },
      yaxis: { labels: { formatter: fmt } },
      tooltip: { y: { formatter: fmt } },
      legend: { position: 'top', show: (series || []).length > 1 },
    }
  }, [kind, x, series, format, digits])
  if (!valid) return <Unavailable kind={kind} />
  const apexSeries = series.map((item) => ({ name: item.name, data: item.values || [] }))
  return <ReactApexChart type={kind === 'lines' ? 'line' : 'bar'} height={280} series={apexSeries} options={options} />
}

/** Draws one section of a generic diagnostics view by its kind. */
const ViewSection = ({ section }) => {
  if (!section || typeof section !== 'object') return <Unavailable kind="unknown" />
  const { kind, title, caption, warning } = section
  let body
  if (kind === 'table') {
    body = <ViewTable section={section} />
  } else if (kind === 'heatmap') {
    body =
      Array.isArray(section.x) && Array.isArray(section.y) && Array.isArray(section.values) ? (
        <HeatmapTable
          x={section.x}
          y={section.y}
          values={section.values}
          format={section.format}
          digits={Number.isInteger(section.digits) ? section.digits : undefined}
          diverging={Boolean(section.diverging)}
          compact
        />
      ) : (
        <Unavailable kind={kind} />
      )
  } else if (kind === 'lines' || kind === 'bars') {
    body = <ViewChart section={section} />
  } else {
    body = <Unavailable kind={kind} />
  }
  return (
    <div className="mb-4">
      {title ? <h6 className="mb-2">{String(title)}</h6> : null}
      {warning ? <Alert variant="warning">{String(warning)}</Alert> : null}
      {body}
      {caption ? <p className="text-muted fs-13px mt-1">{String(caption)}</p> : null}
    </div>
  )
}

export default ViewSection
