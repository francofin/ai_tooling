import React from 'react'
import Head from 'next/head'
import Link from 'next/link'
import ErrorPage from 'next/error'
import { Alert, Badge, Container, Spinner, Table } from 'react-bootstrap'

import { VERDICT_VARIANT } from '@componentsLegacy/Portfolios/format'
import { usePortfolioReview } from '@hooks/usePortfolioReview'

export async function getStaticProps() {
  return {
    props: {
      nav: {
        light: true,
        classes: 'shadow',
        color: 'white',
      },
      loggedUser: true,
      title: 'Portfolio review',
    },
  }
}

const PortfolioReviewList = () => {
  const { builds, loading, notFound, error } = usePortfolioReview()

  if (notFound) return <ErrorPage statusCode={404} />

  return (
    <>
      <Head>
        <meta name="robots" content="noindex, nofollow" />
      </Head>
      <Container className="py-4">
        <h4 className="mb-1">Portfolio review</h4>
        <p className="text-muted fs-13px">Staged builds, newest first. Nothing here is published.</p>
        {loading ? <Spinner animation="border" size="sm" /> : null}
        {error ? <Alert variant="danger">The builds could not be loaded.</Alert> : null}
        {!loading && !error && builds.length === 0 ? <p className="text-muted">No staged builds.</p> : null}
        {builds.length > 0 ? (
          <Table size="sm" className="align-middle">
            <thead>
              <tr>
                <th>Portfolio</th>
                <th>Build</th>
                <th>Created</th>
                <th>Checks</th>
                <th>Inception</th>
              </tr>
            </thead>
            <tbody>
              {builds.map((build) => (
                <tr key={`${build.portfolio_id}/${build.build_id}`}>
                  <td>{build.portfolio_id}</td>
                  <td>
                    <Link href={`/portfolios/review/${build.portfolio_id}/${build.build_id}`}>{build.build_id}</Link>
                  </td>
                  <td>{build.created_at || '—'}</td>
                  <td>
                    <Badge bg={VERDICT_VARIANT[build.checks_verdict] || 'secondary'}>{build.checks_verdict}</Badge>
                  </td>
                  <td>{build.inception_date || '—'}</td>
                </tr>
              ))}
            </tbody>
          </Table>
        ) : null}
      </Container>
    </>
  )
}

export default PortfolioReviewList
