import axios from 'axios'

import indexMetaData from '@data/index-meta.json'
import { buildSitemapEntries, renderSitemapXml } from '@utils/sitemap.mjs'

const API = process.env.NEXT_PUBLIC_FINTANK_API_URL

// One list from the API; a failure leaves that section out rather than
// failing the whole sitemap. A 503 from either endpoint still carries an
// empty list, which the caller treats the same way. The timeout is generous:
// an uncached portfolio list reads S3 and can take several seconds, and
// crawlers wait for a sitemap.
const fetchList = async (path, key) => {
  try {
    const response = await axios.get(`${API}${path}`, { timeout: 15000 })
    return Array.isArray(response.data?.[key]) ? response.data[key] : []
  } catch (error) {
    console.error(`sitemap.xml: could not load ${path}`, error.message)
    return []
  }
}

// Built per request (research posts and portfolios are published without a
// rebuild) and cached for an hour by anything in front of the server.
export async function getServerSideProps({ res }) {
  const [posts, portfolios] = await Promise.all([
    fetchList('/journals/', 'indexes'),
    fetchList('/portfolios/', 'portfolios'),
  ])
  const xml = renderSitemapXml(buildSitemapEntries({ indexSlugs: Object.keys(indexMetaData), posts, portfolios }))

  res.setHeader('Content-Type', 'application/xml; charset=utf-8')
  res.setHeader('Cache-Control', 'public, max-age=3600')
  res.write(xml)
  res.end()
  return { props: {} }
}

const Sitemap = () => null
export default Sitemap
