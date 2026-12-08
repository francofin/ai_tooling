import React from 'react'
import Head from 'next/head'
import Link from 'next/link'
import { useRouter } from 'next/router'
import ErrorPage from 'next/error'
import { Alert, Container, Spinner, Tab, Tabs } from 'react-bootstrap'

import ViewSection from '@componentsLegacy/Portfolios/ViewSection'
import { reviewPageProps } from '@componentsLegacy/Portfolios/reviewPageProps'
import { usePortfolioDiagnosticsRun } from '@hooks/usePortfolioDiagnostics'

export async function getServerSideProps(context) {
  return reviewPageProps(context)
}

const robots = (
  <Head>
    <meta name="robots" content="noindex, nofollow" />
  </Head>
)

const DiagnosticsRunPage = ({ hidden }) => {
  if (hidden) return <ErrorPage statusCode={404} />
  return <DiagnosticsRun />
}

const DiagnosticsRun = () => {
  const router = useRouter()
  const { runId } = router.query
  const { view, loading, notFound, error } = usePortfolioDiagnosticsRun(runId)

  if (notFound) return <ErrorPage statusCode={404} />

  if (loading || !view) {
    return (
      <>
        {robots}
        <Container className="py-4">
          {error ? (
            <Alert variant="danger">The diagnostics could not be loaded.</Alert>
          ) : (
            <Spinner animation="border" size="sm" />
          )}
        </Container>
      </>
    )
  }

  const sections = Array.isArray(view.sections) ? view.sections : []
  const warnings = Array.isArray(view.warnings) ? view.warnings : []
  const notes = Array.isArray(view.notes) ? view.notes : []
  const ungrouped = sections.filter((section) => !section?.group)
  const groups = []
  sections.forEach((section) => {
    if (section?.group && !groups.includes(section.group)) groups.push(section.group)
  })

  const draw = (list) => list.map((section, index) => <ViewSection key={index} section={section} />)

  return (
    <>
      {robots}
      <Head>
        <title>Diagnostics - Portfolio Manager</title>
      </Head>
      <Container className="py-4">
        <p className="fs-13px mb-1">
          <Link href="/portfolios/review/diagnostics">← All diagnostics</Link>
        </p>
        <h4 className="mb-1">{view.title || runId}</h4>
        <p className="text-muted fs-13px mb-3">
          {[view.kind, view.created_at].filter(Boolean).join(' · ')}
          {view.kind || view.created_at ? ' · ' : ''}Research diagnostics for staff. Not investment advice.
        </p>
        {warnings.map((text, index) => (
          <Alert key={`w${index}`} variant="warning">
            {String(text)}
          </Alert>
        ))}
        {notes.map((text, index) => (
          <p key={`n${index}`} className="text-muted fs-13px">
            {String(text)}
          </p>
        ))}
        {draw(ungrouped)}
        {groups.length > 0 ? (
          <Tabs defaultActiveKey={groups[0]} mountOnEnter className="mb-3">
            {groups.map((group) => (
              <Tab key={group} eventKey={group} title={group} className="pt-3">
                {draw(sections.filter((section) => section?.group === group))}
              </Tab>
            ))}
          </Tabs>
        ) : null}
      </Container>
    </>
  )
}

export default DiagnosticsRunPage
