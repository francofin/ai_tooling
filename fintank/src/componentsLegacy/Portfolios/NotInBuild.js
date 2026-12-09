import React from 'react'
import { Card } from 'react-bootstrap'

/** Friendly stand-in when a build does not carry the file a section needs. */
const NotInBuild = ({ title, file }) => (
  <Card className="border-0 shadow-sm mb-4">
    <Card.Body>
      <h5 className="mb-1">{title}</h5>
      <p className="text-muted fs-13px mb-0">Not in this build{file ? ` (${file} was not written)` : ''}.</p>
    </Card.Body>
  </Card>
)

export default NotInBuild
