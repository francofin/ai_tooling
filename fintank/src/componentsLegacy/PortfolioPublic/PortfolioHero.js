import React from 'react'
import { Col, Container, Row } from 'react-bootstrap'

import Swiper from '@componentsLegacy/Swiper'
import indexData from '@data/index.json'

const PortfolioHero = ({ name, tagline, figures }) => (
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
            <p className="subtitle letter-spacing-4 mb-2 text-secondary text-shadow">Fintank model portfolios</p>
            <h1 className="display-4 fw-bold text-shadow">{name}</h1>
            {tagline ? <p className="lead text-shadow mb-4">{tagline}</p> : null}
            {figures?.length ? (
              <div className="d-flex flex-wrap gap-4 justify-content-center justify-content-lg-start">
                {figures.map(([label, value]) => (
                  <div key={label}>
                    <div className="fs-2 fw-bold text-shadow lh-1">{value}</div>
                    <div className="text-sm fw-semibold text-shadow">{label}</div>
                  </div>
                ))}
              </div>
            ) : null}
          </div>
        </Col>
      </Row>
    </Container>
  </section>
)

export default PortfolioHero
