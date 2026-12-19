import React, { useMemo } from 'react'
import dynamic from 'next/dynamic'

const ReactApexChart = dynamic(() => import('react-apexcharts'), { ssr: false })

/** Horizontal or vertical bars, green above zero and red below. `entries` is [[label, value], ...]. */
// Apex passes a second argument (options or an index); `format` takes it as a digit count.
const Bars = ({ entries, format, height = 260, horizontal = true, name = 'Value' }) => {
  const options = useMemo(() => {
    const label = (v) => format(v)
    return {
      chart: { type: 'bar', toolbar: { show: false } },
      plotOptions: { bar: { horizontal, distributed: true } },
      colors: entries.map(([, v]) => (v >= 0 ? '#198754' : '#dc3545')),
      legend: { show: false },
      dataLabels: { enabled: true, formatter: label, style: { fontSize: '11px', colors: ['#212529'] } },
      xaxis: { categories: entries.map(([k]) => k), labels: { formatter: horizontal ? label : undefined } },
      yaxis: { labels: { formatter: horizontal ? undefined : label } },
      tooltip: { y: { formatter: label } },
      responsive: [{ breakpoint: 768, options: { xaxis: { tickAmount: 3 } } }],
    }
  }, [entries, horizontal, format])
  if (!entries.length) return null
  return (
    <ReactApexChart type="bar" height={height} series={[{ name, data: entries.map(([, v]) => v) }]} options={options} />
  )
}

export default Bars
