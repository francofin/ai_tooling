import React, { useState } from 'react'
import axios from 'axios'
import cookie from 'cookie'
import { Alert, Col, Container, Row } from 'react-bootstrap'

import CurrencyToggle from '@componentsLegacy/Portfolios/CurrencyToggle'
import Disclaimer from '@componentsLegacy/Portfolios/Disclaimer'
import PortfolioCard from '@componentsLegacy/PortfolioPublic/PortfolioCard'
import PortfolioHero from '@componentsLegacy/PortfolioPublic/PortfolioHero'

const API = process.env.NEXT_PUBLIC_FINTANK_API_URL
const NAV = { light: true, classes: 'shadow', color: 'white' }
const SUMMARY = {
  disclaimer:
    'Fintank portfolios are hypothetical model portfolios published as research and commentary. They are not investment advice or a recommendation to buy or sell any security. Backtested results are simulated and do not reflect actual trading.',
  known_limits: [
    "Results before a portfolio's inception date are backtests: a simulation of the rules on past data, not live results.",
    'Past performance does not predict future returns.',
  ],
}
const TITLE = 'Fintank model portfolios'
// Search and link-preview tags (componentsLegacy/Seo.js via Layout). The
// disclaimer travels with every description that names the portfolios.
const SEO = {
  title: 'Model portfolios',
  description:
    'Fintank model portfolios: results, holdings and the decisions behind them. Research and commentary, not investment advice.',
  canonicalPath: '/portfolios',
}

export async function getServerSideProps({ req }) {
  const { access } = cookie.parse(req.headers.cookie || '')
  let response
  try {
    response = await axios.get(`${API}/portfolios/`, {
      headers: access ? { Authorization: `Bearer ${access}` } : {},
      validateStatus: () => true,
    })
  } catch (error) {
    console.error('portfolios: fetch failed', error.message)
    return { props: { nav: NAV, ...SEO, unavailable: true } }
  }
  if (response.status !== 200) return { props: { nav: NAV, ...SEO, unavailable: true } }
  return { props: { nav: NAV, ...SEO, portfolios: response.data?.portfolios || [] } }
}

const PortfolioList = ({ portfolios, unavailable }) => {
  const [currency, setCurrency] = useState('CAD')
  return (
    <>
      <PortfolioHero name={TITLE} tagline="Results, holdings and the decisions behind them." />
      <section className="py-5 bg-gray-100">
        <Container>
          {unavailable || !portfolios ? (
            <Alert variant="secondary">Portfolios are temporarily unavailable. Please try again shortly.</Alert>
          ) : portfolios.length === 0 ? (
            <p className="text-muted">No portfolios are published yet.</p>
          ) : (
            <>
              <div className="d-flex justify-content-end mb-3">
                <CurrencyToggle value={currency} onChange={setCurrency} />
              </div>
              <Row className="g-4">
                {portfolios.map((entry) => (
                  <Col md="6" key={entry.portfolio_id}>
                    <PortfolioCard entry={entry} currency={currency} />
                  </Col>
                ))}
              </Row>
            </>
          )}
          <div className="mt-4">
            <Disclaimer summary={SUMMARY} />
          </div>
        </Container>
      </section>
    </>
  )
}

export default PortfolioList
