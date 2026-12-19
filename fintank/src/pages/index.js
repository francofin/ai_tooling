import React from 'react'
import axios from 'axios'
import data from '../data/index.json'
import RichSwiper from '../componentsLegacy/RichSwiper'
import IndexReturnsSidePanel from '../componentsLegacy/Homepage/IndexReturnsSidePanel'
import MarketTicker from '../componentsLegacy/Homepage/MarketTicker'
import IndexChartsSection from '../componentsLegacy/Homepage/IndexChartsSection'
import SectorPerformanceSection from '../componentsLegacy/Homepage/SectorPerformanceSection'
import MoversSection from '../componentsLegacy/Homepage/MoversSection'
import NewsSection from '../componentsLegacy/Homepage/NewsSection'
import JumbotronSection from '../componentsLegacy/Homepage/JumbotronSection'
// Shared with the profile rail's feed so both show the same set of articles.
import { filterDisplayableArticles } from '../utils/newsArticles'
import { toNewsCards } from '@utils/newsCards.mjs'
import { organizationJsonLd, websiteJsonLd } from '@utils/seo.mjs'

const fetcher = async (url) => {
  const res = await axios.get(url)
  return res.data
}

export async function getServerSideProps() {
  const base = process.env.NEXT_PUBLIC_FINTANK_API_URL
  const [us, tsx] = await Promise.allSettled([
    fetcher(`${base}/movers/today/?market=us`),
    fetcher(`${base}/movers/today/?market=tsx`),
  ])
  const moverData = {
    us: us.status === 'fulfilled' ? (us.value ?? null) : null,
    tsx: tsx.status === 'fulfilled' ? (tsx.value ?? null) : null,
  }

  let responseNews = []
  try {
    responseNews = (await fetcher(`${process.env.NEXT_PUBLIC_FINTANK_API_URL}/get_articles/fmp`)) ?? []
  } catch (_) {}

  return {
    props: {
      nav: { dark: true, fixed: 'false', color: 'transparent' },
      noPaddingTop: true,
      headerClasses: 'header-absolute',
      title: 'Fintank',
      canonicalPath: '/',
      jsonLd: [organizationJsonLd(), websiteJsonLd()],
      moverData,
      // Filtered and cut to the 64 cards shown: the full feed was ~780 KB.
      newsCards: toNewsCards(filterDisplayableArticles(responseNews)),
    },
  }
}

const Index = ({ moverData, newsCards }) => {
  return (
    <React.Fragment>
      {/* The page's main heading for search engines and screen readers; the
          rotating hero carries the visible headings. */}
      <h1 className="visually-hidden">Stock and market research for US and Canadian investors</h1>
      <div style={{ position: 'relative' }}>
        <RichSwiper
          className="multi-slider"
          data={data.swiper}
          perView={1}
          spaceBetween={0}
          centeredSlides
          loop
          speed={2500}
          autoplay={5000}
          effect="fade"
          parallax
          paginationClass="swiper-pagination-white"
          priority
        />
        <IndexReturnsSidePanel />
        <MarketTicker />
      </div>
      <IndexChartsSection />
      <SectorPerformanceSection />
      <MoversSection moverData={moverData} data={data} />
      <NewsSection articles={newsCards} data={data} />
      <JumbotronSection data={data} />
    </React.Fragment>
  )
}

export default Index
