import React, { useMemo, useState } from 'react'
import axios from 'axios'
import cookie from 'cookie'
import ErrorPage from 'next/error'
import { Alert, Badge, Container } from 'react-bootstrap'

import CurrencyToggle from '@componentsLegacy/Portfolios/CurrencyToggle'
import DrawdownChart from '@componentsLegacy/Portfolios/DrawdownChart'
import Disclaimer from '@componentsLegacy/Portfolios/Disclaimer'
import PerformanceChart from '@componentsLegacy/Portfolios/PerformanceChart'
import StatsGrid from '@componentsLegacy/Portfolios/StatsGrid'
import { formatPct } from '@componentsLegacy/Portfolios/format'
import AttributionPanel from '@componentsLegacy/PortfolioPublic/AttributionPanel'
import BenchmarkSelect from '@componentsLegacy/PortfolioPublic/BenchmarkSelect'
import DecisionStories from '@componentsLegacy/PortfolioPublic/DecisionStories'
import HeadlineBoxes from '@componentsLegacy/PortfolioPublic/HeadlineBoxes'
import LockedCard from '@componentsLegacy/PortfolioPublic/LockedCard'
import PortfolioHero from '@componentsLegacy/PortfolioPublic/PortfolioHero'
import PublicHoldings from '@componentsLegacy/PortfolioPublic/PublicHoldings'
import RecentTrades from '@componentsLegacy/PortfolioPublic/RecentTrades'
import { breadcrumbJsonLd } from '@utils/seo.mjs'
import RollingCharts from '@componentsLegacy/PortfolioPublic/RollingCharts'
import Section from '@componentsLegacy/PortfolioPublic/Section'
import {
  benchmarkSeries,
  chartPerformance,
  flatPerformance,
  heroFigures,
  heroLabels,
  lockedSections,
  phase,
  shortLiveStats,
  statsSummary,
  trimPageData,
} from '@utils/portfolioPublic/public.mjs'

const API = process.env.NEXT_PUBLIC_FINTANK_API_URL
const NAV = { light: true, classes: 'shadow', color: 'white' }

export async function getServerSideProps({ params, req, res }) {
  const { access } = cookie.parse(req.headers.cookie || '')
  let response
  try {
    response = await axios.get(`${API}/portfolios/${encodeURIComponent(params.pid)}/`, {
      headers: access ? { Authorization: `Bearer ${access}` } : {},
      validateStatus: () => true,
    })
  } catch (error) {
    console.error(`portfolios/${params.pid}: fetch failed`, error.message)
    return { props: { nav: NAV, title: 'Portfolio', unavailable: true } }
  }
  // A 404 status with our own prop rather than `notFound: true`: that hands off to the
  // App Router's not-found path, which throws inside AppProviders and surfaces as a 500.
  if (response.status === 404) {
    res.statusCode = 404
    return { props: { nav: NAV, title: 'Portfolio not found', noindex: true, notFound404: true } }
  }
  if (response.status !== 200) {
    return { props: { nav: NAV, title: 'Portfolio', unavailable: true } }
  }
  const data = trimPageData(response.data)
  const tagline = data.files?.['summary.json']?.tagline || ''
  const name = data.entry?.name || 'Portfolio'
  const path = `/portfolios/${encodeURIComponent(params.pid)}`
  return {
    props: {
      data,
      nav: NAV,
      title: name,
      // The disclaimer travels with every description that names a portfolio.
      description: `${tagline ? `${tagline}. ` : ''}Results, holdings and the decisions behind this Fintank model portfolio. Research and commentary, not investment advice.`,
      canonicalPath: path,
      jsonLd: breadcrumbJsonLd([
        { name: 'Home', path: '/' },
        { name: 'Model portfolios', path: '/portfolios' },
        { name, path },
      ]),
    },
  }
}

const PortfolioPage = ({ data, notFound404, unavailable }) => {
  if (notFound404) return <ErrorPage statusCode={404} />
  if (unavailable || !data) {
    return (
      <Container className="py-6">
        <Alert variant="secondary">This portfolio is temporarily unavailable. Please try again in a few minutes.</Alert>
      </Container>
    )
  }
  return <Portfolio data={data} />
}

const Portfolio = ({ data }) => {
  const { entry, files, tier } = data
  const subscriber = tier === 'subscriber'
  const summary = files['summary.json']
  const performance = files['performance.json']
  const holdings = files['holdings.json']
  const attribution = files['attribution.json']
  const benchmarks = files['benchmarks.json']
  const decisions = files['decisions.json']
  const trades = files['trades.json']
  const locked = lockedSections(files, tier)

  const [currency, setCurrency] = useState('CAD')
  const [benchKey, setBenchKey] = useState(benchmarks?.default || Object.keys(benchmarks?.series || {})[0])

  const flat = useMemo(() => flatPerformance(performance), [performance])
  const benchSeries = useMemo(
    () => benchmarkSeries(benchKey, performance, benchmarks),
    [performance, benchmarks, benchKey],
  )
  const chartData = useMemo(() => chartPerformance(performance, benchSeries), [performance, benchSeries])
  const figures = useMemo(
    () => heroFigures(performance, benchSeries, currency, attribution, entry.as_of),
    [performance, benchSeries, currency, attribution, entry.as_of],
  )
  const statsView = useMemo(
    () => shortLiveStats(statsSummary(summary, benchmarks, benchKey), chartData),
    [summary, benchmarks, benchKey, chartData],
  )

  const live = phase(entry) === 'live'
  const benchName = (benchmarks?.series?.[benchKey]?.name || 'benchmark').split(' (')[0].split(':')[0]
  const since = String(summary?.backtest_start || '').slice(0, 4)
  const labels = heroLabels(entry, summary?.backtest_start)
  const tag = (text) => (text ? `, ${text}` : '')
  const heroFigureRows = [
    [`Annualized since inception (${since})${tag(labels.annual)} (${currency})`, formatPct(figures.annual)],
    [
      `Annualized since inception, ${benchName}${tag(labels.annual)} (${currency})${figures.benchmarkNote ? `, ${figures.benchmarkNote}` : ''}`,
      formatPct(figures.benchmarkAnnual),
    ],
    [`last 12 months${tag(labels.lastYear)} (${currency})`, formatPct(figures.lastYear)],
  ]
  const tagline = summary?.tagline || ''

  return (
    <>
      <PortfolioHero name={entry.name} tagline={tagline} figures={heroFigureRows} />
      <section className="py-5 bg-gray-100">
        <Container>
          <div className="d-flex flex-wrap justify-content-between align-items-center mb-3 gap-2">
            <div>
              <span className="text-muted">Results as of {entry.as_of}</span>{' '}
              {live ? <Badge bg="success">Live since {entry.inception_date}</Badge> : <Badge bg="dark">Backtest</Badge>}
              {live ? <span className="text-muted fs-13px ms-2">Results before that date are backtest.</span> : null}
            </div>
            <CurrencyToggle value={currency} onChange={setCurrency} />
          </div>
          <BenchmarkSelect benchmarks={benchmarks} value={benchKey} onChange={setBenchKey} />

          <HeadlineBoxes summary={summary} currency={currency} />

          <PerformanceChart performance={chartData} summary={summary} currency={currency} />
          <DrawdownChart performance={chartData} currency={currency} />
          <RollingCharts flat={flat} benchSeries={benchSeries} currency={currency} />

          <AttributionPanel
            attribution={attribution}
            flat={flat}
            benchSeries={benchSeries}
            currency={currency}
            subscriber={subscriber}
          />
          <DecisionStories decisions={decisions} subscriber={subscriber} />
          <PublicHoldings holdings={holdings} subscriber={subscriber} />
          <RecentTrades trades={trades} locked={locked.includes('trades')} />

          <Section
            title="Full statistics"
            subtitle={`Compared with ${benchmarks?.series?.[benchKey]?.name || 'the benchmark'}.`}
            subscriberOnly
          >
            {locked.includes('statistics') ? (
              <LockedCard what="Full statistics and calendar-year returns" />
            ) : (
              <StatsGrid summary={statsView} currency={currency} />
            )}
          </Section>

          <Disclaimer summary={summary} />
        </Container>
      </section>
    </>
  )
}

export default PortfolioPage
