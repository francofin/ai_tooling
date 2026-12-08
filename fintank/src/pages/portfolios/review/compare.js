import React, { useMemo, useState } from 'react'
import Head from 'next/head'
import Link from 'next/link'
import dynamic from 'next/dynamic'
import { useRouter } from 'next/router'
import ErrorPage from 'next/error'
import { Alert, Card, Col, Container, Row, Spinner, Table } from 'react-bootstrap'

import CurrencyToggle from '@componentsLegacy/Portfolios/CurrencyToggle'
import Disclaimer from '@componentsLegacy/Portfolios/Disclaimer'
import NotInBuild from '@componentsLegacy/Portfolios/NotInBuild'
import YearBars from '@componentsLegacy/Portfolios/YearBars'
import { PERCENT_KEYS } from '@componentsLegacy/Portfolios/StatsGrid'
import { formatPct, formatValue, titleCase } from '@componentsLegacy/Portfolios/format'
import { reviewPageProps } from '@componentsLegacy/Portfolios/reviewPageProps'
import { usePortfolioBuilds } from '@hooks/usePortfolioBuilds'
import { drawdownSeries, holdingsOverlap, parseCompareQuery, yearlyRows } from '@utils/portfolioReview/review.mjs'

const ReactApexChart = dynamic(() => import('react-apexcharts'), { ssr: false })

const COLORS = ['#0d6efd', '#198754', '#fd7e14', '#6f42c1', '#9aa0a6']

export async function getServerSideProps(context) {
  return reviewPageProps(context)
}

const robots = (
  <Head>
    <meta name="robots" content="noindex, nofollow" />
  </Head>
)

const PortfolioCompare = ({ hidden }) => {
  if (hidden) return <ErrorPage statusCode={404} />
  return <Compare />
}

// Backtest segment only: the live segment restarts at 1.0, so it is not comparable across builds.
const backtestPoints = (performance, values, transform) => {
  const { dates, segment = [] } = performance || {}
  if (!dates || !values) return []
  const idx = []
  dates.forEach((_, i) => segment[i] === 'backtest' && idx.push(i))
  const ys = transform ? transform(idx.map((i) => values[i])) : idx.map((i) => values[i])
  const points = []
  idx.forEach((i, k) => {
    if (typeof ys[k] === 'number') points.push({ x: new Date(dates[i]).getTime(), y: ys[k] })
  })
  return points
}

const LineCard = ({ title, caption, series, formatY, height = 340 }) => {
  const options = useMemo(
    () => ({
      chart: { type: 'line', height, toolbar: { show: false }, zoom: { enabled: false } },
      stroke: { width: 2, curve: 'straight' },
      colors: COLORS,
      xaxis: { type: 'datetime' },
      yaxis: { labels: { formatter: (v) => (typeof v === 'number' ? formatY(v, true) : v) } },
      legend: { position: 'top' },
      tooltip: { x: { format: 'yyyy-MM-dd' }, y: { formatter: (v) => formatY(v) } },
    }),
    [formatY, height]
  )
  if (!series.some((row) => row.data.length > 0)) return <NotInBuild title={title} file="performance.json" />
  return (
    <Card className="border-0 shadow-sm mb-4">
      <Card.Body>
        <h5 className="mb-1">{title}</h5>
        <p className="text-muted fs-13px">{caption}</p>
        <ReactApexChart type="line" height={height} series={series} options={options} />
      </Card.Body>
    </Card>
  )
}

const growthFormat = (v) => (typeof v === 'number' ? v.toFixed(2) : '—')
const ddFormat = (v, axis) => formatPct(v, axis ? 0 : 1)

const statCell = (stats, key) => {
  if (!stats) return '—'
  return PERCENT_KEYS.has(key) ? formatPct(stats[key]) : formatValue(stats[key])
}

const StatsTable = ({ title, segment, labels, summaries, currency }) => {
  const perBuild = summaries.map((s) => s?.stats?.[currency]?.[segment])
  const keys = []
  perBuild.forEach((stats) => {
    Object.entries(stats || {}).forEach(([key, value]) => {
      if ((value === null || typeof value !== 'object') && !keys.includes(key)) keys.push(key)
    })
  })
  if (!keys.length) return null
  return (
    <>
      <h6 className="mt-3">{title}</h6>
      <div className="table-responsive">
        <Table size="sm" className="align-middle text-end">
          <thead>
            <tr>
              <th className="text-start" />
              {labels.map((label) => (
                <th key={label}>{label}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {keys.map((key) => (
              <tr key={key}>
                <td className="text-start text-capitalize">{titleCase(key)}</td>
                {perBuild.map((stats, i) => (
                  <td key={labels[i]}>{statCell(stats, key)}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </Table>
      </div>
    </>
  )
}

const YearsTable = ({ labels, summaries, currency }) => {
  const { years, rows } = useMemo(() => {
    const byName = {}
    labels.forEach((label, i) => {
      byName[label] = summaries[i]?.stats?.[currency]?.full?.calendar_year_returns || {}
    })
    return yearlyRows(byName)
  }, [labels, summaries, currency])
  if (!years.length) return null
  return (
    <>
      <h6 className="mt-4">Calendar-year returns ({currency}, full period)</h6>
      <div className="table-responsive">
        <Table size="sm" className="align-middle text-end">
          <thead>
            <tr>
              <th className="text-start">Year</th>
              {labels.map((label) => (
                <th key={label}>{label}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.year}>
                <td className="text-start">{row.year}</td>
                {labels.map((label) => (
                  <td key={label}>{formatPct(row[label])}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </Table>
      </div>
    </>
  )
}

const SymbolList = ({ title, symbols }) => (
  <Col md={4} className="mb-3">
    <h6>
      {title} ({symbols.length})
    </h6>
    <p className="fs-13px mb-0">{symbols.length ? symbols.join(', ') : '—'}</p>
  </Col>
)

const Overlap = ({ labels, builds }) => {
  const [a, b] = builds
  const listA = a?.public?.['holdings.json']
  const listB = b?.public?.['holdings.json']
  if (!Array.isArray(listA) || !Array.isArray(listB)) return <NotInBuild title="Holdings overlap" file="holdings.json" />
  const { both, onlyA, onlyB } = holdingsOverlap(listA, listB, 'symbol')
  return (
    <Card className="border-0 shadow-sm mb-4">
      <Card.Body>
        <h5 className="mb-1">Holdings overlap</h5>
        <p className="text-muted fs-13px">
          {labels[0]} against {labels[1]}.
        </p>
        <Row>
          <SymbolList title="In both" symbols={both} />
          <SymbolList title={`Only ${labels[0]}`} symbols={onlyA} />
          <SymbolList title={`Only ${labels[1]}`} symbols={onlyB} />
        </Row>
      </Card.Body>
    </Card>
  )
}

const buildLabels = (ids, builds) => {
  const samePid = new Set(ids.map((id) => id.pid)).size === 1
  const base = builds.map((build, i) => {
    const rules = build?.manifest?.rules_version
    const id = samePid ? ids[i].buildId : `${ids[i].pid}/${ids[i].buildId}`
    return rules ? `${id} (rules ${rules})` : id
  })
  // Two builds can share a label; keep columns and chart series distinct.
  return base.map((label, i) => (base.indexOf(label) === i ? label : `${label} #${i + 1}`))
}

const Compare = () => {
  const router = useRouter()
  const ids = useMemo(() => (router.isReady ? parseCompareQuery(router.query) : []), [router.isReady, router.query])
  const { builds, loading, notFound, error } = usePortfolioBuilds(ids.length >= 2 ? ids : [])
  const [currency, setCurrency] = useState('CAD')

  const labels = useMemo(() => buildLabels(ids, builds), [ids, builds])
  const summaries = useMemo(() => builds.map((b) => b?.public?.['summary.json']), [builds])

  const growth = useMemo(() => {
    const rows = builds.map((b, i) => {
      const perf = b?.public?.['performance.json']
      return { name: labels[i], data: backtestPoints(perf, perf?.[currency]?.portfolio) }
    })
    const perf0 = builds[0]?.public?.['performance.json']
    rows.push({ name: `Benchmark (${labels[0]})`, data: backtestPoints(perf0, perf0?.[currency]?.benchmark) })
    return rows
  }, [builds, labels, currency])

  const drawdown = useMemo(() => {
    const rows = builds.map((b, i) => {
      const perf = b?.public?.['performance.json']
      return { name: labels[i], data: backtestPoints(perf, perf?.[currency]?.portfolio, drawdownSeries) }
    })
    const perf0 = builds[0]?.public?.['performance.json']
    rows.push({ name: `Benchmark (${labels[0]})`, data: backtestPoints(perf0, perf0?.[currency]?.benchmark, drawdownSeries) })
    return rows
  }, [builds, labels, currency])

  const turnover = useMemo(() => {
    const byName = {}
    builds.forEach((b, i) => {
      const t = b?.review?.['research.json']?.trading?.annual_turnover
      if (t && typeof t === 'object' && Object.keys(t).length) byName[labels[i]] = t
    })
    return byName
  }, [builds, labels])

  if (!router.isReady) return <>{robots}</>
  if (notFound) return <ErrorPage statusCode={404} />

  if (ids.length < 2) {
    return (
      <>
        {robots}
        <Container className="py-4">
          <Alert variant="secondary">
            Pick two to four builds to compare. <Link href="/portfolios/review">Back to all builds</Link>
          </Alert>
        </Container>
      </>
    )
  }

  // Nothing but a spinner until the API answers: a visitor who is not staff
  // must not see any sign of the page before the 404.
  if (loading || builds.length !== ids.length) {
    return (
      <>
        {robots}
        <Container className="py-4">
          {error ? <Alert variant="danger">The builds could not be loaded.</Alert> : <Spinner animation="border" size="sm" />}
        </Container>
      </>
    )
  }

  return (
    <>
      {robots}
      <Head>
        <title>Compare builds - Portfolio Manager</title>
      </Head>
      <Container className="py-4">
        <p className="fs-13px mb-1">
          <Link href="/portfolios/review">← All builds</Link>
        </p>
        <div className="d-flex flex-wrap justify-content-between align-items-center mb-3">
          <h4 className="mb-0">Compare builds</h4>
          <CurrencyToggle value={currency} onChange={setCurrency} />
        </div>

        <LineCard
          title={`Growth of 1 (${currency})`}
          caption="Backtest segment only, so the lines stay comparable; the live segment restarts at 1.0 and is left out. Benchmark is the first build's."
          series={growth}
          formatY={growthFormat}
        />
        <LineCard
          title={`Drawdown (${currency})`}
          caption="Fall from the previous peak over the backtest segment. Benchmark is the first build's."
          series={drawdown}
          formatY={ddFormat}
          height={260}
        />

        <Card className="border-0 shadow-sm mb-4">
          <Card.Body>
            <h5 className="mb-1">Statistics ({currency})</h5>
            {summaries.some((s) => s?.stats?.[currency]) ? (
              <>
                <StatsTable title="Full period" segment="full" labels={labels} summaries={summaries} currency={currency} />
                <StatsTable title="Test period" segment="test" labels={labels} summaries={summaries} currency={currency} />
                <YearsTable labels={labels} summaries={summaries} currency={currency} />
              </>
            ) : (
              <p className="text-muted fs-13px mb-0">Not in these builds (summary.json was not written).</p>
            )}
          </Card.Body>
        </Card>

        {Object.keys(turnover).length ? (
          <YearBars title="Annual turnover" byName={turnover} format="pct" />
        ) : (
          <NotInBuild title="Turnover" file="research.json: trading.annual_turnover" />
        )}

        <Overlap labels={labels} builds={builds} />
        <Disclaimer summary={summaries[0]} />
      </Container>
    </>
  )
}

export default PortfolioCompare
