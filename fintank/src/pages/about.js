import React from 'react'
import Link from 'next/link'
import { Container, Row, Col } from 'react-bootstrap'
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import {
  faArrowRight,
  faBolt,
  faBriefcase,
  faChartColumn,
  faChartLine,
  faFileLines,
  faFilter,
  faFlask,
  faLayerGroup,
  faLightbulb,
  faMagnifyingGlassDollar,
} from '@fortawesome/free-solid-svg-icons'
import Image from '@componentsLegacy/CustomImage'

export async function getStaticProps() {
  return {
    props: {
      nav: { light: true, classes: 'shadow', color: 'white' },
      title: 'About',
      description:
        'Index dashboards, stock and ETF screeners, factor research, Fund Finder, earnings notes and model portfolios, built for investors in the US and Canada.',
    },
  }
}

// Every figure here is true of the site today; update it when coverage changes.
const FIGURES = [
  { value: '2', label: 'Home markets', note: 'United States and Canada' },
  { value: '7', label: 'Index dashboards', note: 'S&P 500 to MSCI EAFE' },
  { value: '9', label: 'Screenable universes', note: 'Eight equity lists plus ETFs' },
  { value: '17,000+', label: 'Companies in the Fund Finder', note: 'Look through ETF holdings' },
]

const FEATURES = [
  {
    icon: faChartLine,
    title: 'Index dashboards',
    text: 'Performance, sector attribution, top contributors and risk decomposition for seven major indexes.',
    href: '/indexes/sp500',
  },
  {
    icon: faFilter,
    title: 'Screeners',
    text: 'Filter every stock in an index, or thousands of ETFs, by country, sector, size, beta, volume and more.',
    href: '/universe/sp500',
  },
  {
    icon: faMagnifyingGlassDollar,
    title: 'Fund Finder',
    text: 'Find the Canadian and US ETFs that hold the stocks you want, and leave out the ones you do not.',
    href: '/fund-finder',
  },
  {
    icon: faFlask,
    title: 'Factor research',
    text: 'See how stocks ranked on valuation, profitability, dividends and risk have actually performed.',
    href: '/factor-performance',
  },
  {
    icon: faBolt,
    title: 'Biggest movers',
    text: 'The day’s largest gainers and losers across US and TSX large and small caps, with past sessions.',
    href: '/movers',
  },
  {
    icon: faFileLines,
    title: 'Stock pages and earnings notes',
    text: 'Quotes, price history, financial statements, analyst views and notes on each earnings call.',
    href: '/markets',
  },
  {
    icon: faBriefcase,
    title: 'Fintank Portfolios',
    text: 'Model portfolios built on our own research, with performance, holdings and trades on show.',
    note: 'Research and commentary, not investment advice.',
    href: '/portfolios',
  },
  {
    icon: faLightbulb,
    title: 'Insights',
    text: 'Long-form research on the themes moving markets.',
    href: '/research-posts',
  },
  {
    icon: faChartColumn,
    title: 'Charting tools',
    text: 'Compare tickers side by side on one year of prices, plus equity index and economic data charts.',
    href: '/build-comparison',
  },
]

const STEPS = [
  {
    title: 'Start with the market',
    text: 'Check how the indexes, sectors and biggest movers are doing today.',
  },
  {
    title: 'Narrow it down',
    text: 'Screen a universe, test a factor, or find the funds that hold an idea.',
  },
  {
    title: 'Go deep',
    text: 'Open a stock for its statements, analyst views and earnings notes.',
  },
]

const About = () => (
  <>
    <section className="about-hero">
      <Image
        src="/images/homeImages/simpleonthesurface.jpg"
        layout="fill"
        className="bg-image"
        alt=""
        loading="eager"
        priority={true}
      />
      <Container className="about-hero-content text-white">
        <Row>
          <Col xl="9">
            <p className="subtitle letter-spacing-4 mb-3 about-eyebrow">About Fintank</p>
            <h1 className="display-3 fw-bold mb-4">
              Complex made <span className="about-highlight">simple</span>.
            </h1>
            <p className="lead mb-5 about-lead">
              The analysis professional money managers rely on, built for investors in the US and Canada. Fewer
              opinions, more data, so you can make the call yourself.
            </p>
            <div className="d-flex flex-wrap gap-3">
              <Link href="/markets" className="btn btn-primary btn-lg">
                Explore the markets <FontAwesomeIcon icon={faArrowRight} className="ms-2" />
              </Link>
              <Link href="/signup" className="btn btn-outline-light btn-lg">
                Create an account
              </Link>
            </div>
          </Col>
        </Row>
        <Row className="g-3 about-figures">
          {FIGURES.map((figure) => (
            <Col key={figure.label} xs={6} lg={3}>
              <div className="about-figure">
                <div className="about-figure-value">{figure.value}</div>
                <div className="about-figure-label">{figure.label}</div>
                <div className="about-figure-note">{figure.note}</div>
              </div>
            </Col>
          ))}
        </Row>
      </Container>
    </section>

    <section className="py-6">
      <Container>
        <div className="text-center mb-5">
          <p className="subtitle text-primary">What you can do here</p>
          <h2 className="mb-3">One place for the whole research process</h2>
          <p className="text-muted mx-auto about-section-lead">
            From the big picture down to a single earnings call. Every tool below is live on the site today.
          </p>
        </div>
        <Row className="g-4">
          {FEATURES.map((feature) => (
            <Col key={feature.title} md={6} lg={4}>
              <Link href={feature.href} className="about-feature">
                <span className="about-feature-icon">
                  <FontAwesomeIcon icon={feature.icon} />
                </span>
                <h3 className="h5 mb-2">{feature.title}</h3>
                <p className="text-muted mb-3">{feature.text}</p>
                {feature.note ? <p className="text-muted text-sm fst-italic mb-3">{feature.note}</p> : null}
                <span className="about-feature-link">
                  Open <FontAwesomeIcon icon={faArrowRight} className="ms-1" />
                </span>
              </Link>
            </Col>
          ))}
        </Row>
      </Container>
    </section>

    <section className="py-6 bg-gray-100">
      <Container>
        <div className="text-center mb-5">
          <p className="subtitle text-primary">How it works</p>
          <h2>Three steps from headline to decision</h2>
        </div>
        <Row className="g-4 about-steps">
          {STEPS.map((step, i) => (
            <Col key={step.title} md={4}>
              <div className="about-step">
                <span className="about-step-number">{i + 1}</span>
                <h3 className="h5 mb-2">{step.title}</h3>
                <p className="text-muted mb-0">{step.text}</p>
              </div>
            </Col>
          ))}
        </Row>
      </Container>
    </section>

    <section className="py-6">
      <Container>
        <Row className="align-items-center gy-5 gx-lg-5">
          <Col lg={4} className="text-center">
            <div className="about-founder-photo">
              <Image
                src="/images/homeImages/avatar.jpg"
                alt="Francois K. Jack"
                width={600}
                height={600}
                layout="responsive"
                className="rounded-circle"
                sizes="(max-width: 992px) 60vw, 360px"
              />
            </div>
          </Col>
          <Col lg={8}>
            <p className="subtitle text-primary">From the founder</p>
            <blockquote className="about-quote">
              <p>
                Fintank was built with the investor in mind. Its philosophy rests on experience and, above all, on data:
                with more data and less noise, wiser investment decisions can be made.
              </p>
              <p>
                Risk can never be removed entirely. Data lets us measure it, face it and work through it, and that gives
                every investor a better chance of reaching their goals.
              </p>
            </blockquote>
            <p className="fw-bold mb-0">Francois K. Jack</p>
            <p className="text-muted">Founder</p>
          </Col>
        </Row>
      </Container>
    </section>

    <section className="about-cta">
      <Container className="text-center text-white">
        <FontAwesomeIcon icon={faLayerGroup} className="about-cta-icon mb-3" />
        <h2 className="mb-3">Ready to dig in?</h2>
        <p className="lead mb-4 about-lead mx-auto">Start with today’s markets or set up your account.</p>
        <div className="d-flex flex-wrap justify-content-center gap-3">
          <Link href="/markets" className="btn btn-light btn-lg">
            Explore the markets
          </Link>
          <Link href="/signup" className="btn btn-outline-light btn-lg">
            Create an account
          </Link>
        </div>
      </Container>
    </section>

    <section className="py-4">
      <Container>
        <p className="text-muted text-sm text-center mb-1">
          Fintank provides research and commentary, not investment advice.
        </p>
        <p className="text-muted text-sm text-center mb-0">
          Earnings notes are written by AI (Claude) from each company&apos;s earnings call transcript; each is one
          opinion, not investment advice.
        </p>
      </Container>
    </section>
  </>
)

export default About
