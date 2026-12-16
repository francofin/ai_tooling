# Earnings call notes page

Date: 2026-12-15. Status: design, awaiting owner approval.
Session's calls (owner to check): card list built in Django from the per-company
indexes (no pipeline change); Real Estate and Utilities borrow the `markets` and
`energy` photos until their own folders exist; `?symbol=` deep link; the
"Listing" filter uses the index (TSX vs S&P 500), not the head-office country.

## Why

Fintank publishes Claude-written earnings call notes for about 640 companies
(TSX Composite and S&P 500; 638 on 2026-12-15, 184 Canadian). Today a visitor
only finds them one company at a time: the notes panel on each stock page, or a
flag on the Markets page's earnings calendar card. There is no way to browse
them. The owner wants a public page, in the menu, where visitors browse every
company with a note, read notes one after another, and jump to the stock page
when one looks interesting.

## Goals

- One public page listing every company with at least one live note.
- Cards with a sector photo banner and the company logo; reading a note never
  leaves the page; the note links to the company's stock page.
- Search and filters so 640 cards stay usable.
- Fast: the first cards are in the server HTML; photos are small.

## Non-goals

- A page per note (`/earnings-notes/AAPL/2026-Q4`). Strongest for search, but it
  waits for the FMP licence check (the notes summarise FMP transcripts) and a
  careful approach to large numbers of AI-written pages. This design must not
  block it later.
- Any change to the earnings pipeline, the notes themselves, or the stock page
  notes panel (beyond the shared pop-up gaining a stock page button).
- Putting the page in the sitemap (see Search engines).

## Anti-goals

- No note without its disclosure: every place a note or headline appears says it
  was written by AI (Claude) and is one opinion, not investment advice.
- No invented figures in the page title, description or structured data.
- No hydration errors (dates are calendar dates: use `formatCalendarDate`).
- No multi-megabyte photos: the source photos are 2–4 MB each.

## Approaches considered

- **A. Note opens in a pop-up on the list page (picked by the owner).** Reuses the
  stock page's `EarningsNoteModal`; the pop-up gains a "View AAPL stock page"
  button, so the owner's browse-then-see-the-stock flow is kept.
- B. Card links to the stock page's notes panel. Cheapest, but every note costs
  a heavy stock page load; browsing is slow. The pop-up button gives B's benefit
  inside A.
- C. A page per note, in the sitemap. Best for search, biggest build, blocked on
  the FMP licence check. A can grow into C later.

Card image: the owner picked **a sector photo banner with the company logo on
every card** over logo-only (lighter, but the owner's photos would almost never
show) and AI-generated images (cost, fake-looking, can invent logos or charts).

## What the visitor sees

```
Earnings call notes
Short intro · disclaimer (AI-written by Claude; one opinion, not investment advice)
[Search name or ticker] [Listing: All/US/Canada] [Sector ▾] [Lean: All/Bullish/Neutral/Bearish]
638 companies

┌─────────────────────┐ ┌─────────────────────┐ ┌─────────────────────┐
│ ░░░ sector photo ░░░│ │ ...                 │ │ ...                 │
│ ░░░░░░░░[logo]░░░░░ │
│ Apple Inc. · AAPL 🇺🇸│
│ 2026-Q4 · Nov 2, 2026│
│ [Neutral]           │
│ Record September    │
│ quarter… (3 lines)  │
│          Read note →│
└─────────────────────┘
                 [ Load more ]
```

- Newest report date first (then symbol). 48 cards, then "Load more" adds 48.
- Search matches ticker (prefix, case-insensitive) or name (contains). Filters
  combine. The count line reflects the filtered set. An empty result says so and
  offers "Clear filters".
- Clicking a card (or "Read note →") opens the note pop-up on the latest quarter.
  The pop-up keeps its quarter picker and disclaimer and gains a
  "View {SYMBOL} stock page" button linking to `/stock-data/{SYMBOL}`.
- `/earnings-notes?symbol=AAPL` opens the page with AAPL's pop-up open; opening
  and closing the pop-up updates the address (shallow, no reload) so a note can
  be shared. Unknown symbols are ignored.
- Address `/earnings-notes`; title "Earnings call notes | Fintank"; a factual
  description with no figures that can go stale.
- Menu: Market and Factor Research → "Earnings Call Notes", after Fintank
  Portfolios. The Markets page earnings calendar card gets an
  "All earnings notes →" link.

## Data

### Source (exists today, S3 `thetradingfloor`)

- `earnings_notes/latest.json`: `{symbol: latest quarter}` for every company with
  a published note.
- `earnings_notes/{SYMBOL}/index.json`: per quarter `quarter`, `fiscal_year`,
  `fiscal_quarter`, `report_date`, `lean`, `headline`, `key_points`, optional
  `withdrawn`.
- `earnings_hub.get_covered_symbols()`: `{symbol: {name, region: "ca"|"us"}}` from
  the TSX and S&P 500 constituents (TSX first, so dual listings stay "ca").
- Long profiles (`stock_data/long_profiles/long_profiles.parquet`): `sector`,
  `image` (logo address) per symbol.

### New endpoint `GET /api/earnings-notes/`

Response:

```json
{"companies": [
  {"symbol": "AAPL", "name": "Apple Inc.", "region": "us",
   "sector": "Technology", "logo": "https://…/AAPL.png",
   "quarter": "2026-Q4", "report_date": "2026-11-02",
   "lean": "neutral", "headline": "…"}
], "count": 638}
```

- One entry per company whose index has at least one non-withdrawn quarter; the
  entry describes the newest live quarter (same rule as `_live_quarters`).
  `latest.json` lists the companies; the index decides the quarter.
- Name and region from the covered list; a company not in it keeps its symbol as
  the name and gets the region from the suffix (`.TO` → "ca", else "us").
- Sector from the long profiles; missing → `null`. Logo: the profile `image` if
  present, else `https://images.financialmodelingprep.com/symbol/{SYMBOL}.png`.
- **Building it (session's call):** about 640 index reads. Each company's card is
  cached in Redis under `home:earnings:card:{SYMBOL}:{QUARTER}:v1` for one to two
  days (random, so the cards never all expire together),
  so only companies with a new quarter in `latest.json` are read again. Missing
  cards are read in parallel (thread pool, about 16 workers). The assembled list
  is cached for `NOTES_TTL` (1 hour) under `home:earnings:cards:v1`. Nothing
  clears these caches on publish (none of the earnings caches are cleared today).
  A withdrawal rewrites `latest.json` (previous live quarter, or the company
  dropped), so it shows within the hour; a relabel that rewrites the same quarter
  in place shows within two days.
- Errors: S3 read failures raise `NotesUnavailable` and the view answers 502 like
  the other earnings endpoints; one company's unreadable index skips that company
  and logs, it does not fail the list.
- Rejected alternative: have the pipeline write a ready-made `catalog.json` at
  publish. Cleaner reads, but needs a pipeline change and an AWS redeploy.

## Front end

- Page `src/pages/earnings-notes.js` (Pages Router). `getStaticProps` with
  `revalidate: 3600` fetches the endpoint and passes the full list (needed for
  client-side search; about 220 KB raw, about 70 KB gzip). On fetch failure: an
  empty list, a short revalidate, and an "unavailable right now" message.
- Pure helpers in `src/utils/earningsNotesPage.mjs` (node-tested): filtering,
  sorting, sector → photo folder mapping, the stable photo pick.
- Card component `src/componentsLegacy/EarningsNotes/NoteCard.js`; the page reuses
  `EarningsNoteModal` (gains an optional stock page button) and loads the
  quarter list for the picker with the existing `useEarningsNotes(symbol)`.
- Lean badge from `leanBadge`; quarter text from `quarterLabel`; dates from
  `formatCalendarDate`.

### Photos

- Sector → folder (FMP sector names; owner-supplied folders under
  `public/images`):

| Sector | Folder |
|---|---|
| Technology | technology |
| Communication Services | communications |
| Consumer Cyclical, Consumer Defensive | consumer |
| Healthcare | health |
| Financial Services | finance |
| Industrials | industrials |
| Basic Materials | materials |
| Energy | energy |
| Real Estate | markets (until a `realestate` folder exists) |
| Utilities | energy (until a `utilities` folder exists) |
| unknown | markets |

- Card-sized copies (about 640 × 360, WebP, about 50 KB) generated once by a
  script into `public/images/earnings-cards/{folder}/`; the originals are not
  touched. The script also writes the file list the page picks from, so adding a
  photo or a folder is: drop it in, rerun the script, commit.
- Pick: a stable hash of the symbol modulo the folder's photo count. The same
  company always shows the same photo, the server and browser agree, and
  neighbouring cards vary.
- Plain `<img>` with `loading="lazy"`, width and height set (no layout shift);
  the first row is eager.
- Logo: plain `<img>` (FMP host, no Next image config change) on a white rounded
  tile over the banner. If it fails to load, the tile shows the ticker instead.

## Search engines

- Indexable, server-rendered (first 48 cards in the HTML), in the menu.
- Not in the sitemap for now: the headlines summarise FMP transcripts, so the page
  waits for the same FMP licence check as the stock and ETF pages, consistent with
  the owner's earlier decision. Adding it later is one line in
  `STATIC_SITEMAP_PATHS`.
- BreadcrumbList JSON-LD like the other list pages; no figures in structured data.

## Tests and checks

- Django: endpoint tests with S3 and cache mocked (live quarter picked, withdrawn
  skipped, company missing from the covered list, unreadable index skipped, cache
  reuse by quarter, 502 on S3 failure).
- Node: helpers (filters combine, search by ticker and name, sort order, sector
  mapping incl. unknown, stable pick in range and repeatable). Added to the CI
  workflow next to the other helper tests.
- Browser check on a production build (server on `TZ=UTC`, browser in Toronto):
  0 hydration errors, cards render with photo and logo, logo fallback, search and
  filters, Load more, pop-up opens and switches quarter, stock page button,
  `?symbol=` deep link, menu entry, Markets link, page weight.
- prettier and eslint on changed files.

## Left to the builder

- Exact card styling within the site's Bootstrap theme; the intro copy (factual,
  no figures beyond the live count).
- Image script language (Pillow in the shared venv or sharp), as long as its
  output is committed and reproducible.
- Whether the cards list is also warmed by a Celery task after the 11:00 UTC daily
  notes run (nice to have; the per-card cache already keeps cold builds short).
