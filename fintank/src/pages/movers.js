import React, { useEffect, useState } from 'react'
import { useRouter } from 'next/router'
import { Alert, Button, ButtonGroup, Container, Spinner } from 'react-bootstrap'
import MoversBoard from '@componentsLegacy/Movers/MoversBoard'
import { useMoversDay } from '@hooks/useMovers'
import { fmtSessionLabel, MARKETS, NO_REASON_COPY } from '@utils/movers/format.mjs'

export async function getStaticProps() {
  return {
    props: {
      nav: { light: true, classes: 'shadow', color: 'white' },
      title: 'Biggest stock movers',
      description: 'The largest gainers and losers across US and TSX large and small caps, with past sessions.',
    },
  }
}

const first = (v) => (Array.isArray(v) ? v[0] : v)

const Movers = () => {
  const router = useRouter()
  // Read in the browser after mount: this page is built ahead of time, and a
  // date computed during render would freeze the build date into max= below.
  const [today, setToday] = useState(null)
  useEffect(() => setToday(new Date().toLocaleDateString('en-CA')), [])
  // On a page built ahead of time the router is not ready on the server but can
  // be ready on the browser's first render; waiting for mount keeps both renders
  // identical so hydration does not fail.
  const ready = router.isReady && today !== null
  const date = ready ? first(router.query.date) || null : null
  const market = (ready && first(router.query.market)) || 'us'

  // The hook gets a null market until the URL is readable, so nothing is fetched early.
  const { data: payload, error, isLoading } = useMoversDay(date, ready ? market : null)

  const go = (next) => {
    const query = {}
    const d = 'date' in next ? next.date : date
    const m = next.market || market
    if (d) query.date = d
    query.market = m
    router.push({ pathname: router.pathname, query }, undefined, { shallow: true })
  }

  const notFound = error && error.status === 404

  return (
    <section className="py-6 bg-gray-100">
      <Container>
        <div className="text-center pb-lg-4">
          <h1 className="mb-3">Biggest Movers</h1>
        </div>
        <div className="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-4">
          <ButtonGroup aria-label="Market">
            {MARKETS.map((m) => (
              <Button
                key={m.value}
                variant={market === m.value ? 'primary' : 'outline-primary'}
                onClick={() => go({ market: m.value })}
              >
                {m.label}
              </Button>
            ))}
          </ButtonGroup>
          <div className="d-flex align-items-center gap-2">
            <Button
              variant="outline-primary"
              aria-label="Previous session"
              disabled={!payload?.prev}
              onClick={() => go({ date: payload.prev })}
            >
              &larr;
            </Button>
            <input
              type="date"
              className="form-control"
              aria-label="Date"
              max={today || undefined}
              value={date || payload?.date || ''}
              onChange={(e) => e.target.value && go({ date: e.target.value })}
            />
            <Button
              variant="outline-primary"
              aria-label="Next session"
              disabled={!payload?.next}
              onClick={() => go({ date: payload.next })}
            >
              &rarr;
            </Button>
          </div>
          <span className="text-muted">{payload ? fmtSessionLabel(payload) : ''}</span>
        </div>

        {ready && isLoading && (
          <div className="text-center py-5">
            <Spinner animation="border" role="status">
              <span className="visually-hidden">Loading</span>
            </Spinner>
          </div>
        )}
        {ready && notFound && <p className="text-center text-muted">No trading data for this day.</p>}
        {ready && error && !notFound && <Alert variant="danger">Movers are unavailable right now.</Alert>}
        {ready && payload && !error && <MoversBoard payload={payload} n={20} market={market} />}

        <p className="text-muted small text-center mb-1 mt-3">{NO_REASON_COPY}</p>
        <p className="text-muted small text-center mb-0">History before 2026-12 uses current index members.</p>
      </Container>
    </section>
  )
}

export default Movers
