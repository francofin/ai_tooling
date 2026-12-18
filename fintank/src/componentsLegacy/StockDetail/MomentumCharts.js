import React from 'react'
import { Line } from 'react-chartjs-2'
import { Row, Col } from 'react-bootstrap'
import { useAvailableSeries } from '@hooks/useAvailableSeries'
import { SERIES_COLORS, lineDataset, baseOptions, asPercent, asRatio } from './chartTheme'
import { sliceWindow } from '../../utils/chartPresets.mjs'

/**
 * Each panel is its own chart on its own axis. Returns, ratios and
 * return-to-risk share no scale, so combining them would mean a second y-axis
 * -- which makes the crossings between series meaningless.
 */
const PANELS = [
  {
    title: 'Rolling Returns',
    format: asPercent,
    series: [
      { key: '30_day_returns', label: '30-day return' },
      { key: '60_day_returns', label: '60-day return' },
    ],
  },
  {
    title: 'Up / Down Day Ratio',
    format: asRatio,
    series: [
      { key: 'up_down_days_30', label: '30-day ratio' },
      { key: 'up_down_days_60', label: '60-day ratio' },
    ],
  },
  {
    title: 'Return to Risk',
    format: asRatio,
    series: [
      { key: '30_day_return_to_risk', label: '30-day' },
      { key: '60_day_return_to_risk', label: '60-day' },
    ],
  },
  {
    title: 'Volatility',
    format: asPercent,
    series: [
      { key: '30_day_volatility', label: '30-day volatility' },
      { key: '60_day_volatility', label: '60-day volatility' },
    ],
  },
]

const MomentumPanel = ({ dates, series, panel, range }) => {
  const availableKeys = useAvailableSeries(
    series,
    panel.series.map((s) => s.key),
  )
  const shown = panel.series.filter((s) => availableKeys.includes(s.key))

  if (shown.length === 0) return null

  const data = {
    labels: sliceWindow(dates, range),
    datasets: shown.map((s, i) => lineDataset(s.label, sliceWindow(series[s.key], range), SERIES_COLORS[i])),
  }

  return (
    <Col lg="6" className="mb-4">
      <h6 className="mb-2">{panel.title}</h6>
      <div style={{ height: '240px' }}>
        <Line options={baseOptions({ valueFormat: panel.format })} data={data} />
      </div>
    </Col>
  )
}

/**
 * @param range  optional `[start, end]` date window shared with the price chart
 *               (default: all history). Which panels and series show is decided
 *               on the full history, so zooming never adds or drops a panel.
 */
const MomentumCharts = ({ dates, series, range = null }) => {
  const panels = PANELS.filter((panel) =>
    panel.series.some((s) => Array.isArray(series[s.key]) && series[s.key].some((v) => v !== null)),
  )

  if (panels.length === 0) return null

  // The controls sit under the price chart, well above this section, so say
  // why these panels show less than the full history.
  const last = (dates?.length ?? 0) - 1
  const narrowed = range && last > 0 && (range[0] > 0 || range[1] < last)

  return (
    <div className="text-block">
      <h4 className={narrowed ? 'mb-1' : 'mb-4'}>Momentum &amp; Risk</h4>
      {narrowed && (
        <p className="text-muted text-sm mb-3">
          Showing {dates[range[0]]} → {dates[range[1]]}, the period picked under the price chart.
        </p>
      )}
      <Row>
        {panels.map((panel) => (
          <MomentumPanel key={panel.title} dates={dates} series={series} panel={panel} range={range} />
        ))}
      </Row>
    </div>
  )
}

export default MomentumCharts
