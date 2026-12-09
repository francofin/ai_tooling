import React, { useMemo } from 'react'
import dynamic from 'next/dynamic'
import { Card } from 'react-bootstrap'

import { yearlyRows } from '@utils/portfolioReview/review.mjs'
import { formatPct, formatValue } from './format'

const ReactApexChart = dynamic(() => import('react-apexcharts'), { ssr: false })

const COLORS = ['#0d6efd', '#198754', '#fd7e14', '#6f42c1', '#20c997', '#dc3545', '#6c757d']

/** One bar (or line) series per name over calendar years. `byName` is { name: { year: number } }. */
const YearBars = ({ title, byName, format = 'num', type = 'bar' }) => {
  const { series, years } = useMemo(() => {
    const { years: yearList, rows } = yearlyRows(byName)
    const names = Object.keys(byName || {})
    return {
      years: yearList,
      series: names.map((name) => ({ name, data: rows.map((row) => row[name]) })),
    }
  }, [byName])

  const options = useMemo(() => {
    const fmt = (v) => (format === 'pct' ? formatPct(v) : formatValue(v, 2))
    return {
      chart: { type, height: 260, toolbar: { show: false }, zoom: { enabled: false } },
      colors: COLORS,
      stroke: type === 'line' ? { width: 2, curve: 'straight' } : { width: 0 },
      dataLabels: { enabled: false },
      xaxis: { categories: years },
      yaxis: { labels: { formatter: fmt } },
      tooltip: { y: { formatter: fmt } },
      legend: { position: 'top', show: series.length > 1 },
    }
  }, [years, series.length, format, type])

  if (!series.length || !years.length) return null

  return (
    <Card className="border-0 shadow-sm mb-4">
      <Card.Body>
        <h6 className="mb-2">{title}</h6>
        <ReactApexChart type={type} height={260} series={series} options={options} />
      </Card.Body>
    </Card>
  )
}

export default YearBars
