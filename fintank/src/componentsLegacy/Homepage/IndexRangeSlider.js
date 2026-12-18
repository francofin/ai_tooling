import React from 'react'
import { Range, getTrackBackground } from 'react-range'

const TRACK_FILL = '#0d6efd'
const TRACK_REST = '#d5d8dc'

/**
 * Two-handled date-range slider for an index chart, with the window's first
 * and last dates underneath. Styles live in `scss/user/_index-chart-range.scss`.
 *
 * Used by the research post picker (`Markets/IndexChartPicker`) and the
 * homepage chart pop-up (`Homepage/IndexChartModal`).
 *
 * @param labels    the series' date labels, ascending
 * @param range     `[start, end]` inclusive label indices
 * @param onChange  called with the new `[start, end]` while a handle moves
 */
const IndexRangeSlider = ({ labels, range, onChange }) => {
  const max = (labels?.length ?? 0) - 1
  // A one-point series has nothing to slide over, and a missing range has no handles.
  if (max < 1 || !range) return null

  return (
    <div className="index-chart-range">
      <Range
        step={1}
        min={0}
        max={max}
        values={range}
        onChange={onChange}
        renderTrack={({ props, children }) => (
          <div
            onMouseDown={props.onMouseDown}
            onTouchStart={props.onTouchStart}
            className="index-chart-range-track-hit"
          >
            <div
              ref={props.ref}
              className="index-chart-range-track"
              style={{
                background: getTrackBackground({
                  values: range,
                  colors: [TRACK_REST, TRACK_FILL, TRACK_REST],
                  min: 0,
                  max,
                }),
              }}
            >
              {children}
            </div>
          </div>
        )}
        renderThumb={({ props, isDragged }) => (
          <div {...props} className={`index-chart-range-thumb${isDragged ? ' is-dragged' : ''}`} style={props.style} />
        )}
      />
      <div className="index-chart-range-labels">
        <span>{labels[range[0]]}</span>
        <span>{labels[range[1]]}</span>
      </div>
    </div>
  )
}

export default IndexRangeSlider
