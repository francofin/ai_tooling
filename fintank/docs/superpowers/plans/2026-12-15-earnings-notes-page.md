# Earnings Call Notes Page Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A public page `/earnings-notes` listing every company with a live Claude-written earnings note as photo-banner cards; a card opens the note in a pop-up that links to the stock page.

**Architecture:** One new Django endpoint `GET /api/earnings-notes/` assembles one card per company from `earnings_notes/latest.json` plus each company's `index.json` (per-quarter Redis cache, parallel reads). The Next.js Pages Router page renders it with `getStaticProps` (revalidate hourly); search, filters and "Load more" run client-side on the full list. Sector photos are pre-resized WebP copies picked by a stable hash of the symbol.

**Tech Stack:** Django REST Framework, Redis cache, S3 via `data_getter.fs`; Next.js 15 Pages Router, React 18, react-bootstrap, SWR; Pillow for the one-off photo script; `node --test` for helpers.

**Spec:** `fintank/docs/superpowers/specs/2026-12-15-earnings-notes-page-design.md`

## Global Constraints

- Worktree `/home/franc/projects/ai_agents/ai_tooling-earnings-page`, branch `feat/earnings-notes-page`. Python: `/home/franc/projects/ai_agents/ai_tooling/.venv/bin/python`. Django tests: from `fintank/backend`, `DEBUG=True <python> manage.py test <module>`.
- Never `git commit -a`; stage exact paths, check `git diff --cached --stat`. Commit messages end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Run prettier and eslint on changed front-end files; a file that already fails prettier on the branch base gets its reformat in its own commit first.
- Every place a note or headline appears carries the disclosure: written by AI (Claude), one opinion, not investment advice. Reuse `PANEL_DISCLAIMER` / `MODAL_DISCLAIMER` from `src/utils/earningsFormat.mjs`.
- No figures in the page title, description or JSON-LD. Title `Earnings call notes`; canonical `/earnings-notes`.
- Calendar dates go through `formatCalendarDate` (`src/utils/calendarDate.mjs`); nothing that differs between server (UTC) and browser may render before mount.
- The page is indexable but is NOT added to `STATIC_SITEMAP_PATHS`.
- Never start servers; the owner starts Django and the site. `next build` only in this worktree.
- Source photos in `public/images/<folder>/` are never modified.

## Review Focus

1. A company in `latest.json` whose `index.json` is missing, unreadable or fully withdrawn: skipped, the rest of the list still served (Task 1 test).
2. Search text with dots or regex characters (`brk.b`, `(`, `+`): plain substring match, no crash (Task 3 test).
3. A sector name the mapping doesn't know (FMP adds or renames one) or a null sector: `markets` photos (Task 3 test).
4. `?symbol=ry.to` (lowercase) opens RY.TO; `?symbol=NOPE` is ignored without error (Task 3 test for `findCompany`; Task 5 browser check).
5. The API is down at build/revalidate time: the page renders the intro and an "unavailable right now" message, not a 500 (Task 5 step).

---

### Task 1: Backend endpoint `/api/earnings-notes/`

**Files:**
- Modify: `fintank/backend/analyzer/analyzer_utils/earnings_hub.py`
- Modify: `fintank/backend/analyzer/views.py` (next to `get_earnings_notes`)
- Modify: `fintank/backend/analyzer/urls.py` (before the `earnings-notes/<str:symbol>/` route)
- Test: `fintank/backend/analyzer/test_earnings_note_cards.py`

**Interfaces:**
- Produces: `earnings_hub.get_note_cards() -> {"companies": [Card], "count": int}` where `Card = {"symbol", "name", "region": "ca"|"us", "sector": str|None, "logo": str, "quarter", "report_date", "lean", "headline"}`; view `get_earnings_note_cards`; URL name `earnings_note_cards`. Cache keys: `home:earnings:cards:v1` (NOTES_TTL), `home:earnings:card:{SYMBOL}:{QUARTER}:v1` (86400), `home:earnings:profile_tags:v1` (COVERED_TTL).

- [ ] **Step 1: Write the failing tests** in `test_earnings_note_cards.py`, reusing the pattern of `test_earnings_hub.py` (LocMem cache via `override_settings`, a fake `data_getter` patched onto `earnings_hub.data_getter` with `fs.open`, `get_index_constituents` and a new `load_long_profiles()` returning a DataFrame with `symbol`, `sector`, `image`). Tests:
  - `test_one_card_per_company_newest_live_quarter`: latest `{"AAPL": "2026-Q4", "RY.TO": "2026-Q3"}`; AAPL index has Q4 and Q3 live → AAPL card quarter `2026-Q4` with that entry's `report_date`, `lean`, `headline`; `count == 2`.
  - `test_withdrawn_newest_falls_back_and_all_withdrawn_skipped`: Q4 withdrawn → card shows Q3; a company whose only quarter is withdrawn → absent.
  - `test_missing_or_unreadable_index_skips_company`: one index absent (FileNotFoundError), one raising `OSError` → both absent, others present, response 200.
  - `test_name_region_sector_logo`: covered TSX symbol → region `ca`, covered name; symbol not in covered list `XYZ.TO` → name `XYZ.TO`, region `ca`; `FOO` → region `us`; sector from profiles, `None` when absent; logo = profile `image` when set, else `https://images.financialmodelingprep.com/symbol/FOO.png`.
  - `test_sorted_newest_report_first_then_symbol`.
  - `test_card_cache_reused_until_quarter_changes`: second call after clearing only `home:earnings:cards:v1` opens no index file; changing latest to a new quarter opens that company's index once.
  - `test_latest_read_failure_is_502`: `fs.open` for `latest.json` raises `OSError` → GET `/api/earnings-notes/` is 502; missing `latest.json` → 200 with `count 0`.
  - `test_symbol_routes_still_work`: GET `/api/earnings-notes/AAPL/` still reaches `get_note_index`.

- [ ] **Step 2: Run to verify they fail**

Run: `cd fintank/backend && DEBUG=True /home/franc/projects/ai_agents/ai_tooling/.venv/bin/python manage.py test analyzer.test_earnings_note_cards`
Expected: FAIL (`get_note_cards` missing / 404 on the route).

- [ ] **Step 3: Implement** in `earnings_hub.py`:
  - `_profile_tags() -> dict[str, dict]`: `{SYMBOL: {"sector": str|None, "image": str|None}}` from `data_getter.load_long_profiles()` (NaN → None), cached under `home:earnings:profile_tags:v1` for `COVERED_TTL`; read errors raise `NotesUnavailable`.
  - `_note_card(symbol, quarter) -> dict|None`: cached under `home:earnings:card:{symbol}:{quarter}:v1` for 86400; on miss `_live_quarters(symbol)[0]` reduced to `quarter, report_date, lean, headline`; `None` (not cached) when no live quarter, the index is missing, or a read error (log the class name only).
  - `get_note_cards()`: cached under `home:earnings:cards:v1` for `NOTES_TTL`. Reads `latest.json` with `_read_json` (missing → `{}`, read error → `NotesUnavailable`), builds missing cards with `concurrent.futures.ThreadPoolExecutor(max_workers=16)`, joins `get_covered_symbols()` and `_profile_tags()`, sorts by `report_date` descending then `symbol`.
  - `views.get_earnings_note_cards` = `@api_view(['GET'])` returning `_earnings_response(request, "get_note_cards")`; URL `path('earnings-notes/', views.get_earnings_note_cards, name='earnings_note_cards')`.

- [ ] **Step 4: Run the new tests and the existing earnings tests**

Run: `... manage.py test analyzer.test_earnings_note_cards analyzer.test_earnings_hub`
Expected: all pass.

- [ ] **Step 5: Commit** `feat(earnings): /api/earnings-notes/ lists one card per company with a live note` (stage the four files).

---

### Task 2: Card photos (script, WebP copies, manifest)

**Files:**
- Create: `fintank/scripts/earnings_card_photos.py`
- Create: `fintank/public/images/earnings-cards/<folder>/*.webp` (generated)
- Create: `fintank/src/data/earningsCardPhotos.json` (generated)

**Interfaces:**
- Produces: `earningsCardPhotos.json` = `{"<folder>": ["<file>.webp", ...]}` with sorted keys and sorted file lists; files served at `/images/earnings-cards/<folder>/<file>.webp`.

- [ ] **Step 1: Write the script.** `FOLDERS = ["technology", "communications", "consumer", "health", "finance", "industrials", "materials", "energy", "markets", "realestate", "utilities"]`; folders that don't exist under `public/images/` are skipped. For each `.jpg/.jpeg/.png/.webp` source: centre-crop to 16:9, resize to 640×360 (`Image.LANCZOS`), save WebP quality 70 as `<stem>.webp`. Deletes stale files in the output folders, then writes the manifest. Paths resolved from the script's own location; no arguments.
- [ ] **Step 2: Run it**

Run: `cd /home/franc/projects/ai_agents/ai_tooling-earnings-page/fintank && /home/franc/projects/ai_agents/ai_tooling/.venv/bin/python scripts/earnings_card_photos.py`
Expected: 9 folders written (no `realestate`/`utilities` yet), 64 files; manifest lists them.

- [ ] **Step 3: Check sizes and originals**

Run: `find public/images/earnings-cards -name '*.webp' -size +80k | wc -l` → `0`; `du -sh public/images/earnings-cards` → about 3 MB or less; `git status --short public/images | grep -v earnings-cards` → empty.

- [ ] **Step 4: Commit** `feat(earnings): card-sized sector photos for the earnings notes page` (script, manifest, `public/images/earnings-cards`).

---

### Task 3: Page helpers

**Files:**
- Create: `fintank/src/utils/earningsNotesPage.mjs`
- Test: `fintank/src/utils/earningsNotesPage.test.mjs`
- Modify: `.github/workflows/fintank-deploy.yml` (step after "Calendar date test")

**Interfaces:**
- Consumes: Card shape from Task 1; manifest from Task 2 (passed in as an argument, so tests use a fixture).
- Produces:
  - `PAGE_SIZE = 48`
  - `SECTOR_FOLDERS` (spec table; `'Real Estate' → 'realestate'`, `'Utilities' → 'utilities'`)
  - `photoFolder(sector: string|null, manifest) -> string`: mapped folder if present in the manifest; else for Real Estate `markets`, for Utilities `energy`; unknown/null → `markets`.
  - `photoFor(symbol: string, sector, manifest) -> string` (URL path): `files[hash(symbol) % files.length]` with `hash` = for each char `h = (h * 31 + code) >>> 0`, starting `h = 7`.
  - `filterCompanies(companies, { query, listing, sector, lean }) -> Card[]`: `listing` in `all|us|ca` (by `region`), `sector`/`lean` `all` or exact; `query` trimmed, case-insensitive: symbol starts with it OR name contains it (`String.includes`, no RegExp). Keeps input order.
  - `sortCompanies(companies) -> Card[]`: new array, `report_date` desc, then `symbol` asc.
  - `sectorOptions(companies) -> string[]`: distinct non-null sectors, sorted.
  - `findCompany(companies, symbol) -> Card|null`: case-insensitive exact symbol.

- [ ] **Step 1: Write the failing tests**: filters combine (`listing:'ca'` + `lean:'bullish'`); `'brk.b'`, `'('`, `'+'` don't throw and match literally; `'app'` finds AAPL by symbol prefix and "Apple" by name; empty query matches all; sort order incl. tie on date; `sectorOptions` drops null; `photoFolder` for each mapped sector, Real Estate/Utilities with and without their folder in the manifest, `'Space'` and `null` → `markets`; `photoFor` returns a path from the right folder, the same twice, and covers more than one file across 20 symbols; `findCompany('ry.to')` finds `RY.TO`, `'NOPE'` → null.
- [ ] **Step 2: Run, expect FAIL**: `node --test fintank/src/utils/earningsNotesPage.test.mjs`
- [ ] **Step 3: Implement** the exports above.
- [ ] **Step 4: Run, expect PASS** (also with `TZ=America/Toronto`).
- [ ] **Step 5: Add the CI step** `Earnings notes page helpers test` → `node --test fintank/src/utils/earningsNotesPage.test.mjs`.
- [ ] **Step 6: Commit** `feat(earnings): helpers for the earnings notes page` (three files).

---

### Task 4: Card, pop-up wrapper, stock page button

**Files:**
- Create: `fintank/src/componentsLegacy/EarningsNotes/NoteCard.js`
- Create: `fintank/src/componentsLegacy/EarningsNotes/NotePopup.js`
- Modify: `fintank/src/componentsLegacy/StockDetail/EarningsNoteModal.js`

**Interfaces:**
- Consumes: `photoFor` (Task 3), manifest (Task 2), `leanBadge`, `quarterLabel`, `PANEL_DISCLAIMER` (`earningsFormat.mjs`), `formatCalendarDate`, `useEarningsNotes(symbol)`.
- Produces:
  - `EarningsNoteModal` gains optional `stockHref` (string). When set, a `Modal.Footer` with a Next `Link` styled `btn btn-primary btn-sm`: `View {symbol} stock page`. Without it the modal is unchanged (stock page unaffected).
  - `<NoteCard company={Card} eager={bool} onOpen={(symbol) => void} />`
  - `<NotePopup company={Card} onHide={() => void} />`

- [ ] **Step 1: Modal button.** Add `stockHref`; check `git diff` shows no change to the stock page call site.
- [ ] **Step 2: NoteCard.** Bootstrap `Card` (`border-0 shadow h-100`), whole card clickable (button semantics: `role="button"`, `tabIndex=0`, Enter/Space call `onOpen`). Banner: `<img>` 640×360 from `photoFor`, `loading={eager ? 'eager' : 'lazy'}`, `alt=""`; logo on a white rounded tile (56 px) over the banner's bottom-left, plain `<img alt="{name} logo">`; on `onError` the tile shows the symbol text instead. Body: name · symbol, a `US`/`CA` text badge (session's call: text, not emoji flags, which Windows shows as letters), `quarterLabel(quarter) · formatCalendarDate(report_date)`, lean `Badge`, headline clamped to 3 lines (CSS `-webkit-line-clamp`), footer link text `Read note →`.
- [ ] **Step 3: NotePopup.** Holds `quarter` state starting at `company.quarter`; `useEarningsNotes(company.symbol)` for the picker, falling back to `[{ quarter: company.quarter }]` while loading or on error; renders `EarningsNoteModal` with `stockHref={`/stock-data/${encodeURIComponent(symbol)}`}`.
- [ ] **Step 4: prettier + eslint** on the three files; fix. If `EarningsNoteModal.js` failed prettier before the change, reformat it in its own commit first.
- [ ] **Step 5: Commit** `feat(earnings): note card and pop-up with a stock page button`.

---

### Task 5: The page, menu entry, Markets link

**Files:**
- Create: `fintank/src/pages/earnings-notes.js`
- Modify: `fintank/src/data/menu.json` (after "Fintank Portfolios")
- Modify: `fintank/src/componentsLegacy/EarningsCalendarCard.js` (header)

**Interfaces:**
- Consumes: Tasks 1–4.

- [ ] **Step 1: `getStaticProps`.** Props `nav: { light: true, classes: 'shadow', color: 'white' }`, `title: 'Earnings call notes'`, `description: 'Browse AI-written (Claude) notes on the latest earnings calls of S&P 500 and S&P/TSX Composite companies, with a link to each stock page. Research and commentary, not investment advice.'`, `canonicalPath: '/earnings-notes'`, `jsonLd: breadcrumbJsonLd([{ name: 'Home', path: '/' }, { name: 'Earnings call notes', path: '/earnings-notes' }])`. `axios.get(`${process.env.NEXT_PUBLIC_FINTANK_API_URL}/earnings-notes/`, { timeout: 15000 })` → `companies: sortCompanies(data.companies)`, `revalidate: 3600`; on error `companies: []`, `unavailable: true`, `revalidate: 60`, `console.error` with the message only.
- [ ] **Step 2: Page body.** Header in the same style as `fund-finder.js`; intro paragraph (factual, mentions the indexes and that a card opens the note) and `PANEL_DISCLAIMER`. Controls: search input, Listing (All / US / Canada), Sector (`All` + `sectorOptions`), Lean (All / Bullish / Neutral / Bearish). Count line `{n} companies`. Grid `Row xs={1} md={2} lg={3}` of `NoteCard` for `filtered.slice(0, shown)`; first 3 `eager`. "Load more" adds `PAGE_SIZE`; hidden when all shown; any filter change resets `shown` to `PAGE_SIZE`. Empty result: "No companies match." with a "Clear filters" button. `unavailable`: "Earnings notes are unavailable right now. Please try again shortly."
- [ ] **Step 3: Deep link.** After `router.isReady`, `findCompany(companies, router.query.symbol)` opens `NotePopup`. Opening sets `?symbol=SYMBOL` and closing removes it with `router.replace(..., undefined, { shallow: true, scroll: false })`.
- [ ] **Step 4: Menu and Markets link.** `menu.json`: `{"title": "Earnings Call Notes", "link": "/earnings-notes"}` after Fintank Portfolios. `EarningsCalendarCard` header: a Next `Link` to `/earnings-notes`, text `All earnings notes →`, class `text-sm`.
- [ ] **Step 5: prettier + eslint** on changed files (reformat-first rule for files already failing).
- [ ] **Step 6: Commit** `feat(earnings): earnings call notes page, menu entry and Markets link`.

---

### Task 6: Build and browser check

- [ ] **Step 1: Full tests.** Node: every `fintank/src/utils/**/*.test.mjs` passes. Django: `manage.py test analyzer` passes (the known local failure `test_allauth_uses_the_last_proxy_hop` also fails on main; note it, don't fix).
- [ ] **Step 2: Production build** in this worktree: `cd fintank && npx next build` exits 0; delete the stray `fintank/ai_tooling/` folder; copy `public` and `.next/static` into `.next/standalone`.
- [ ] **Step 3: Owner starts servers** (ask; give commands in full): Django from `fintank/backend` of this worktree, site with `TZ=UTC PORT=8020 node server.js` from `.next/standalone`.
- [ ] **Step 4: Browser check** (Playwright, browser `timezoneId: 'America/Toronto'`):
  - server HTML of `/earnings-notes` has 48 cards and the disclaimer; title `Earnings call notes | Fintank`; no `noindex`; JSON-LD BreadcrumbList;
  - 0 hydration errors on `/earnings-notes`, `/markets`, a stock page;
  - every visible card has a banner photo; a logo that 404s shows the ticker;
  - search `app`, `ry.to`, `brk.b`; Listing Canada; a sector; Lean bearish; Load more; Clear filters;
  - card opens the pop-up; the quarter picker switches quarter; "View X stock page" navigates;
  - `/earnings-notes?symbol=ry.to` opens RY.TO; `?symbol=NOPE` shows the list;
  - menu entry and Markets "All earnings notes →" link reach the page;
  - page weight: HTML + data under 400 KB; photos load lazily.
  - `/sitemap.xml` does not list `/earnings-notes`.
- [ ] **Step 5: Hand over** push command, PR title and description (ends with `🤖 Generated with [Claude Code](https://claude.com/claude-code)`).
