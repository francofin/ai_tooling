import React, { useState } from 'react'
import Head from 'next/head'
import Link from 'next/link'
import { useRouter } from 'next/router'
import ErrorPage from 'next/error'
import { Alert, Badge, Container, Spinner, Tab, Tabs } from 'react-bootstrap'

import CurrencyToggle from '@componentsLegacy/Portfolios/CurrencyToggle'
import PerformanceChart from '@componentsLegacy/Portfolios/PerformanceChart'
import DrawdownChart from '@componentsLegacy/Portfolios/DrawdownChart'
import ChoicesPanel from '@componentsLegacy/Portfolios/ChoicesPanel'
import StatsGrid from '@componentsLegacy/Portfolios/StatsGrid'
import TradesTable from '@componentsLegacy/Portfolios/TradesTable'
import HoldingsTable from '@componentsLegacy/Portfolios/HoldingsTable'
import UniverseTable from '@componentsLegacy/Portfolios/UniverseTable'
import ExposuresTable from '@componentsLegacy/Portfolios/ExposuresTable'
import ChecksList from '@componentsLegacy/Portfolios/ChecksList'
import NotInBuild from '@componentsLegacy/Portfolios/NotInBuild'
import ResearchPanel from '@componentsLegacy/Portfolios/ResearchPanel'
import DiffPanel from '@componentsLegacy/Portfolios/DiffPanel'
import Disclaimer from '@componentsLegacy/Portfolios/Disclaimer'
import { VERDICT_VARIANT } from '@componentsLegacy/Portfolios/format'
import { reviewPageProps } from '@componentsLegacy/Portfolios/reviewPageProps'
import { usePortfolioBuild } from '@hooks/usePortfolioReview'

export async function getServerSideProps(context) {
  return reviewPageProps(context)
}

const robots = (
  <Head>
    <meta name="robots" content="noindex, nofollow" />
  </Head>
)

const PortfolioBuildReview = ({ hidden }) => {
  if (hidden) return <ErrorPage statusCode={404} />
  return <BuildReview />
}

const BuildReview = () => {
  const router = useRouter()
  const { pid, buildId } = router.query
  const { build, loading, notFound, error } = usePortfolioBuild(pid, buildId)
  const [currency, setCurrency] = useState('CAD')

  if (notFound) return <ErrorPage statusCode={404} />

  // Nothing but a spinner until the API answers: a visitor who is not staff
  // must not see any sign of the page before the 404.
  if (loading || !build) {
    return (
      <>
        {robots}
        <Container className="py-4">
          {error ? (
            <Alert variant="danger">The build could not be loaded.</Alert>
          ) : (
            <Spinner animation="border" size="sm" />
          )}
        </Container>
      </>
    )
  }

  const { manifest = {}, public: pub = {}, review = {} } = build
  const summary = pub['summary.json']

  return (
    <>
      {robots}
      <Head>
        <title>Portfolio review - Portfolio Manager</title>
      </Head>
      <Container className="py-4">
        <p className="fs-13px mb-1">
          <Link href="/portfolios/review">← All builds</Link>
        </p>
        <div className="d-flex flex-wrap justify-content-between align-items-center mb-3">
          <div>
            <h4 className="mb-1">{summary?.name || manifest.name || manifest.portfolio_id}</h4>
            <span className="text-muted me-2">Build {manifest.build_id}</span>
            <Badge bg={VERDICT_VARIANT[manifest.checks_verdict] || 'secondary'}>
              checks: {manifest.checks_verdict}
            </Badge>
          </div>
          <CurrencyToggle value={currency} onChange={setCurrency} />
        </div>

        <Tabs defaultActiveKey="overview" mountOnEnter className="mb-3">
          <Tab eventKey="overview" title="Overview">
            <PerformanceChart performance={pub['performance.json']} summary={summary} currency={currency} />
            <StatsGrid summary={summary} currency={currency} />
            <DrawdownChart performance={pub['performance.json']} currency={currency} />
          </Tab>
          <Tab eventKey="choices" title="Choices">
            {review['research.json'] ? (
              <ChoicesPanel research={review['research.json']} />
            ) : (
              <NotInBuild title="Choices" file="research.json" />
            )}
            {review['research.json']?.grid ? <ResearchPanel research={review['research.json']} /> : null}
          </Tab>
          <Tab eventKey="trades" title="Trades">
            <TradesTable trades={pub['trades.json']} reasons={review['trade_reasons.json']} />
          </Tab>
          <Tab eventKey="holdings" title="Holdings">
            <HoldingsTable holdings={pub['holdings.json']} universe={review['universe.json']} />
          </Tab>
          <Tab eventKey="universe" title="Universe">
            <UniverseTable universe={review['universe.json']} />
          </Tab>
          <Tab eventKey="checks" title="Exposures & checks">
            <ExposuresTable exposures={review['exposures.json']} />
            <ChecksList checks={review['checks.json']} />
          </Tab>
          <Tab eventKey="changes" title="Changes">
            <DiffPanel diff={review['diff.json']} />
          </Tab>
        </Tabs>
        <Disclaimer summary={summary} />
      </Container>
    </>
  )
}

export default PortfolioBuildReview
