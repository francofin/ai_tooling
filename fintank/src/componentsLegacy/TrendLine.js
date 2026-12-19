import React from 'react'
import { Line } from 'react-chartjs-2'

/**
 * A line chart in a `.trend-chart` box: 2:1 on larger screens, a fixed height
 * on phones, where 2:1 leaves the line a thin strip under its dates.
 */
const TrendLine = ({ options, data }) => (
  <div className="trend-chart">
    <Line options={{ ...options, maintainAspectRatio: false }} data={data} />
  </div>
)

export default TrendLine
