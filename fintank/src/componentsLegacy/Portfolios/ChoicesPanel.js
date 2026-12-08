import React, { useMemo, useState } from 'react'
import { Card, Col, Form, Row, Table } from 'react-bootstrap'

import { gridMetrics, gridParams, pivotGrid, researchParts } from '@utils/portfolioReview/review.mjs'
import HeatmapTable from './HeatmapTable'
import NotInBuild from './NotInBuild'
import YearBars from './YearBars'
import { PERCENT_KEYS } from './StatsGrid'
import { formatPct, formatValue, titleCase } from './format'

const hasYears = (obj) => !!obj && typeof obj === 'object' && Object.keys(obj).length > 0

const NetVsGross = ({ netVsGross }) => {
  const currencies = Object.keys(netVsGross)
  return (
    <Card className="border-0 shadow-sm mb-4">
      <Card.Body>
        <h5 className="mb-1">Net versus gross</h5>
        <p className="text-muted fs-13px">Statistics after trading costs (net) and before (gross).</p>
        {currencies.map((currency) =>
          Object.entries(netVsGross[currency] || {}).map(([period, block]) => {
            const stats = Array.from(new Set([...Object.keys(block?.net || {}), ...Object.keys(block?.gross || {})]))
            return (
              <div key={`${currency}-${period}`} className="mb-3">
                <h6>
                  {currency}, {titleCase(period)}
                </h6>
                <div className="table-responsive">
                  <Table size="sm" className="align-middle text-end fs-13px">
                    <thead>
                      <tr>
                        <th className="text-start">Statistic</th>
                        <th>Net</th>
                        <th>Gross</th>
                      </tr>
                    </thead>
                    <tbody>
                      {stats.map((stat) => (
                        <tr key={stat}>
                          <td className="text-start text-capitalize">{titleCase(stat)}</td>
                          <td>{formatValue(block?.net?.[stat], 3)}</td>
                          <td>{formatValue(block?.gross?.[stat], 3)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </Table>
                </div>
              </div>
            )
          })
        )}
      </Card.Body>
    </Card>
  )
}

const ChoicesPanel = ({ research }) => {
  const params = useMemo(() => gridParams(research), [research])
  const metrics = useMemo(() => gridMetrics(research), [research])
  // Selections are indexes into params / metrics, so the original (number-valued) keys are used for the pivot.
  const [xIndex, setXIndex] = useState(0)
  const [yIndex, setYIndex] = useState(1)
  const [metricIndex, setMetricIndex] = useState(0)

  const parts = researchParts(research)
  const trading = research?.trading
  const xKey = params[xIndex]
  const yKey = params[yIndex]
  const metric = metrics[metricIndex]

  const pivot = useMemo(() => {
    if (!xKey || !yKey || !metric) return null
    const fixed = {}
    params.forEach((key) => {
      if (key !== xKey && key !== yKey) fixed[key] = research.chosen[key]
    })
    return pivotGrid(research.grid, xKey, yKey, metric, fixed)
  }, [research, params, xKey, yKey, metric])

  const chosenMissing =
    !!pivot && params.some((key) => key !== xKey && key !== yKey && !(research.grid || []).some((r) => r[key] === research.chosen[key]))
  const single = params.length === 1 && parts.grid && !!metric
  const singlePivot = useMemo(() => {
    if (!single) return null
    const key = params[0]
    const byValue = new Map()
    for (const r of research.grid || []) byValue.set(r[key], r[metric])
    return [...byValue.entries()].sort((a, b) => a[0] - b[0])
  }, [single, params, metric, research])

  return (
    <>
      {single ? (
        <Card className="border-0 shadow-sm mb-4">
          <Card.Body>
            <h5 className="mb-1">Settings grid</h5>
            <p className="text-muted fs-13px">Only one setting was fitted ({titleCase(params[0])}).</p>
            <Form.Select
              size="sm"
              className="mb-3"
              style={{ maxWidth: 260 }}
              value={metricIndex}
              onChange={(e) => setMetricIndex(Number(e.target.value))}
            >
              {metrics.map((key, i) => (
                <option key={key} value={i}>
                  {titleCase(key)}
                </option>
              ))}
            </Form.Select>
            <Table size="sm" className="align-middle text-end fs-13px">
              <thead>
                <tr>
                  <th className="text-start">{titleCase(params[0])}</th>
                  <th>{titleCase(metric)}</th>
                </tr>
              </thead>
              <tbody>
                {singlePivot.map(([value, measure]) => (
                  <tr key={String(value)}>
                    <td className="text-start">{formatValue(value, 3)}</td>
                    <td>{PERCENT_KEYS.has(metric) ? formatPct(measure) : formatValue(measure, 3)}</td>
                  </tr>
                ))}
              </tbody>
            </Table>
          </Card.Body>
        </Card>
      ) : parts.grid && pivot ? (
        <Card className="border-0 shadow-sm mb-4">
          <Card.Body>
            <h5 className="mb-1">Settings grid</h5>
            <p className="text-muted fs-13px">
              Fit period only{Array.isArray(research.fit_period) ? ` (${research.fit_period.join(' to ')})` : ''}.
              Settings not on an axis are held at their chosen value.
            </p>
            <Row className="g-2 mb-3">
              <Col xs={12} md={4}>
                <Form.Label className="fs-13px mb-0">Columns</Form.Label>
                <Form.Select size="sm" value={xIndex} onChange={(e) => setXIndex(Number(e.target.value))}>
                  {params.map((key, i) => (
                    <option key={key} value={i}>
                      {titleCase(key)}
                    </option>
                  ))}
                </Form.Select>
              </Col>
              <Col xs={12} md={4}>
                <Form.Label className="fs-13px mb-0">Rows</Form.Label>
                <Form.Select size="sm" value={yIndex} onChange={(e) => setYIndex(Number(e.target.value))}>
                  {params.map((key, i) => (
                    <option key={key} value={i}>
                      {titleCase(key)}
                    </option>
                  ))}
                </Form.Select>
              </Col>
              <Col xs={12} md={4}>
                <Form.Label className="fs-13px mb-0">Measure</Form.Label>
                <Form.Select size="sm" value={metricIndex} onChange={(e) => setMetricIndex(Number(e.target.value))}>
                  {metrics.map((key, i) => (
                    <option key={key} value={i}>
                      {titleCase(key)}
                    </option>
                  ))}
                </Form.Select>
              </Col>
            </Row>
            {xKey === yKey ? (
              <p className="text-muted fs-13px mb-0">Pick two different settings for the columns and rows.</p>
            ) : chosenMissing ? (
              <p className="text-muted fs-13px mb-0">
                The chosen values are not all on the fitted grid, so this view cannot hold the other settings fixed.
              </p>
            ) : (
              <HeatmapTable
                x={pivot.x}
                y={pivot.y}
                values={pivot.values}
                xLabel={titleCase(xKey)}
                yLabel={titleCase(yKey)}
                format={PERCENT_KEYS.has(metric) ? 'pct' : undefined}
              />
            )}
          </Card.Body>
        </Card>
      ) : (
        <NotInBuild title="Settings grid" file="research.json" />
      )}

      {hasYears(trading?.annual_turnover) ? (
        <YearBars
          title={`Annual turnover${trading.cost_bps !== undefined ? ` (cost ${formatValue(trading.cost_bps, 0)} bps)` : ''}`}
          byName={{ Turnover: trading.annual_turnover }}
          format="pct"
        />
      ) : (
        <NotInBuild title="Turnover" file="research.json: trading.annual_turnover" />
      )}

      {hasYears(trading?.annual_cost_drag) ? (
        <YearBars title="Annual cost drag" byName={{ 'Cost drag': trading.annual_cost_drag }} format="pct" />
      ) : (
        <NotInBuild title="Cost drag" file="research.json: trading.annual_cost_drag" />
      )}

      {parts.cash ? (
        <YearBars title="Mean cash by year" byName={trading.annual_mean_cash} format="pct" type="line" />
      ) : (
        <NotInBuild title="Mean cash" file="research.json: trading.annual_mean_cash" />
      )}

      {parts.netVsGross ? (
        <NetVsGross netVsGross={research.net_vs_gross} />
      ) : (
        <NotInBuild title="Net versus gross" file="research.json: net_vs_gross" />
      )}
    </>
  )
}

export default ChoicesPanel
