import React from 'react'
import Head from 'next/head'
import Link from 'next/link'
import ErrorPage from 'next/error'
import { Alert, Container, Spinner, Table } from 'react-bootstrap'

import { reviewPageProps } from '@componentsLegacy/Portfolios/reviewPageProps'
import { usePortfolioDiagnostics } from '@hooks/usePortfolioDiagnostics'

export async function getServerSideProps(context) {
  return reviewPageProps(context)
}

const robots = (
  <Head>
    <meta name="robots" content="noindex, nofollow" />
  </Head>
)

const DiagnosticsPage = ({ hidden }) => {
  if (hidden) return <ErrorPage statusCode={404} />
  return <DiagnosticsList />
}

const DiagnosticsList = () => {
  const { runs, loading, notFound, error } = usePortfolioDiagnostics()

  if (notFound) return <ErrorPage statusCode={404} />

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
        <title>Diagnostics - Portfolio Manager</title>
      </Head>
      <Container className="py-4">
        <p className="fs-13px mb-1">
          <Link href="/portfolios/review">← All builds</Link>
        </p>
        <h4 className="mb-1">Diagnostics</h4>
        <p className="text-muted fs-13px">Research diagnostics for staff. Not investment advice.</p>
        {error ? <Alert variant="danger">The diagnostics could not be loaded.</Alert> : null}
        {!error && runs.length === 0 ? (
          <p className="text-muted">Diagnostics are only available when Django runs in local mode</p>
        ) : null}
        {runs.length > 0 ? (
          <Table size="sm" className="align-middle">
            <thead>
              <tr>
                <th>Title</th>
                <th>Kind</th>
                <th>Created</th>
              </tr>
            </thead>
            <tbody>
              {runs.map((run) => (
                <tr key={run.run_id}>
                  <td>
                    <Link href={`/portfolios/review/diagnostics/${run.run_id}`}>{run.title || run.run_id}</Link>
                  </td>
                  <td>{run.kind || '—'}</td>
                  <td>{run.created_at || '—'}</td>
                </tr>
              ))}
            </tbody>
          </Table>
        ) : null}
      </Container>
    </>
  )
}

export default DiagnosticsPage
