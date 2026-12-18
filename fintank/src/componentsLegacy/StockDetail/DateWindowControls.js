import React from 'react'
import { Button } from 'react-bootstrap'
import IndexRangeSlider from '../Homepage/IndexRangeSlider'
import { DETAIL_PRESETS } from '../../utils/chartPresets.mjs'

/**
 * Period buttons and the date slider for a stock or ETF page. They drive one
 * window shared by the price chart and the momentum panels (`useDateWindow`).
 *
 * @param dates       the page's date labels
 * @param dateWindow  the value returned by `useDateWindow(dates)`
 */
const DateWindowControls = ({ dates, dateWindow }) => (
  <div className="chart-window-controls">
    <div className="chart-window-presets" role="group" aria-label="Period">
      {DETAIL_PRESETS.map((preset) => (
        <Button
          key={preset}
          size="sm"
          variant={dateWindow.activePreset === preset ? 'primary' : 'outline-primary'}
          aria-pressed={dateWindow.activePreset === preset}
          onClick={() => dateWindow.pickPreset(preset)}
        >
          {preset}
        </Button>
      ))}
    </div>
    <IndexRangeSlider labels={dates} range={dateWindow.range} onChange={dateWindow.dragRange} />
  </div>
)

export default DateWindowControls
