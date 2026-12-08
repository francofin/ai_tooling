import React, { useMemo } from 'react'
import { Table } from 'react-bootstrap'

import { finiteRange, heatColor } from '@utils/portfolioReview/review.mjs'
import { formatPct, formatValue } from './format'

const formatCell = (value, format, digits = 3) => {
  if (typeof value !== 'number') return '—'
  return format === 'pct' ? formatPct(value) : formatValue(value, digits)
}

/**
 * Generic heatmap as an HTML table: `values` has one row per `y` entry and one column per `x` entry.
 * Null cells are grey and ignored by the colour scale.
 */
const HeatmapTable = ({ x = [], y = [], values = [], format, digits = 3, diverging = false, xLabel, yLabel, compact = false }) => {
  const { min, max } = useMemo(() => finiteRange(values), [values])

  return (
    <div className="table-responsive">
      <Table
        size="sm"
        bordered
        className="align-middle text-center mb-1"
        style={{ fontSize: compact ? 11 : 13 }}
      >
        <thead>
          <tr>
            <th className="text-start text-muted fw-normal">
              {yLabel ? `${yLabel} ↓` : ''} {xLabel ? `${xLabel} →` : ''}
            </th>
            {x.map((label) => (
              <th key={String(label)}>{formatValue(label, 3)}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {y.map((label, rowIndex) => (
            <tr key={String(label)}>
              <th className="text-start">{formatValue(label, 3)}</th>
              {x.map((xLabelValue, colIndex) => {
                const value = values[rowIndex]?.[colIndex]
                const background = heatColor(value, min, max, diverging)
                return (
                  <td key={String(xLabelValue)} style={{ backgroundColor: background }}>
                    {formatCell(value, format, digits)}
                  </td>
                )
              })}
            </tr>
          ))}
        </tbody>
      </Table>
    </div>
  )
}

export default HeatmapTable
