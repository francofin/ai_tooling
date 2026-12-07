import React from 'react'
import { Badge, Card, Table } from 'react-bootstrap'

import NotInBuild from './NotInBuild'
import { formatValue, titleCase } from './format'

const SETTING_KEYS_HIDDEN = new Set(['fit_period', 'grid'])

const range = (pair) => (Array.isArray(pair) ? pair.join(' to ') : '—')

const Settings = ({ title, settings }) =>
  settings ? (
    <p className="mb-1">
      <strong>{title}:</strong>{' '}
      {Object.entries(settings)
        .map(([key, value]) => `${titleCase(key)} ${formatValue(value)}`)
        .join(', ')}
    </p>
  ) : null

const ResearchPanel = ({ research }) => {
  if (!research?.grid) return <NotInBuild title="Research" file="research.json" />

  const gridKeys = []
  research.grid.forEach((row) => Object.keys(row).forEach((key) => !gridKeys.includes(key) && gridKeys.push(key)))
  const chosen = research.chosen || {}
  const isChosen = (row) =>
    Object.keys(chosen).length > 0 && Object.entries(chosen).every(([key, value]) => row[key] === value)
  const liquidity = research.liquidity
  const extra = Object.keys(research).filter(
    (key) => !SETTING_KEYS_HIDDEN.has(key) && typeof research[key] === 'string' && research[key],
  )

  return (
    <Card className="border-0 shadow-sm mb-4">
      <Card.Body>
        <h5 className="mb-1">Research</h5>
        <p className="text-muted fs-13px">
          Settings are chosen on the fit period only ({range(research.fit_period)}).
          {extra.map((key) => ` ${titleCase(key)}: ${research[key]}.`)}
        </p>
        <div className="table-responsive">
          <Table size="sm" className="align-middle text-end fs-13px">
            <thead>
              <tr>
                {gridKeys.map((key) => (
                  <th key={key} className="text-capitalize">
                    {titleCase(key)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {research.grid.map((row, i) => (
                <tr key={i} className={isChosen(row) ? 'table-primary' : ''}>
                  {gridKeys.map((key) => (
                    <td key={key}>{formatValue(row[key], 3)}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </Table>
        </div>
        <Settings title="Chosen settings (highlighted)" settings={research.chosen} />
        <Settings title="Settings used for live weeks" settings={research.live_settings} />
        {liquidity ? (
          <div className="mt-2">
            <strong>Liquidity thresholds</strong>{' '}
            <Badge
              bg={liquidity.set_by_owner ? 'success' : 'warning'}
              text={liquidity.set_by_owner ? undefined : 'dark'}
            >
              {liquidity.set_by_owner ? 'set by owner' : 'proposal'}
            </Badge>
            <div className="fs-13px">
              {Object.entries(liquidity)
                .filter(([key]) => key !== 'set_by_owner')
                .map(([key, value]) => `${titleCase(key)} ${formatValue(value)}`)
                .join(', ')}
            </div>
          </div>
        ) : null}
      </Card.Body>
    </Card>
  )
}

export default ResearchPanel
