import React from 'react'
import { Badge, Col, Row } from 'react-bootstrap'

import { STORY_KINDS, placeName, storyLine } from '@utils/portfolioPublic/public.mjs'
import LockedCard from './LockedCard'
import Section from './Section'

const DecisionStories = ({ decisions, subscriber }) => {
  if (!decisions) return null
  const kinds = Object.keys(STORY_KINDS).filter((k) => subscriber || (decisions[k] || []).length)
  if (!kinds.length && subscriber) return null
  return (
    <Section title="Key decisions" subtitle="Real cases from the last five years, good and bad.">
      <Row>
        {kinds.map((kind) => (
          <Col md={6} key={kind}>
            <h6>{STORY_KINDS[kind]}</h6>
            {(decisions[kind] || []).slice(0, subscriber ? 5 : 1).map((s) => (
              <div key={`${s.symbol}-${s.bought}-${s.sold}`} className="border rounded p-2 mb-2">
                <div className="d-md-flex justify-content-between">
                  <span>
                    <strong>{s.symbol}</strong> <span className="text-muted">{s.name}</span>
                  </span>
                  <span className="d-block">
                    <Badge bg="light" text="dark">
                      {placeName(s.country)} · {s.sector}
                    </Badge>{' '}
                    {s.segment ? (
                      <Badge bg={s.segment === 'live' ? 'success' : 'secondary'} className="fw-normal">
                        {s.segment}
                      </Badge>
                    ) : null}
                  </span>
                </div>
                <div className="fs-13px mt-1">{storyLine(kind, s)}</div>
              </div>
            ))}
          </Col>
        ))}
      </Row>
      {!subscriber ? <LockedCard what="All decisions, including the mistakes" /> : null}
    </Section>
  )
}

export default DecisionStories
