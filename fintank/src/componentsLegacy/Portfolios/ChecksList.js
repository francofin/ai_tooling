import React from 'react'
import { Badge, Card, ListGroup } from 'react-bootstrap'

import NotInBuild from './NotInBuild'
import { VERDICT_VARIANT, formatValue, titleCase } from './format'

const ChecksList = ({ checks }) => {
  if (!checks?.results) return <NotInBuild title="Checks" file="checks.json" />

  return (
    <Card className="border-0 shadow-sm mb-4">
      <Card.Body>
        <h5 className="mb-2">
          Checks <Badge bg={VERDICT_VARIANT[checks.verdict] || 'secondary'}>{checks.verdict}</Badge>
        </h5>
        <ListGroup variant="flush">
          {checks.results.map((result) => (
            <ListGroup.Item key={result.name} className="px-0">
              <Badge bg={VERDICT_VARIANT[result.status] || 'secondary'} className="me-2">
                {result.status}
              </Badge>
              <strong className="text-capitalize">{titleCase(result.name)}</strong>
              {result.value !== null && result.value !== undefined ? (
                <span className="text-muted fs-13px ms-2">
                  value {formatValue(result.value)}
                  {result.threshold !== null && result.threshold !== undefined
                    ? `, threshold ${formatValue(result.threshold)}`
                    : ''}
                </span>
              ) : null}
              {result.detail ? <div className="text-muted fs-13px">{result.detail}</div> : null}
            </ListGroup.Item>
          ))}
        </ListGroup>
      </Card.Body>
    </Card>
  )
}

export default ChecksList
