// The home page news cards, cut down to what a card shows before it is sent to
// the browser. The feed returns ~300 full articles (~780 KB of page data);
// the section shows 64 cards, and a card needs only its headline, image,
// source, date, link and a one-line teaser. The pop-up fetches the article
// text itself when opened (ArticleModal's extraction), so no body is sent.

export const NEWS_CARD_LIMIT = 64
export const TEASER_LENGTH = 115

const stripHtml = (html) =>
  String(html || '')
    .replace(/<[^>]*>/g, ' ')
    .replace(/&nbsp;/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()

const text = (v) => (typeof v === 'string' && v.trim() ? v.trim() : null)

// articles: already filtered for display (filterDisplayableArticles).
export const toNewsCards = (articles, limit = NEWS_CARD_LIMIT) =>
  (Array.isArray(articles) ? articles : []).slice(0, limit).map((a) => {
    const teaser = stripHtml(a?.content || a?.text || a?.description || a?.snippet)
    return {
      title: text(a?.title),
      image: text(a?.image),
      site: text(a?.site),
      link: text(a?.link) || text(a?.url),
      published_at: text(a?.published_at) || text(a?.date),
      // NewsPost shows the first 115 characters of `content` as plain text.
      content: teaser.length > TEASER_LENGTH ? teaser.slice(0, TEASER_LENGTH) : teaser,
    }
  })
