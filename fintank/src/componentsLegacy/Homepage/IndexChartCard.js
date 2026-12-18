import React, { useState } from 'react'
import IndexChartView from './IndexChartView'
import IndexChartModal from './IndexChartModal'
import { useIndexCharter } from '../../hooks/useIndexChart'

const ExpandIcon = () => (
  <svg
    className="index-chart-card-expand"
    aria-hidden="true"
    width="16"
    height="16"
    viewBox="0 0 16 16"
    fill="none"
    stroke="currentColor"
    strokeWidth="1.5"
    strokeLinecap="round"
    strokeLinejoin="round"
  >
    <path d="M10 2h4v4M6 14H2v-4M14 2 9 7M2 14l5-5" />
  </svg>
)

/**
 * One index chart, fetching its own data. Used by the homepage grid.
 *
 * Once loaded, the card opens the chart large in `IndexChartModal`, on a click
 * or on Enter/Space. While loading it is not interactive, so it cannot open an
 * empty pop-up.
 *
 * Callers that need to transform the series before it is drawn should use
 * `useIndexCharter` with `IndexChartView` directly instead.
 */
const IndexChartCard = ({ index, chartType = 'bar' }) => {
  const { chartData, chartOptions, indexName, loading } = useIndexCharter(index)
  const [open, setOpen] = useState(false)
  const ready = !loading && Boolean(chartOptions)

  const view = (
    <IndexChartView
      chartData={chartData}
      chartOptions={chartOptions}
      indexName={indexName}
      loading={loading}
      chartType={chartType}
    />
  )

  if (!ready) return view

  const onKeyDown = (e) => {
    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault()
      setOpen(true)
    }
  }

  return (
    <>
      <div
        className="index-chart-card"
        role="button"
        tabIndex={0}
        aria-label={`Open a larger ${indexName} chart`}
        onClick={() => setOpen(true)}
        onKeyDown={onKeyDown}
      >
        <ExpandIcon />
        {view}
      </div>
      <IndexChartModal
        show={open}
        onHide={() => setOpen(false)}
        chartData={chartData}
        chartOptions={chartOptions}
        indexName={indexName}
        chartType={chartType}
      />
    </>
  )
}

export default IndexChartCard
