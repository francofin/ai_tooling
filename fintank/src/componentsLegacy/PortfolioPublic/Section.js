import React from 'react'
import { Badge, Card } from 'react-bootstrap'

const Section = ({ title, subtitle, subscriberOnly, children }) => (
  <Card className="border-0 shadow-sm mb-4">
    <Card.Body>
      <div className="d-flex justify-content-between align-items-start">
        <h5 className="mb-1">{title}</h5>
        {subscriberOnly ? (
          <Badge bg="warning" text="dark">
            Subscriber
          </Badge>
        ) : null}
      </div>
      {subtitle ? <p className="text-muted fs-13px">{subtitle}</p> : null}
      {children}
    </Card.Body>
  </Card>
)

export default Section
