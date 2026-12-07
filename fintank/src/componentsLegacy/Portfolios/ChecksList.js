import React from 'react'
import { Badge, Card, ListGroup } from 'react-bootstrap'

import NotInBuild from './NotInBuild'
import { VERDICT_VARIANT, formatValue, titleCase } from './format'

// Laid out on their own; any other field of a result is listed as "key value".
const LAID_OUT = new Set(['name', 'status', 'detail'])

const fieldsOf = (result) =>
  Object.entries(result).filter(([key, value]) => !LAID_OUT.has(key) && value !== null && value !== undefined)

const ChecksList = ({ checks }) => {
  if (!checks?.results) return <NotInBuild title="Checks" file="checks.json" />

  return (
    <Card className="border-0 shadow-sm mb-4">
      <Card.Body>
        <h5 className="mb-2">
          Checks <Badge bg={VERDICT_VARIANT[checks.verdict] || 'secondary'}>{checks.verdict}</Badge>
        </h5>
        <ListGroup variant="flush">
          {checks.results.map((result) => {
            const fields = fieldsOf(result)
            return (
              <ListGroup.Item key={result.name} className="px-0">
                <Badge bg={VERDICT_VARIANT[result.status] || 'secondary'} className="me-2">
                  {result.status}
                </Badge>
                <strong className="text-capitalize">{titleCase(result.name)}</strong>
                {fields.length > 0 ? (
                  <span className="text-muted fs-13px ms-2">
                    {fields.map(([key, value]) => `${titleCase(key)} ${formatValue(value)}`).join('; ')}
                  </span>
                ) : null}
                {result.detail ? <div className="text-muted fs-13px">{result.detail}</div> : null}
              </ListGroup.Item>
            )
          })}
        </ListGroup>
      </Card.Body>
    </Card>
  )
}

export default ChecksList
