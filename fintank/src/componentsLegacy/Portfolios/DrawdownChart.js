import React, { useMemo } from 'react'
import dynamic from 'next/dynamic'
import { Card } from 'react-bootstrap'

import { drawdownSeries } from '@utils/portfolioReview/review.mjs'
import NotInBuild from './NotInBuild'
import { formatPct } from './format'

const ReactApexChart = dynamic(() => import('react-apexcharts'), { ssr: false })

// Drawdown of one segment on its own: the live segment restarts at 1.0, so it gets its own peak.
const segmentPoints = (dates, values, segment, wanted) => {
  const idx = []
  dates.forEach((_, i) => segment[i] === wanted && idx.push(i))
  const dd = drawdownSeries(idx.map((i) => values[i]))
  const points = []
  idx.forEach((i, k) => {
    if (typeof dd[k] === 'number') points.push({ x: new Date(dates[i]).getTime(), y: dd[k] })
  })
  return points
}

const DrawdownChart = ({ performance, currency }) => {
  const series = useMemo(() => {
    const block = performance?.[currency]
    if (!performance?.dates || !block) return []
    const { dates, segment = [] } = performance
    const rows = [
      { name: 'Portfolio (backtest)', data: segmentPoints(dates, block.portfolio || [], segment, 'backtest') },
      { name: 'Benchmark (backtest)', data: segmentPoints(dates, block.benchmark || [], segment, 'backtest') },
    ]
    const live = segmentPoints(dates, block.portfolio || [], segment, 'live')
    if (live.length) {
      rows.push({ name: 'Portfolio (live)', data: live })
      rows.push({ name: 'Benchmark (live)', data: segmentPoints(dates, block.benchmark || [], segment, 'live') })
    }
    return rows
  }, [performance, currency])

  const options = useMemo(
    () => ({
      chart: { type: 'line', height: 260, toolbar: { show: false }, zoom: { enabled: false } },
      stroke: { width: 2, curve: 'straight' },
      colors: ['#0d6efd', '#9aa0a6', '#198754', '#adb5bd'],
      xaxis: { type: 'datetime' },
      yaxis: { labels: { formatter: (v) => formatPct(v, 0) } },
      legend: { position: 'top' },
      tooltip: { x: { format: 'yyyy-MM-dd' }, y: { formatter: (v) => formatPct(v) } },
    }),
    []
  )

  if (!series.some((row) => row.data.length > 0)) return <NotInBuild title="Drawdown" file="performance.json" />

  return (
    <Card className="border-0 shadow-sm mb-4">
      <Card.Body>
        <h5 className="mb-1">Drawdown ({currency})</h5>
        <p className="text-muted fs-13px">Fall from the previous peak. Backtest and live are measured separately.</p>
        <ReactApexChart type="line" height={260} series={series} options={options} />
      </Card.Body>
    </Card>
  )
}

export default DrawdownChart
