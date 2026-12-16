import React, { useEffect, useMemo, useState } from 'react'
import axios from 'axios'
import { useRouter } from 'next/router'
import { Button, Col, Container, Form, Row } from 'react-bootstrap'
import Swiper from '@componentsLegacy/Swiper'
import NoteCard from '@componentsLegacy/EarningsNotes/NoteCard'
import NotePopup from '@componentsLegacy/EarningsNotes/NotePopup'
import {
  PAGE_DISCLAIMER,
  PAGE_SIZE,
  filterCompanies,
  findCompany,
  sectorOptions,
  serveFallbackPage,
  sortCompanies,
} from '@utils/earningsNotesPage.mjs'
import { breadcrumbJsonLd } from '@utils/seo.mjs'
import indexData from '@data/index.json'

const PATH = '/earnings-notes'
const NO_FILTERS = { query: '', listing: 'all', sector: 'all', lean: 'all' }
const LISTINGS = [
  ['all', 'All listings'],
  ['us', 'US'],
  ['ca', 'Canada'],
]
const LEANS = [
  ['all', 'All leans'],
  ['bullish', 'Bullish'],
  ['neutral', 'Neutral'],
  ['bearish', 'Bearish'],
]

// Revalidated hourly, like the API's own cache of the list. A failed refresh throws,
// so Next keeps serving the last good page and retries on the next visit; only a
// failed fetch during `next build` produces the "unavailable" page.
export async function getStaticProps() {
  const props = {
    nav: { light: true, classes: 'shadow', color: 'white' },
    title: 'Earnings call notes',
    // Under the 160-character cut, so the disclaimer is never trimmed off.
    description:
      'AI-written (Claude) notes on the latest earnings calls of S&P 500 and S&P/TSX Composite companies. Research and commentary, not investment advice.',
    canonicalPath: PATH,
    jsonLd: breadcrumbJsonLd([
      { name: 'Home', path: '/' },
      { name: 'Earnings call notes', path: PATH },
    ]),
  }
  try {
    const { data } = await axios.get(`${process.env.NEXT_PUBLIC_FINTANK_API_URL}/earnings-notes/`, { timeout: 15000 })
    return { props: { ...props, companies: sortCompanies(data.companies || []), unavailable: false }, revalidate: 3600 }
  } catch (error) {
    console.error('earnings-notes: /earnings-notes/ fetch failed', error.message)
    if (!serveFallbackPage(process.env.NEXT_PHASE)) throw error
    return { props: { ...props, companies: [], unavailable: true }, revalidate: 60 }
  }
}

const EarningsNotes = ({ companies, unavailable }) => {
  const router = useRouter()
  const [filters, setFilters] = useState(NO_FILTERS)
  const [shown, setShown] = useState(PAGE_SIZE)
  const [open, setOpen] = useState(null)

  const sectors = useMemo(() => sectorOptions(companies), [companies])
  const filtered = useMemo(() => filterCompanies(companies, filters), [companies, filters])

  const setFilter = (key) => (e) => {
    setFilters((current) => ({ ...current, [key]: e.target.value }))
    setShown(PAGE_SIZE)
  }
  const clearFilters = () => {
    setFilters(NO_FILTERS)
    setShown(PAGE_SIZE)
  }

  // ?symbol=AAPL opens that note; the address follows the pop-up so a note can be shared.
  const symbolParam = router.isReady ? router.query.symbol : undefined
  useEffect(() => {
    if (!router.isReady) return
    setOpen(findCompany(companies, symbolParam))
  }, [router.isReady, symbolParam, companies])

  const setSymbolParam = (symbol) => {
    const query = { ...router.query }
    if (symbol) query.symbol = symbol
    else delete query.symbol
    router.replace({ pathname: PATH, query }, undefined, { shallow: true, scroll: false })
  }
  const openNote = (symbol) => {
    setOpen(findCompany(companies, symbol))
    setSymbolParam(symbol)
  }
  const closeNote = () => {
    setOpen(null)
    setSymbolParam(null)
  }

  return (
    <>
      <section className="hero-home">
        <Swiper
          className="hero-slider"
          wrapperClasses="dark-overlay"
          data={indexData.swiperImages}
          simple
          effect="fade"
          speed={2000}
          autoplay={{ delay: 10000 }}
        />
        <Container className="py-6 py-md-7 text-white z-index-20">
          <Row>
            <Col xl="10">
              <div className="text-center text-lg-start">
                <p className="subtitle letter-spacing-4 mb-2 text-secondary text-shadow">{indexData.hero.subTitle}</p>
                <h1 className="display-3 fw-bold text-shadow">Earnings Call Notes</h1>
                <p className="lead text-shadow mb-0">
                  Notes on the latest earnings calls of S&amp;P 500 and S&amp;P/TSX Composite companies. Open a card to
                  read the note, then go on to the company&apos;s stock page.
                </p>
              </div>
            </Col>
          </Row>
        </Container>
      </section>

      <section className="py-6 bg-gray-100">
        <Container>
          <p className="text-muted text-sm mb-4">{PAGE_DISCLAIMER}</p>

          {unavailable ? (
            <p className="text-muted">Earnings notes are unavailable right now. Please try again shortly.</p>
          ) : (
            <>
              <Row className="g-2 mb-3">
                <Col md={5}>
                  <Form.Control
                    type="search"
                    placeholder="Search company name or ticker"
                    aria-label="Search company name or ticker"
                    value={filters.query}
                    onChange={setFilter('query')}
                  />
                </Col>
                <Col xs={6} md={2}>
                  <Form.Select aria-label="Listing" value={filters.listing} onChange={setFilter('listing')}>
                    {LISTINGS.map(([value, label]) => (
                      <option key={value} value={value}>
                        {label}
                      </option>
                    ))}
                  </Form.Select>
                </Col>
                <Col xs={6} md={3}>
                  <Form.Select aria-label="Sector" value={filters.sector} onChange={setFilter('sector')}>
                    <option value="all">All sectors</option>
                    {sectors.map((sector) => (
                      <option key={sector} value={sector}>
                        {sector}
                      </option>
                    ))}
                  </Form.Select>
                </Col>
                <Col xs={6} md={2}>
                  <Form.Select aria-label="Lean" value={filters.lean} onChange={setFilter('lean')}>
                    {LEANS.map(([value, label]) => (
                      <option key={value} value={value}>
                        {label}
                      </option>
                    ))}
                  </Form.Select>
                </Col>
              </Row>
              <p className="text-sm text-muted mb-4">
                {filtered.length} {filtered.length === 1 ? 'company' : 'companies'}
              </p>

              {filtered.length === 0 ? (
                <div className="text-center py-5">
                  <p className="mb-3">No companies match.</p>
                  <Button variant="outline-primary" size="sm" onClick={clearFilters}>
                    Clear filters
                  </Button>
                </div>
              ) : (
                <Row xs={1} md={2} lg={3} className="g-4">
                  {filtered.slice(0, shown).map((company, i) => (
                    <Col key={company.symbol}>
                      <NoteCard company={company} eager={i < 3} onOpen={openNote} />
                    </Col>
                  ))}
                </Row>
              )}

              {shown < filtered.length && (
                <div className="text-center mt-5">
                  <Button variant="outline-primary" onClick={() => setShown((n) => n + PAGE_SIZE)}>
                    Load more
                  </Button>
                </div>
              )}
            </>
          )}
        </Container>
      </section>

      {open && <NotePopup key={open.symbol} company={open} onHide={closeNote} />}
    </>
  )
}

export default EarningsNotes
