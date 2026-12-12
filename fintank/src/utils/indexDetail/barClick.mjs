// Click-through for horizontal bar charts whose rows are tickers.
// Chart.js 3 has no click event for axis labels, so the row comes from the
// pointer's height: a click on the bar or on its label to the left both count.

export const barRowAt = (chart, event) => {
  const area = chart?.chartArea
  const yScale = chart?.scales?.y
  if (!area || !yScale || event?.x == null || event?.y == null) return -1
  if (event.y < area.top || event.y > area.bottom || event.x > area.right) return -1
  const index = Math.round(yScale.getValueForPixel(event.y))
  const count = chart.data?.labels?.length ?? 0
  return index >= 0 && index < count ? index : -1
}

export const clickableBarOptions = (base, onRow) => ({
  ...base,
  onClick: (event, _elements, chart) => {
    const index = barRowAt(chart, event)
    if (index >= 0) onRow(chart.data.labels[index])
  },
  onHover: (event, _elements, chart) => {
    chart.canvas.style.cursor = barRowAt(chart, event) >= 0 ? 'pointer' : 'default'
  },
})
