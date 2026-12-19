import React, { useEffect, useState } from 'react'
import { Button, ButtonGroup, Container, Row, Spinner } from 'react-bootstrap'
import Select from 'react-select'
import dynamic from 'next/dynamic'
import Link from 'next/link'
import MoversBoard from '../Movers/MoversBoard'
import { fmtSessionLabel, MARKETS, NO_REASON_COPY } from '../../utils/movers/format.mjs'
import { useIsPhone } from '../../hooks/useIsPhone'
import { useIndexHeatMaps } from '../../hooks/useIndexHeatMap'
import { constituentIndexMaps } from '../../utils/IndexMappings'

const ReactApexChart = dynamic(() => import('react-apexcharts'), { ssr: false })

const MoversSection = ({ moverData, data }) => {
  const [market, setMarket] = useState('us')
  // The heat map is browser-only (ApexCharts). A `typeof window` check in render
  // gives the server and the browser's first render different trees, which
  // breaks hydration; a mounted flag keeps the first render identical.
  const [mounted, setMounted] = useState(false)
  useEffect(() => setMounted(true), [])
  const isPhone = useIsPhone()
  const heatMapHeight = isPhone ? 480 : 750
  const payload = moverData?.[market] ?? null
  const [indexHeatMapValue, setIndexHeatMapValue] = useState(constituentIndexMaps[0].value)
  const [indexHeatMapLabel, setIndexHeatMapLabel] = useState(constituentIndexMaps[0].label)
  const {
    options: heatMapOptions,
    series: heatMapSeries,
    loading: heatMapLoading,
    disclosure: heatMapDisclosure,
  } = useIndexHeatMaps(indexHeatMapValue, indexHeatMapLabel, isPhone)

  return (
    <section className="py-6 bg-gray-100">
      <Container>
        <div className="text-center pb-lg-4">
          <p className="subtitle text-primary">{data.movers.subTitle}</p>
          <h2 className="mb-5">{data.movers.title}</h2>
        </div>
        <div className="d-flex flex-wrap justify-content-between align-items-center mb-4">
          <ButtonGroup aria-label="Market">
            {MARKETS.map((m) => (
              <Button
                key={m.value}
                variant={market === m.value ? 'primary' : 'outline-primary'}
                onClick={() => setMarket(m.value)}
              >
                {m.label}
              </Button>
            ))}
          </ButtonGroup>
          <span className="text-muted">{payload ? fmtSessionLabel(payload) : ''}</span>
          <Link href="/movers">See past days &rarr;</Link>
        </div>
        {payload ? (
          <MoversBoard payload={payload} n={10} market={market} />
        ) : (
          <p className="text-center text-muted">Movers are unavailable right now.</p>
        )}
        <p className="text-muted small text-center mb-0">{NO_REASON_COPY}</p>
      </Container>
      <Container fluid>
        <div className="text-center">
          <label className="form-label me-2">Select Index For Heat Map Performance</label>
          <Select
            id="heatmap-index"
            instanceId="heatmap-index"
            options={constituentIndexMaps}
            value={indexHeatMapValue}
            placeholder={indexHeatMapLabel}
            onChange={(opt) => {
              setIndexHeatMapLabel(opt.label)
              setIndexHeatMapValue(opt.value)
            }}
            className="dropdown bootstrap-select me-3 mb-3 mb-lg-0"
            classNamePrefix="selectpicker"
          />
        </div>
        <div className="text-center pb-lg-4">
          <p className="h2">{indexHeatMapLabel} Constituent Stock Performance</p>
          {heatMapDisclosure && !heatMapLoading && (
            <p className="text-muted small mb-0">
              Showing the {heatMapDisclosure.perSide.toLocaleString()} strongest and{' '}
              {heatMapDisclosure.perSide.toLocaleString()} weakest movers of {heatMapDisclosure.total.toLocaleString()}{' '}
              constituents. {heatMapDisclosure.omitted.toLocaleString()} names between those extremes are not drawn.{' '}
              {isPhone ? 'Tap a tile to open the stock.' : 'Hover any tile for its full quote.'}
            </p>
          )}
        </div>
        <Row>
          {mounted &&
            (heatMapLoading ? (
              <div
                style={{
                  height: heatMapHeight,
                  background: '#0d1117',
                  borderRadius: 6,
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                }}
              >
                <Spinner animation="border" variant="light" role="status">
                  <span className="visually-hidden">Loading...</span>
                </Spinner>
              </div>
            ) : heatMapOptions ? (
              <ReactApexChart options={heatMapOptions} series={heatMapSeries} type="treemap" height={heatMapHeight} />
            ) : (
              <div
                style={{
                  height: heatMapHeight,
                  background: '#0d1117',
                  borderRadius: 6,
                  opacity: 0.5,
                }}
                className="placeholder-glow"
              />
            ))}
        </Row>
      </Container>
    </section>
  )
}

export default MoversSection
