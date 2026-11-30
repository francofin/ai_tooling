# Market movers: today, by date, and by stock

Date: 2026-11-30. Status: design, awaiting owner approval. Session's calls (owner to check): keep big moves (no ±80% cap; a feed check instead); missed days filled on Sunday from price parquets; backfill coverage rule (≥50 symbols per market).

## Why

The homepage "biggest movers" section shows FMP's `stable/biggest-gainers` and
`stable/biggest-losers` unfiltered. Measured 2026-11-29 (Friday 11-27 session): 50 rows
each, all US (NASDAQ/AMEX/NYSE, 0 TSX), 42 of 50 gainers under $5, plus leveraged ETFs.
The endpoints ignore `exchange` and `limit`. The site's own copy says it tracks "US,
Canadian, and global equity markets"; it doesn't. The audience is US and Canadian,
Canadian first.

The owner wants:

1. **Today's movers among companies worth investing in**, as separate US and TSX lists
   (a toggle), with large and small caps shown separately.
2. **A history of movers**, so a reader can find the days a stock made a big move and
   research the cause themselves. **The site never gives a reason** for a move.

## Goals

- Homepage section: today's top 10 gainers and losers per market (US / TSX) and size
  (large / small), refreshed every 15 minutes while that market is open.
- New page `/movers`: the same four lists (top 20) for any trading day, by date picker,
  5 years back.
- New panel on the stock page `stock-data/[ticker]`: that stock's 10 biggest gains and
  10 biggest drops over the past year.
- History lives in S3, not on the web server. The server keeps only today (Redis).

## Non-goals

- Explanations, news links or AI text about why a stock moved (owner's rule).
- Intraday swings: the history is close-to-close. A stock that spiked at noon and gave it
  back by the close does not appear in the history.
- Stocks outside the four index lists (no OTC, no penny stocks, no ETFs, no TSX Venture).
- Any change to the weekly AWS pipeline, its stages, checks or CDK stack.

## Anti-goals (a failure even if it works)

- Penny stocks, ETFs or bad quotes in the lists.
- A TSX list that shows stale prices on a Canadian holiday as if they were today's.
- The web server accumulating history on disk or in Postgres.
- Any write outside the `movers/` prefix of the live bucket, or touching files the
  pipeline publishes.

## Decisions (owner, 2026-11-29 / 30)

| Topic | Decision |
|---|---|
| Universe | Index members only: US = S&P 500 + Russell 2000; TSX = TSX Composite + TSX SmallCap |
| Markets | Separate US and TSX lists with a toggle |
| Size | Large and small caps shown separately |
| Refresh | Every 15 minutes during trading hours |
| Storage | Today in Redis only; each day's closing moves to S3 daily; the website re-sorts the week into by-stock files on Saturday (no pipeline involvement) |
| Views | Both: by date (`/movers`) and by stock (stock page panel) |
| By-stock rule | The stock's 10 biggest up days and 10 biggest down days over the past year |
| By-stock location | Only on the stock page |
| Reasons | Never shown |
| Price floor | $2 (C$2 on TSX) |

## Approaches considered

- **A. History in Postgres on the web server.** Simplest queries; rejected by the owner:
  history should live in S3, not on the server.
- **B. History built by the weekly AWS pipeline in S3.** Fits the data lake, but the
  history lags up to a week, and closing the gap needs a second store.
- **C. Pipeline history plus a server-side store for days since Saturday, merged by
  Django.** Most moving parts; two sources can disagree.
- **D. Server writes a daily file to S3; the pipeline re-sorts by stock on Saturday.**
  Computes each day twice from two sources (closing quotes, then stored prices).
- **E (chosen). Server writes a daily file to S3 each evening and re-sorts that week's
  daily files into by-stock files each Saturday; a one-time backfill from the price
  parquets already in S3 seeds 5 years.** One source per day, no pipeline change, history
  current every evening, nothing kept on the server beyond today.

## Design

### Universe and size buckets

- Members come from the constituent JSON files the pipeline already publishes:
  `s3://thetradingfloor/index_data/constituents/{sp500,r2000,tsx,tsx_small_cap}_const_constituents.json`
  (read today by `utils/StockCalculations.py`). These lists are refreshed weekly by the
  pipeline (proxy ETFs SPY, IWM, XIC.TO, XCS.TO).
- **US large** = S&P 500; **US small** = Russell 2000; **TSX large** = TSX Composite;
  **TSX small** = TSX SmallCap. A symbol in both TSX lists counts as **large**. A symbol
  in both US lists (rare, at reconstitution) counts as **large**.
- Membership is resolved **once per trading day** (cached) and recorded in that day's
  file, so a past day keeps the membership it had then.
- Universe size about 2,900 symbols.

### Sanity filter (every list, live and history)

Drop a row when: the price is missing, under **$2** (local currency, so C$2 on TSX;
owner 2026-11-30), the volume is 0 or missing, or the quote's timestamp is not
from the session being ranked. Thresholds live in one constants block.

**Big moves are kept** (session's call). Small caps really do move more than 80% on FDA
decisions, takeovers or restructurings, and those are the days a reader comes to research.
No per-row cap on `change_pct`. Instead the daily check below treats *many* extreme rows
as a bad feed.

### Live lists (homepage)

- **Source:** FMP `stable/batch-quote` with the universe's symbols, chunked (about 6
  calls of ≤500 symbols; the builder confirms the safe chunk size with one test call).
  Through `utils/fmp_stable.py`, the only place that builds stable URLs (the key goes
  only in params).
- **Task:** a new Celery task every 15 minutes, added to `CELERY_BEAT_SCHEDULE` in
  `settings.py` (production runs `worker -B` with the default file scheduler, so a task
  not in that dict never runs — note: the existing `update_gainers_losers` is not in it
  and is likely never scheduled today).
- **Per-market hours:** US uses the NYSE calendar, TSX the TSX calendar
  (`pandas_market_calendars`, already used by `analyzer_utils/market_hours.py`). A
  market's lists refresh only while that market is open; on its holiday it shows the last
  session's lists labelled with that date.
- **Cache:** one Redis key per market, e.g. `home:movers:us:v1` / `home:movers:tsx:v1`,
  gzip JSON like the other homepage keys, holding top 10 gainers and losers for large and
  small plus `as_of` (quote time) and `session_date`.
- **Endpoint:** replace `gainers-losers/` with `movers/today/?market=us|tsx`. Cache miss
  → serve the latest daily file from S3 (no live FMP call from a request).
- **Rows show:** symbol, name, price, % change, volume. Each symbol links to its stock
  page.

### End of day (daily file)

- **When:** 16:30 ET on each market's trading day (both NYSE and TSX close at 16:00;
  early closes use the calendar's close + 30 min).
- **What:** one more `batch-quote` pass; every universe member's closing move that
  passes the sanity filter (not just the top 20), with: `date, market, size, symbol, name, close, prev_close, change_pct,
  volume, rank_gain, rank_loss`.
- **Where:** `s3://thetradingfloor/movers/daily/{YYYY-MM-DD}.parquet`, both markets in
  one file (about 100 KB). A TSX-only or US-only trading day writes only that market's
  rows; the task runs per market and merges into the day's file.
- **Checks before writing** (a failure skips the write and logs an error; the day can be
  rerun by a management command):
  - at least 90% of each market's universe priced for that session;
  - fewer than 1% of a market's rows beyond ±50% (more means a bad feed, e.g. a stale
    previous close);
  - the session date matches the calendar's trading day.
- **Missed or failed days** (session's call): `batch-quote` only returns the current
  session, so a manual rerun is allowed **only the same evening** (before the next
  session opens). Any trading day still without a file is filled by the **Saturday
  task**, which first runs the backfill code for missing dates using the weekly price
  parquets (published by the Saturday pipeline run; the task runs after it, see below),
  then rebuilds the by-stock files. Filled days are marked `source: "prices"` in the file;
  live days `source: "quotes"`. This also covers the gap between the backfill's last date
  and the first 16:30 run.
- **Days:** 5 years kept. Older files are not deleted in v1 (about 125 MB at 5 years).

### Saturday re-sort (by-stock files)

- **Task:** Celery, **Sunday 12:00 UTC**, so the Saturday pipeline run (10:00 UTC
  start, published after the owner's approval) has usually landed its price parquets for
  gap-filling. If the parquets are older than the gap, the gap stays and is retried the
  next week. Steps: fill missing trading days (see "Missed or failed days"), then rebuild.
  Single worker (concurrency 1, 800 MB limit): read files one at a time.
- **What:** read the trading days of the past ~1 year plus a margin from
  `movers/daily/`, and write the by-stock files:
  `s3://thetradingfloor/movers/by_stock/{00..63}.parquet`, symbol → bucket by a stable
  hash (same idea as the fund finder's exposure buckets), each row one stock-day:
  `symbol, date, market, change_pct, close`. Rows older than 1 year + margin are
  dropped. Also write `movers/by_stock/_built.json` with the last date included.
  Rebuilding from the daily files each week (rather than appending) keeps it
  idempotent; it reads about 260 small files.
- **Size:** about 2,900 stocks × 252 days ≈ 730k rows.

### Backfill (one-time)

- A Django management command reads the daily price parquets already in S3
  (`stock_data/stock_prices/daily/{SYMBOL}_prices.parquet`; flat in S3, the `{sub}/`
  folders exist only on the pipeline's disk; split-adjusted `close`) for the four lists' members,
  computes close-to-close moves for the last 5 years, and writes `movers/daily/` files for
  every trading day that has no file yet, then runs the re-sort.
- **Membership for backfilled days:** today's constituent lists (we don't have historical
  membership). The page notes that history before the launch date uses current index
  members. Survivorship: delisted names are absent from the backfill.
- **Coverage check for backfilled days** (session's call): the 90% rule does not apply
  (many current members listed after 2021). A backfilled day is ranked over the members
  that have a price that day and the previous day; it is written if at least 50 symbols
  per market qualify, otherwise skipped and logged.
- Reads one symbol at a time (worker memory limit 800 MB).
- Uses prices already in S3: no FMP calls.
- Owner runs it once on the server (the session gives the exact command).

### `/movers` page (by date)

- New Pages Router page `src/pages/movers.js`, menu entry under Market and Factor
  Research.
- Date picker with previous/next trading day, US/TSX toggle, large and small lists, top 20
  gainers and losers each. Opens on the latest session. Each symbol links to the stock
  page.
- Endpoint `movers/day/?date=YYYY-MM-DD&market=us|tsx` reads that day's file
  (Redis-cached per day; past days are immutable, so a long cache is fine). Today's date
  before the 16:30 file exists → served from the live cache.
- Dates with no file (holiday, before the backfill) show "no trading" / "no data".

### Stock page panel (by stock)

- New panel on `stock-data/[ticker]`, next to the analyst and earnings panels:
  "Biggest days, past year": 10 best and 10 worst days, each with date and % move; each
  date links to `/movers?date=…&market=…`.
- Endpoint `movers/stock/<symbol>/` reads that symbol's bucket file plus the daily files
  after `_built.json`'s date (at most a week), takes the last 365 days, and returns the
  top 10 up and top 10 down by `change_pct`. Redis-cached until the next daily file.
- Hidden for symbols outside the four lists (site rule: no panel when there is no data).

### Writing to S3

- The web server's AWS key today writes only `media/`. Add an IAM statement allowing
  `s3:PutObject` (and `GetObject`/`ListBucket`) on `thetradingfloor/movers/*` only. The
  owner makes this change in the AWS console; the session writes step-by-step
  instructions. The pipeline's publish and rollback only touch keys in a run's own
  manifest, so files under `movers/` are never overwritten or deleted by it; the bucket is
  versioned.

### FMP cost

About 26 refreshes × 6 calls + 6 close calls ≈ 160 calls per US+TSX trading day, ~1 MB
each refresh: ~0.55 GB per 30 days of the 150 GB bandwidth. Backfill and re-sort make no
FMP calls. Reader traffic makes no FMP calls (everything is served from Redis or S3).

### Backfill and storage cost

No FMP or Claude calls. S3 only: reading ~2,900 price files once (well under 1 GB) and
writing ~1,250 daily files, then ~165 MB stored (5 years of daily files + by-stock
files): cents once, under a cent a month.

### Copy

Update `src/data/index.json:16` to describe the new lists. The `/movers` page and panel
carry the line: "Moves only. We don't say why a stock moved."

## Left to the builder

- Exact component structure and styling (follow `MoversSection`, `AnalystView`,
  `EarningsNotePanel` and the fund finder page).
- Parquet vs JSON for small files, as long as sizes stay in the same range.
- Bucket count and hash, retention margin, cache timeouts.
- Removing the old `get_biggest_gainers_and_losers` and its key once the new section is
  live.
- Tests: unit tests for ranking, the sanity filter, size buckets, the per-market calendar
  guard, the checks before writing, bucketing and the by-stock top-10; Django view tests
  with a fake S3/FMP.
