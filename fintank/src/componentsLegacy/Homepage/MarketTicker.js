import React from 'react'
import Link from 'next/link'
import { useHomeIndex } from '../../hooks/useHomeIndex'
import { tickerItems } from '../../utils/marketTicker.mjs'

const fmtLevel = (value) => value.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })

// The list is drawn twice so the loop has no gap; the second copy is hidden
// from screen readers and the keyboard.
const TickerList = ({ items, copy = false }) => (
  <ul className="market-ticker-list" aria-hidden={copy || undefined}>
    {items.map(({ symbol, label, price, change, href }) => (
      <li key={symbol}>
        <Link href={href} tabIndex={copy ? -1 : undefined}>
          <span className="market-ticker-label">{label}</span> {fmtLevel(price)}{' '}
          <span className={change >= 0 ? 'market-ticker-up' : 'market-ticker-down'}>
            {change >= 0 ? '▲' : '▼'} {Math.abs(change).toFixed(2)}%
          </span>
        </Link>
      </li>
    ))}
  </ul>
)

/** Moving index quotes under the header, below `lg` where `IndexReturnsSidePanel` is hidden. */
const MarketTicker = () => {
  const { data } = useHomeIndex()
  const items = tickerItems(data?.data)
  if (!items.length) return null
  return (
    <section className="market-ticker d-lg-none" aria-label="Market performance">
      <div className="market-ticker-track">
        <TickerList items={items} />
        <TickerList items={items} copy />
      </div>
    </section>
  )
}

export default MarketTicker
