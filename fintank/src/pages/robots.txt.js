import { renderRobotsTxt } from '@utils/sitemap.mjs'

export async function getServerSideProps({ res }) {
  res.setHeader('Content-Type', 'text/plain; charset=utf-8')
  res.setHeader('Cache-Control', 'public, max-age=86400')
  res.write(renderRobotsTxt())
  res.end()
  return { props: {} }
}

const Robots = () => null
export default Robots
