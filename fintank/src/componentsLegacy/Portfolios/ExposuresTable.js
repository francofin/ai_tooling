import React from 'react'
import { Card, Table } from 'react-bootstrap'

import NotInBuild from './NotInBuild'
import { formatValue, titleCase } from './format'

const ExposuresTable = ({ exposures }) => {
  if (!exposures?.factors) return <NotInBuild title="Exposures" file="exposures.json" />
  const { factors, portfolio = {}, holdings = {} } = exposures

  return (
    <Card className="border-0 shadow-sm mb-4">
      <Card.Body>
        <h5 className="mb-1">Factor exposures{exposures.as_of ? ` as of ${exposures.as_of}` : ''}</h5>
        {exposures.window_weeks ? <p className="text-muted fs-13px">Window: {exposures.window_weeks} weeks.</p> : null}
        <div className="table-responsive">
          <Table size="sm" className="align-middle text-end fs-13px">
            <thead>
              <tr>
                <th className="text-start" />
                {factors.map((factor) => (
                  <th key={factor} className="text-capitalize">
                    {titleCase(factor)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              <tr className="fw-semibold">
                <td className="text-start">Portfolio</td>
                {factors.map((factor) => (
                  <td key={factor}>{formatValue(portfolio[factor], 3)}</td>
                ))}
              </tr>
              {Object.entries(holdings).map(([symbol, betas]) => (
                <tr key={symbol}>
                  <td className="text-start">{symbol}</td>
                  {factors.map((factor) => (
                    <td key={factor}>{formatValue(betas?.[factor], 3)}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </Table>
        </div>
      </Card.Body>
    </Card>
  )
}

export default ExposuresTable
