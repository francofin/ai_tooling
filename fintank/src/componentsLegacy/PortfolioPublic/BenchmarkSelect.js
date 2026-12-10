import React from 'react'
import { Form } from 'react-bootstrap'

const BenchmarkSelect = ({ benchmarks, value, onChange }) => {
  const entries = Object.entries(benchmarks?.series || {})
  if (!entries.length) return null
  return (
    <Form.Group className="d-flex flex-wrap align-items-center gap-2 mb-3" controlId="benchmark">
      <Form.Label className="mb-0 text-nowrap fw-semibold">Compare with</Form.Label>
      <Form.Select size="sm" style={{ maxWidth: 440 }} value={value} onChange={(e) => onChange(e.target.value)}>
        {entries.map(([key, bench]) => (
          <option key={key} value={key}>
            {bench.name}
          </option>
        ))}
      </Form.Select>
      <span className="text-muted fs-13px">ETF total returns, dividends included.</span>
    </Form.Group>
  )
}

export default BenchmarkSelect
