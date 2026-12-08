import React, { useState } from 'react'
import Head from 'next/head'
import Link from 'next/link'
import ErrorPage from 'next/error'
import { Alert, Badge, Container, Form, Spinner, Table } from 'react-bootstrap'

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
  const [selected, setSelected] = useState([])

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

  const idOf = (build) => `${build.portfolio_id}/${build.build_id}`
  const toggle = (id) =>
    setSelected((current) => (current.includes(id) ? current.filter((item) => item !== id) : [...current, id]))
  const canCompare = selected.length >= 2 && selected.length <= 4
  const compareHref = `/portfolios/review/compare?${selected.map((id) => `b=${id}`).join('&')}`

  return (
    <>
      {robots}
      <Head>
        <title>Portfolio review - Portfolio Manager</title>
      </Head>
      <Container className="py-4">
        <h4 className="mb-1">Portfolio review</h4>
        <p className="text-muted fs-13px">Staged builds, newest first. Nothing here is published.</p>
        <p className="fs-13px">
          <Link href="/portfolios/review/diagnostics">Diagnostics</Link>
          {' · '}
          {canCompare ? (
            <Link href={compareHref}>Compare selected ({selected.length})</Link>
          ) : (
            <span className="text-muted">Select 2 to 4 builds to compare</span>
          )}
        </p>
        {error ? <Alert variant="danger">The builds could not be loaded.</Alert> : null}
        {!error && builds.length === 0 ? <p className="text-muted">No staged builds.</p> : null}
        {builds.length > 0 ? (
          <Table size="sm" className="align-middle">
            <thead>
              <tr>
                <th />
                <th>Portfolio</th>
                <th>Build</th>
                <th>Created</th>
                <th>Checks</th>
                <th>Inception</th>
                <th>Source</th>
              </tr>
            </thead>
            <tbody>
              {builds.map((build) => (
                <tr key={idOf(build)}>
                  <td>
                    <Form.Check
                      type="checkbox"
                      aria-label={`Select ${idOf(build)} to compare`}
                      checked={selected.includes(idOf(build))}
                      disabled={!selected.includes(idOf(build)) && selected.length >= 4}
                      onChange={() => toggle(idOf(build))}
                    />
                  </td>
                  <td>{build.portfolio_id}</td>
                  <td>
                    <Link href={`/portfolios/review/${build.portfolio_id}/${build.build_id}`}>{build.build_id}</Link>
                  </td>
                  <td>{build.created_at || '—'}</td>
                  <td>
                    <Badge bg={VERDICT_VARIANT[build.checks_verdict] || 'secondary'}>{build.checks_verdict}</Badge>
                  </td>
                  <td>{build.inception_date || '—'}</td>
                  <td>
                    <Badge bg={build.source === 'local' ? 'info' : 'secondary'}>
                      {build.source === 'local' ? 'local' : 'staged'}
                    </Badge>
                  </td>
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
