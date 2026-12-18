import { useState } from 'react'
import { presetRange, windowKey } from '../utils/chartPresets.mjs'

/**
 * One date window shared by every chart on a stock or ETF page.
 *
 * Starts on the full history, so the server render and the first client render
 * agree. A new series (client navigation to another ticker) resets it to All
 * during render rather than in an effect, so no frame is drawn with the old
 * ticker's window.
 *
 * @param dates   the page's ascending `YYYY-MM-DD` labels
 * @param symbol  the page's ticker: part of the reset key, since two tickers can
 *                share their dates exactly
 * @returns `{ range, activePreset, isFull, pickPreset, dragRange }`
 */
export const useDateWindow = (dates, symbol) => {
  const labels = dates ?? []
  const key = windowKey(symbol, labels)
  const [state, setState] = useState(() => ({ key, range: presetRange(labels, 'All'), activePreset: 'All' }))

  let current = state
  if (state.key !== key) {
    current = { key, range: presetRange(labels, 'All'), activePreset: 'All' }
    setState(current)
  }

  const pickPreset = (preset) => setState({ key, range: presetRange(labels, preset), activePreset: preset })
  // A dragged window no longer matches any button.
  const dragRange = (range) => setState({ key, range, activePreset: null })

  const [start, end] = current.range
  const isFull = start === 0 && end === Math.max(0, labels.length - 1)

  return { range: current.range, activePreset: current.activePreset, isFull, pickPreset, dragRange }
}
