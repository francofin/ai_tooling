import React from 'react'
import { Card } from 'react-bootstrap'

import NotInBuild from './NotInBuild'
import { formatPct, formatValue, titleCase } from './format'

const list = (items) => (items?.length ? items.join(', ') : 'none')

const DiffPanel = ({ diff }) => {
  if (!diff) return <NotInBuild title="Changes since the published build" file="diff.json" />

  if (!diff.against_build) {
    return (
      <Card className="border-0 shadow-sm mb-4">
        <Card.Body>
          <h5 className="mb-1">Changes since the published build</h5>
          <p className="text-muted mb-0">Nothing is published yet, so there is nothing to compare with.</p>
        </Card.Body>
      </Card>
    )
  }

  return (
    <Card className="border-0 shadow-sm mb-4">
      <Card.Body>
        <h5 className="mb-1">Changes since build {diff.against_build}</h5>
        <p className="mb-1">
          <strong>Added:</strong> {list(diff.added)}
        </p>
        <p className="mb-1">
          <strong>Removed:</strong> {list(diff.removed)}
        </p>
        <p className="mb-1">
          <strong>Weight changes:</strong>{' '}
          {diff.weight_changes?.length
            ? diff.weight_changes.map((c) => `${c.symbol} ${formatPct(c.before)} → ${formatPct(c.after)}`).join('; ')
            : 'none'}
        </p>
        {Object.entries(diff.stats_change || {}).map(([ccy, segments]) => (
          <p className="mb-1" key={ccy}>
            <strong>{ccy} statistics:</strong>{' '}
            {Object.entries(segments)
              .map(
                ([segment, delta]) =>
                  `${segment} (${Object.entries(delta)
                    .map(
                      ([key, value]) =>
                        `${titleCase(key)} ${typeof value === 'number' && value >= 0 ? '+' : ''}${formatValue(value, 3)}`,
                    )
                    .join(', ')})`,
              )
              .join('; ')}
          </p>
        ))}
      </Card.Body>
    </Card>
  )
}

export default DiffPanel
