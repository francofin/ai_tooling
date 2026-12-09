import React, { useMemo } from 'react'
import dynamic from 'next/dynamic'
import { Card } from 'react-bootstrap'

import NotInBuild from './NotInBuild'

const ReactApexChart = dynamic(() => import('react-apexcharts'), { ssr: false })

const toPoints = (dates, values, segment, wanted) => {
  const points = []
  dates.forEach((date, i) => {
    if (segment[i] === wanted && typeof values[i] === 'number') {
      points.push({ x: new Date(date).getTime(), y: values[i] })
    }
  })
  return points
}

/**
 * Portfolio vs benchmark growth. The live segment restarts at 1.0 at inception,
 * so backtest and live are separate lines, never one continuous series.
 */
const PerformanceChart = ({ performance, summary, currency }) => {
  const series = useMemo(() => {
    const block = performance?.[currency]
    if (!performance?.dates || !block) return []
    const { dates, segment = [] } = performance
    const rows = [
      { name: 'Portfolio (backtest)', data: toPoints(dates, block.portfolio || [], segment, 'backtest') },
      { name: 'Benchmark (backtest)', data: toPoints(dates, block.benchmark || [], segment, 'backtest') },
    ]
    const livePortfolio = toPoints(dates, block.portfolio || [], segment, 'live')
    if (livePortfolio.length) {
      rows.push({ name: 'Portfolio (live)', data: livePortfolio })
      rows.push({ name: 'Benchmark (live)', data: toPoints(dates, block.benchmark || [], segment, 'live') })
    }
    return rows
  }, [performance, currency])

  const options = useMemo(() => {
    const testStart = summary?.test_period_start
    return {
      chart: { type: 'line', height: 380, toolbar: { show: false }, zoom: { enabled: false } },
      stroke: { width: 2, curve: 'straight' },
      colors: ['#0d6efd', '#9aa0a6', '#198754', '#adb5bd'],
      xaxis: { type: 'datetime' },
      yaxis: { labels: { formatter: (v) => (typeof v === 'number' ? v.toFixed(2) : v) } },
      legend: { position: 'top' },
      tooltip: { x: { format: 'yyyy-MM-dd' } },
      annotations: testStart
        ? {
            xaxis: [
              {
                x: new Date(testStart).getTime(),
                borderColor: '#dc3545',
                strokeDashArray: 4,
                label: { text: 'Test period starts', style: { fontSize: '10px', background: '#f8d7da' } },
              },
            ],
          }
        : {},
    }
  }, [summary])

  if (!series.length) return <NotInBuild title="Performance" file="performance.json" />

  return (
    <Card className="border-0 shadow-sm mb-4">
      <Card.Body>
        <h5 className="mb-1">Growth of 1 ({currency})</h5>
        <p className="text-muted fs-13px">
          Backtest and live are drawn separately; the live line restarts at 1.0 at inception.
        </p>
        <ReactApexChart type="line" height={380} series={series} options={options} />
      </Card.Body>
    </Card>
  )
}

export default PerformanceChart
