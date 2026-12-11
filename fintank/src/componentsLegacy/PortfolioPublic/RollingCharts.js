import React, { useMemo, useState } from 'react'
import dynamic from 'next/dynamic'
import { ButtonGroup, Col, Row, ToggleButton } from 'react-bootstrap'

import { formatPct } from '@componentsLegacy/Portfolios/format'
import { WINDOWS, rolling } from '@utils/portfolioPublic/public.mjs'
import Section from './Section'

const ReactApexChart = dynamic(() => import('react-apexcharts'), { ssr: false })

const chartOptions = (title) => ({
  chart: { type: 'line', toolbar: { show: false }, zoom: { enabled: false }, animations: { enabled: false } },
  stroke: { width: 1.5, curve: 'straight' },
  colors: ['#0d6efd', '#9aa0a6'],
  xaxis: { type: 'datetime' },
  yaxis: { labels: { formatter: (v) => formatPct(v, 0) } },
  tooltip: { x: { format: 'yyyy-MM-dd' }, y: { formatter: (v) => formatPct(v) } },
  legend: { position: 'top' },
  title: { text: title, style: { fontSize: '13px' } },
  annotations: { yaxis: [{ y: 0, borderColor: '#adb5bd' }] },
})

/** `flat` is the flat performance (CAD/USD arrays); `benchSeries` is aligned to its dates. */
const RollingCharts = ({ flat, benchSeries, currency }) => {
  const [days, setDays] = useState(252)
  const { ret, vol } = useMemo(() => {
    if (!flat?.dates?.length) return { ret: [], vol: [] }
    const p = rolling(flat.dates, flat[currency] || [], flat.segment || [], days)
    const b = benchSeries?.[currency]
      ? rolling(
          flat.dates,
          benchSeries[currency],
          flat.dates.map(() => 'backtest'),
          days,
        )
      : { ret: [], vol: [] }
    return {
      ret: [
        { name: 'Portfolio', data: p.ret },
        { name: 'Benchmark', data: b.ret },
      ],
      vol: [
        { name: 'Portfolio', data: p.vol },
        { name: 'Benchmark', data: b.vol },
      ],
    }
  }, [flat, benchSeries, currency, days])

  if (!ret.length || !ret[0].data.length) return null
  const label = WINDOWS.find(([, d]) => d === days)?.[0]
  return (
    <Section
      title={`Rolling ${label.toLowerCase()} return and volatility (${currency})`}
      subtitle="Each point looks back over the window ending that day. Returns over a year are shown per year; volatility is per year."
    >
      <ButtonGroup size="sm" className="mb-2">
        {WINDOWS.map(([name, d]) => (
          <ToggleButton
            key={d}
            id={`w-${d}`}
            type="radio"
            variant="outline-dark"
            name="window"
            value={d}
            checked={days === d}
            onChange={() => setDays(d)}
          >
            {name}
          </ToggleButton>
        ))}
      </ButtonGroup>
      <Row>
        <Col md={6}>
          <ReactApexChart type="line" height={280} series={ret} options={chartOptions('Return')} />
        </Col>
        <Col md={6}>
          <ReactApexChart type="line" height={280} series={vol} options={chartOptions('Volatility')} />
        </Col>
      </Row>
    </Section>
  )
}

export default RollingCharts
