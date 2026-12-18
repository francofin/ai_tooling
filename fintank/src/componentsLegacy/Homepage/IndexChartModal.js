import React, { useEffect, useMemo, useState } from 'react'
import { Button, Modal } from 'react-bootstrap'
import IndexChartView from './IndexChartView'
import IndexRangeSlider from './IndexRangeSlider'
import { sliceChartData } from '../../utils/chartRange'
import { PRESETS, presetRange, fitZoomAxes } from '../../utils/chartPresets.mjs'

/**
 * A homepage index chart, opened large, with period buttons and a date slider.
 *
 * It draws the data the card already fetched: nothing is requested again. The
 * window always opens on the full history, so a range picked last time never
 * carries over to the next opening or to another index.
 */
const IndexChartModal = ({ show, onHide, chartData, chartOptions, indexName, chartType = 'bar' }) => {
  const labels = chartData?.labels ?? []
  const [range, setRange] = useState(null)
  const [activePreset, setActivePreset] = useState('All')

  useEffect(() => {
    if (!show) return
    setRange(presetRange(labels, 'All'))
    setActivePreset('All')
    // Reset only when the pop-up opens or the series itself changes.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [show, labels.length])

  const visible = useMemo(() => sliceChartData(chartData, range), [chartData, range])
  // Fit both axes to the window: price near the data, volume in the bottom third.
  const visibleVolumes = visible.datasets.find((d) => d.yAxisID === 'yVolume')?.data
  const options = useMemo(() => fitZoomAxes(chartOptions, visibleVolumes), [chartOptions, visibleVolumes])

  const pickPreset = (preset) => {
    setRange(presetRange(labels, preset))
    setActivePreset(preset)
  }

  // A dragged window no longer matches any button.
  const dragRange = (next) => {
    setRange(next)
    setActivePreset(null)
  }

  // Read on each render while open; the pop-up is client-only, so `window` exists.
  const height = show ? Math.round(window.innerHeight * 0.6) : 360

  return (
    <Modal show={show} onHide={onHide} centered dialogClassName="index-chart-modal">
      <Modal.Header closeButton>
        <Modal.Title>{indexName}</Modal.Title>
      </Modal.Header>
      <Modal.Body>
        <div className="index-chart-modal-presets" role="group" aria-label="Period">
          {PRESETS.map((preset) => (
            <Button
              key={preset}
              size="sm"
              variant={activePreset === preset ? 'primary' : 'outline-primary'}
              aria-pressed={activePreset === preset}
              onClick={() => pickPreset(preset)}
            >
              {preset}
            </Button>
          ))}
        </div>
        <IndexChartView
          chartData={visible}
          chartOptions={options}
          indexName={indexName}
          loading={false}
          chartType={chartType}
          height={height}
        />
        <IndexRangeSlider labels={labels} range={range} onChange={dragRange} />
      </Modal.Body>
    </Modal>
  )
}

export default IndexChartModal
