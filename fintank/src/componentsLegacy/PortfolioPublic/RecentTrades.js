import React from 'react'
import { Table } from 'react-bootstrap'

import { formatPct } from '@componentsLegacy/Portfolios/format'
import LockedCard from './LockedCard'
import Section from './Section'

const RecentTrades = ({ trades, locked }) => {
  const recent = (trades?.rows || [])
    .filter((t) => t.action !== 'rebalance')
    .slice(-30)
    .reverse()
  return (
    <Section title="Recent trades" subscriberOnly>
      {locked ? (
        <LockedCard what="Every buy and sell, each month" />
      ) : trades ? (
        <Table size="sm" responsive>
          <thead>
            <tr>
              <th>Date</th>
              <th>Symbol</th>
              <th>Action</th>
              <th className="text-end">Weight before</th>
              <th className="text-end">After</th>
            </tr>
          </thead>
          <tbody>
            {recent.map((t) => (
              <tr key={`${t.date}-${t.symbol}-${t.action}`}>
                <td>{t.date}</td>
                <td>{t.symbol}</td>
                <td>{t.action}</td>
                <td className="text-end">{formatPct(t.weight_before)}</td>
                <td className="text-end">{formatPct(t.weight_after)}</td>
              </tr>
            ))}
          </tbody>
        </Table>
      ) : (
        <p className="text-muted fs-13px mb-0">Trades are not in this build.</p>
      )}
    </Section>
  )
}

export default RecentTrades
