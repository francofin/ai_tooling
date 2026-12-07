import React from 'react'
import Head from 'next/head'
import Link from 'next/link'
import ErrorPage from 'next/error'
import { Alert, Badge, Container, Spinner, Table } from 'react-bootstrap'

import { VERDICT_VARIANT } from '@componentsLegacy/Portfolios/format'
import { reviewPageProps } from '@componentsLegacy/Portfolios/reviewPageProps'
import { usePortfolioReview } from '@hooks/usePortfolioReview'

export async function getServerSideProps(context) {
  return reviewPageProps(context)
}

const robots = (
  <Head>
    <meta name="robots" content="noindex, nofollow" />
  </Head>
)

const PortfolioReviewList = ({ hidden }) => {
  if (hidden) return <ErrorPage statusCode={404} />
  return <ReviewList />
}

const ReviewList = () => {
  const { builds, loading, notFound, error } = usePortfolioReview()

  if (notFound) return <ErrorPage statusCode={404} />

  // Nothing but a spinner until the API answers: a visitor who is not staff
  // must not see any sign of the page before the 404.
  if (loading) {
    return (
      <>
        {robots}
        <Container className="py-4">
          <Spinner animation="border" size="sm" />
        </Container>
      </>
    )
  }

  return (
    <>
      {robots}
      <Head>
        <title>Portfolio review - Portfolio Manager</title>
      </Head>
      <Container className="py-4">
        <h4 className="mb-1">Portfolio review</h4>
        <p className="text-muted fs-13px">Staged builds, newest first. Nothing here is published.</p>
        {error ? <Alert variant="danger">The builds could not be loaded.</Alert> : null}
        {!error && builds.length === 0 ? <p className="text-muted">No staged builds.</p> : null}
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
