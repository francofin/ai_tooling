import React from 'react'
import { Container, Row, Col } from 'react-bootstrap'
import {
  Chart as ChartJS,
  CategoryScale,
  LinearScale,
  PointElement,
  LineElement,
  Title,
  Tooltip,
  Legend,
} from 'chart.js'
import EtfHeader from '@componentsLegacy/StockDetail/EtfHeader'
import PriceChart from '@componentsLegacy/StockDetail/PriceChart'
import DateWindowControls from '@componentsLegacy/StockDetail/DateWindowControls'
import { useDateWindow } from '@hooks/useDateWindow'
import MomentumCharts from '@componentsLegacy/StockDetail/MomentumCharts'
import SectorNews from '@componentsLegacy/StockDetail/SectorNews'
import QuoteCard from '@componentsLegacy/StockDetail/QuoteCard'
import { fetchEtfProfile, fetchPrices } from '@utils/stockApi'
import { slimSeries } from '@utils/priceSeries.mjs'

ChartJS.register(CategoryScale, LinearScale, PointElement, LineElement, Title, Tooltip, Legend)

// Title and description: name and ticker plus what the page shows. The
// FMP fund description stays on the page and out of the meta tags.
const symbolSeo = (symbol, name) => {
  const label = name ? `${name} (${symbol})` : symbol
  return {
    title: `${label} ETF price and chart`,
    description: `${label}: ETF price history, moving averages, momentum and fund profile on Fintank.`,
    canonicalPath: `/etf-data/${encodeURIComponent(symbol)}`,
  }
}

export async function getServerSideProps({ params, res }) {
  const ticker = params.ticker

  let profile
  try {
    profile = await fetchEtfProfile(ticker)
  } catch (error) {
    if (!error.isNotFound) throw error
    // Mirrors stock-data/[ticker].js: 404 the status but render our own state.
    // `notFound: true` hands off to the App Router's not-found path, which
    // throws inside AppProviders and surfaces as a 500.
    res.statusCode = 404
    return {
      props: {
        nav: { light: true, classes: 'shadow', color: 'white' },
        title: 'Symbol not found',
        noindex: true,
        unknownSymbol: ticker,
      },
    }
  }

  // Prices are secondary: a fund with a profile but no price parquet should
  // still render its profile rather than fail the whole page.
  let prices = null
  try {
    prices = await fetchPrices(ticker)
  } catch (error) {
    console.error(`[${ticker}] price series unavailable:`, error.message)
  }

  const dates = prices?.dates || []

  return {
    props: {
      nav: { light: true, classes: 'shadow', color: 'white' },
      symbol: profile.symbol || ticker.toUpperCase(),
      ...symbolSeo(profile.symbol || ticker.toUpperCase(), profile.name),
      profile,
      dates,
      // Chart columns only, rounded: the full series was ~1.7 MB of page data.
      series: slimSeries(prices?.series),
      asOfDate: dates.length ? dates[dates.length - 1] : null,
    },
  }
}

const UnknownSymbol = ({ ticker }) => (
  <section>
    <Container className="py-5 text-center">
      <Row>
        <Col lg="6" className="mx-auto">
          <h1 className="mb-3">Fund not found</h1>
          <p className="text-muted">We don&apos;t have coverage for &ldquo;{ticker}&rdquo; yet.</p>
        </Col>
      </Row>
    </Container>
  </section>
)

/**
 * Holdings and sector/geographic allocation are deliberately absent: no backend
 * endpoint serves ETF constituents today, and FMP returns them empty for a
 * chunk of funds anyway (RQP.TO is a held-to-maturity bond fund reporting
 * holdingsCount 0). Price history and fund facts are the panels that hold up
 * across the whole ETF universe, so those are what this page commits to.
 *
 * StatementsSection is omitted on purpose too -- VALID_UNIVERSES has no 'etfs'
 * entry, so financial statements 404 for every fund.
 */
const EtfDetail = ({ symbol, profile, dates, series, asOfDate, unknownSymbol }) => {
  // One date window for the price chart and the momentum panels.
  const dateWindow = useDateWindow(dates, symbol)

  return unknownSymbol ? (
    <UnknownSymbol ticker={unknownSymbol} />
  ) : (
    <section>
      <Container className="py-5">
        <Row>
          <Col>
            {/* Same header + chart / quote sidebar split as stock-data/[ticker].js. */}
            <div className="text-block pb-0">
              {/* gx-lg-5 keeps the header text clear of the quote card. */}
              <Row className="gx-lg-5">
                <Col lg={8}>
                  <EtfHeader profile={profile} asOfDate={asOfDate} />

                  {/* Below lg the quote sits right after the header, not under the chart. */}
                  <div className="d-lg-none pt-4">
                    <QuoteCard symbol={symbol} currency={profile.currency} />
                  </div>

                  {series ? (
                    <PriceChart dates={dates} series={series} range={dateWindow.range}>
                      <DateWindowControls dates={dates} dateWindow={dateWindow} />
                    </PriceChart>
                  ) : (
                    <div className="text-block">
                      <p className="text-muted">No price history available for {symbol}.</p>
                    </div>
                  )}
                </Col>

                <Col lg={4} className="d-none d-lg-block">
                  <div className="sticky-top" style={{ top: '100px' }}>
                    <QuoteCard symbol={symbol} currency={profile.currency} />
                  </div>
                </Col>
              </Row>
            </div>

            {series && <MomentumCharts dates={dates} series={series} range={dateWindow.range} />}

            <SectorNews sector={profile.sector} />
          </Col>
        </Row>
      </Container>
    </section>
  )
}

export default EtfDetail
