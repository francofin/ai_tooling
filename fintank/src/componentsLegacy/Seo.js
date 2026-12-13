import React from 'react'
import Head from 'next/head'
import { useRouter } from 'next/router'

import {
  DEFAULT_DESCRIPTION,
  DEFAULT_OG_IMAGE,
  SITE_NAME,
  absoluteUrl,
  clampDescription,
  isNoindexRoute,
  pageTitle,
  serializeJsonLd,
  stripQuery,
} from '@utils/seo.mjs'

/**
 * Title, description, canonical URL, robots and link-preview tags for one page.
 *
 * Layout renders it once from pageProps (title, description, canonicalPath,
 * ogImage, ogType, publishedTime, noindex). A page may also render its own
 * <Seo> to override: every tag carries a `key`, and next/head keeps the last
 * one rendered, which is the page's.
 *
 * canonicalPath: a path like "/stock-data/AAPL"; defaults to the current URL
 * without its query string. Pass null to leave the canonical out.
 *
 * jsonLd: one structured-data object or an array of them (see the builders in
 * utils/seo.mjs). Left out on noindex pages.
 */
const Seo = ({
  title,
  description,
  canonicalPath,
  ogImage,
  ogType = 'website',
  publishedTime,
  noindex = false,
  jsonLd,
}) => {
  const router = useRouter()
  const fullTitle = pageTitle(title)
  const desc = clampDescription(description || DEFAULT_DESCRIPTION)
  const robotsOff = noindex || isNoindexRoute(router?.pathname)
  const path = canonicalPath === undefined ? stripQuery(router?.asPath) : canonicalPath
  const url = path ? absoluteUrl(path) : null
  const image = absoluteUrl(ogImage || DEFAULT_OG_IMAGE)
  const structured = robotsOff || !jsonLd ? [] : [].concat(jsonLd)

  return (
    <Head>
      <title key="title">{fullTitle}</title>
      <meta key="description" name="description" content={desc} />
      {robotsOff ? <meta key="robots" name="robots" content="noindex, follow" /> : null}
      {url && !robotsOff ? <link key="canonical" rel="canonical" href={url} /> : null}

      <meta key="og:site_name" property="og:site_name" content={SITE_NAME} />
      <meta key="og:type" property="og:type" content={ogType} />
      <meta key="og:title" property="og:title" content={fullTitle} />
      <meta key="og:description" property="og:description" content={desc} />
      {url && !robotsOff ? <meta key="og:url" property="og:url" content={url} /> : null}
      <meta key="og:image" property="og:image" content={image} />
      {ogType === 'article' && publishedTime ? (
        <meta key="article:published_time" property="article:published_time" content={publishedTime} />
      ) : null}

      <meta key="twitter:card" name="twitter:card" content="summary_large_image" />
      <meta key="twitter:title" name="twitter:title" content={fullTitle} />
      <meta key="twitter:description" name="twitter:description" content={desc} />
      <meta key="twitter:image" name="twitter:image" content={image} />
      {structured.map((data, i) => (
        <script
          key={`jsonld-${i}`}
          type="application/ld+json"
          dangerouslySetInnerHTML={{ __html: serializeJsonLd(data) }}
        />
      ))}
    </Head>
  )
}

export default Seo
