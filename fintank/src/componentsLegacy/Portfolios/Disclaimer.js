import React from 'react'
import { Alert } from 'react-bootstrap'

const FALLBACK = 'Research and commentary, not investment advice.'

const Disclaimer = ({ summary }) => (
  <Alert variant="secondary" className="fs-13px">
    <p className="mb-2">{summary?.disclaimer || FALLBACK}</p>
    {summary?.known_limits?.length ? (
      <>
        <strong>Known limits</strong>
        <ul className="mb-0">
          {summary.known_limits.map((limit) => (
            <li key={limit}>{limit}</li>
          ))}
        </ul>
      </>
    ) : null}
  </Alert>
)

export default Disclaimer
