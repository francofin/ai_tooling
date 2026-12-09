import cookie from 'cookie'

const NAV = { light: true, classes: 'shadow', color: 'white' }

/**
 * getServerSideProps for the staff review pages.
 *
 * A visitor with no `access` cookie gets a 404 straight from the server, and a
 * neutral title for everyone else until the build data loads, so nothing hints
 * that the pages exist. Staff access itself is checked by Django through the
 * /api/portfolios proxy.
 *
 * A 404 status with our own prop rather than `notFound: true`: that hands off
 * to the App Router's not-found path, which throws inside AppProviders and
 * surfaces as a 500. Same workaround as indexes/[slug].js.
 */
export const reviewPageProps = ({ req, res }) => {
  const { access } = cookie.parse(req.headers.cookie || '')
  if (!access) {
    res.statusCode = 404
    return { props: { nav: NAV, title: 'Not found', hidden: true } }
  }
  return { props: { nav: NAV, loggedUser: true, title: 'Fintank', hidden: false } }
}

export default reviewPageProps
