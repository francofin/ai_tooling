# Market Movers Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace FMP's unfiltered US gainers/losers with our own US and TSX movers (large and small caps, index members only), keep each day's closing moves in S3, and show them by date (`/movers`) and by stock (stock page panel).

**Architecture:** One Celery tick every 15 minutes refreshes today's lists into Redis for each open market and, once a market has closed, writes that day's closing moves to `s3://thetradingfloor/movers/daily/`. A Sunday task fills missing days from the weekly price parquets and re-sorts the past year into 64 by-stock bucket files. Django endpoints read Redis or S3 only; readers never trigger FMP calls.

**Tech Stack:** Django REST + Celery (`worker -B`, file scheduler), Redis (gzip JSON), s3fs via `data_getter.fs`, pandas/pyarrow, `pandas_market_calendars`, FMP `stable/batch-quote` via `utils/fmp_stable.py`; Next.js Pages Router, react-bootstrap, SWR, `node --test` for `.mjs` utils.

**Spec:** `fintank/docs/superpowers/specs/2026-11-30-market-movers-design.md`

All paths below are relative to `fintank/`. Backend tests: `cd backend && ../../.venv/bin/python manage.py test <module>` (from the main checkout's venv: `/home/franc/projects/ai_agents/ai_tooling/.venv/bin/python`). Frontend util tests: `node --test <file>`. Never start servers; never run `next build` in the main folder.

## Global Constraints

- Universe: US large = S&P 500 (`sp500`), US small = Russell 2000 (`r2000`), TSX large = TSX Composite (`tsx`), TSX small = TSX SmallCap (`tsx_small_cap`); a symbol in both lists of a market counts as **large**. Members from `data_getter.get_index_constituents(<key>)` (rows `{"asset", "name"}`).
- Sanity filter: drop rows with missing price, price < **2.0** (local currency), volume 0 or missing, or a quote not from the session being ranked. **No cap on `change_pct`.**
- Gainers = `change_pct > 0`, descending; losers = `change_pct < 0`, ascending. Homepage top **10**, `/movers` top **20**, stock panel **10 best + 10 worst over the past 365 days**.
- Daily file checks (live close only): ≥ **90%** of each market's universe priced for the session; fewer than **1%** of a market's rows beyond **±50%**; session date = the calendar's trading day. Backfilled/gap-filled days instead need ≥ **50** ranked symbols per market.
- Refresh every **15 minutes** while a market is open; closing file at the first tick ≥ **30 min** after that market's close (calendar close, so early closes work).
- S3 writes only under `movers/` in `thetradingfloor`. Daily: `movers/daily/{YYYY-MM-DD}.parquet`; by stock: `movers/by_stock/{00..63}.parquet` + `movers/by_stock/_built.json`. Keep 5 years of daily files; by-stock keeps 365 days + 14-day margin.
- Redis: `home:movers:{market}:v1` (gzip JSON). No FMP call from any request handler.
- Never show a reason for a move. Copy line on `/movers` and the panel: "Moves only. We don't say why a stock moved."
- Stable FMP only, through `utils/fmp_stable.py` (key only in params, never logged).
- Worker memory limit 800 MB, concurrency 1: read S3 files one at a time.

## Review Focus

1. **Canadian holiday while NYSE trades** (Victoria Day, Canada Day, Civic Holiday, Canadian Thanksgiving): TSX lists keep the last TSX session, labelled with its date; no TSX rows written for that day. Test in Task 1 and Task 4.
2. **Early close** (US day after Thanksgiving, 13:00 ET): the closing file is written at the first tick ≥ 13:30 ET, not 16:30. Test in Task 4.
3. **Daylight-saving change**: the UTC beat window must cover 09:30–16:30 ET in both EST and EDT. Test in Task 4 (beat entry covers 13:00–21:59 UTC).
4. **Broad sell-off / rally**: fewer than 10 positive moves → a shorter gainers list, never a loser in it. Test in Task 2.
5. **Stock with fewer than 10 down (or up) days in a year, or not in any list**: panel shows what exists; non-members get 404 and the panel hides. Tests in Task 6 and Task 9.

---

### Task 1: Per-market trading sessions

**Files:**
- Modify: `backend/analyzer/analyzer_utils/market_hours.py`
- Test: `backend/analyzer/test_movers_sessions.py`

**Interfaces:**
- Produces:
  - `MARKETS = ("us", "tsx")`
  - `market_session(market: str, day: date) -> tuple[datetime, datetime] | None` (open, close as aware datetimes; `None` on a non-trading day). US uses NYSE, TSX uses `mcal.get_calendar("TSX")`.
  - `trading_days(market: str, start: date, end: date) -> list[date]` (inclusive).
  - `previous_trading_day(market, day) -> date`, `next_trading_day(market, day) -> date` (strictly before/after `day`).
  - `last_session_date(market: str, now: datetime) -> date` (today if a session opened today and `now >= open`, else the previous trading day).
- Existing `is_market_open_now()` unchanged.

- [ ] **Step 1: Write the failing tests**

```python
from datetime import date, datetime
from zoneinfo import ZoneInfo
from django.test import SimpleTestCase
from analyzer.analyzer_utils import market_hours as mh
ET = ZoneInfo("America/New_York")

class SessionTests(SimpleTestCase):
    def test_victoria_day_tsx_closed_nyse_open(self):
        self.assertIsNone(mh.market_session("tsx", date(2026, 5, 18)))
        self.assertIsNotNone(mh.market_session("us", date(2026, 5, 18)))
    def test_us_thanksgiving_friday_early_close(self):
        _, close = mh.market_session("us", date(2026, 11, 27))
        self.assertEqual(close.astimezone(ET).hour, 13)
    def test_previous_and_next_skip_holidays(self):
        self.assertEqual(mh.previous_trading_day("tsx", date(2026, 5, 19)), date(2026, 5, 15))
        self.assertEqual(mh.next_trading_day("us", date(2026, 11, 25)), date(2026, 11, 27))
    def test_last_session_before_open_is_previous_day(self):
        now = datetime(2026, 11, 30, 9, 0, tzinfo=ET)
        self.assertEqual(mh.last_session_date("us", now), date(2026, 11, 27))
    def test_trading_days_inclusive(self):
        self.assertEqual(mh.trading_days("us", date(2026, 11, 26), date(2026, 11, 30)),
                         [date(2026, 11, 27), date(2026, 11, 30)])
```

- [ ] **Step 2: Run, expect FAIL** — `../../.venv/bin/python manage.py test analyzer.test_movers_sessions` → `AttributeError: ... has no attribute 'market_session'`.
- [ ] **Step 3: Implement the five functions** in `market_hours.py` with module-level calendars `{"us": NYSE, "tsx": mcal.get_calendar("TSX")}`; `previous/next` search with `valid_days` over a 14-day window.
- [ ] **Step 4: Run, expect PASS** (same command). If the installed `pandas_market_calendars` lacks a 2026 TSX holiday, fix the test date only after confirming the TSX actually trades that day.
- [ ] **Step 5: Commit** — `git add backend/analyzer/analyzer_utils/market_hours.py backend/analyzer/test_movers_sessions.py && git commit -m "feat(movers): per-market trading sessions (NYSE, TSX)"`

---

### Task 2: Pure movers logic

**Files:**
- Create: `backend/analyzer/analyzer_utils/movers_core.py`
- Test: `backend/analyzer/test_movers_core.py`

**Interfaces:**
- Produces (no I/O, no Django settings):
  - Constants: `PRICE_FLOOR = 2.0`, `TOP_HOME = 10`, `TOP_DAY = 20`, `TOP_STOCK = 10`, `COVERAGE_MIN = 0.90`, `EXTREME_PCT = 50.0`, `EXTREME_SHARE_MAX = 0.01`, `BACKFILL_MIN_SYMBOLS = 50`, `LISTS = {"us": ("sp500", "r2000"), "tsx": ("tsx", "tsx_small_cap")}` (first = large).
  - `build_universe(constituents: dict[str, list[dict]]) -> dict[str, dict]` → `{symbol: {"name", "market", "size"}}`; large wins when a symbol is in both lists of a market.
  - `quote_to_row(q: dict, member: dict, session: date, tz: ZoneInfo) -> dict | None` → `{"symbol","name","market","size","close","prev_close","change_pct","volume"}` or `None` if the sanity filter drops it. FMP stable fields: `price`, `previousClose`, `changePercentage`, `volume`, `timestamp` (unix seconds; session check is its date in `tz`).
  - `rank(rows: list[dict]) -> list[dict]` adds `rank_gain`/`rank_loss` (1-based within market+size; `None` when not a gain/loss).
  - `top_lists(rows: list[dict], n: int) -> dict` → `{"large": {"gainers": [...], "losers": [...]}, "small": {...}}` for one market's rows.
  - `check_close(rows: list[dict], universe_size: int) -> list[str]` (reasons; empty = OK), for one market.
  - `check_backfill(rows: list[dict]) -> list[str]`, for one market.
  - `biggest_days(rows: list[dict], n: int = TOP_STOCK) -> dict` → `{"best": [...], "worst": [...]}`, rows with `date`, `change_pct`, `close`; best = positive only desc, worst = negative only asc.

- [ ] **Step 1: Write the failing tests** (`SimpleTestCase`; small hand-built rows):
  - `test_large_wins_when_in_both_lists`: `"RY.TO"` in `tsx` and `tsx_small_cap` → size `"large"`.
  - `test_filter_drops_under_two_dollars_zero_volume_stale_and_missing`: price 1.99 → `None`; volume 0 → `None`; timestamp from the previous day → `None`; price `None` → `None`; price 2.00 with volume 1 → row.
  - `test_big_moves_are_kept`: `changePercentage` 240.0 → row with `change_pct == 240.0`.
  - `test_selloff_gainers_list_is_short_and_positive_only`: 3 positive, 30 negative → `len(gainers) == 3`, all `change_pct > 0`; losers ascending, length `n`.
  - `test_rank_is_per_size`: large and small each start at rank 1.
  - `test_check_close`: 89% priced → reason containing `"coverage"`; 2 of 100 rows at +60% → reason containing `"extreme"`; 1 of 100 → no reason.
  - `test_check_backfill_needs_50`: 49 rows → one reason; 50 → none.
  - `test_biggest_days_new_listing`: 4 up days, 2 down days → `len(best) == 4`, `len(worst) == 2`.
- [ ] **Step 2: Run, expect FAIL** — `manage.py test analyzer.test_movers_core` → `ModuleNotFoundError`.
- [ ] **Step 3: Implement `movers_core.py`** with the signatures above.
- [ ] **Step 4: Run, expect PASS.**
- [ ] **Step 5: Commit** — `git add backend/analyzer/analyzer_utils/movers_core.py backend/analyzer/test_movers_core.py && git commit -m "feat(movers): universe, sanity filter, ranking and checks"`

---

### Task 3: S3 and Redis storage

**Files:**
- Create: `backend/analyzer/analyzer_utils/movers_store.py`
- Test: `backend/analyzer/test_movers_store.py`

**Interfaces:**
- Consumes: `data_getter` from `CorePerformanceTools` (`data_getter.fs.open(path, mode)`, `fs.exists`, `fs.ls`).
- Produces:
  - `DAILY_PREFIX = "movers/daily/"`, `BY_STOCK_PREFIX = "movers/by_stock/"`, `BUCKETS = 64`, `bucket_of(symbol: str) -> int` (md5 % 64, like `fund_finder.bucket_of`).
  - `DAILY_COLUMNS = ["date","market","size","symbol","name","close","prev_close","change_pct","volume","rank_gain","rank_loss","source"]`.
  - `read_daily(day: date) -> pd.DataFrame | None`; `write_daily_market(day: date, market: str, rows: list[dict], source: str) -> None` (reads the day's file if any, replaces that market's rows, writes back; other market untouched).
  - `daily_dates() -> list[date]` (from listing `movers/daily/`).
  - `write_by_stock(df: pd.DataFrame, built_through: date) -> None`; `read_by_stock(symbol: str) -> pd.DataFrame`; `built_through() -> date | None`.
  - `live_key(market) -> "home:movers:{market}:v1"`, `put_live(market, payload: dict)`, `get_live(market) -> dict | None` (gzip JSON, timeout 7 days).
  - `MoversUnavailable(Exception)` raised on S3 read errors (as `FundsUnavailable` does).

- [ ] **Step 1: Write the failing tests** with a fake `fs` backed by a dict of bytes (reuse the `FakeS3` idea from `test_earnings_hub.py`) and `LocMemCache`:
  - `test_write_daily_market_keeps_other_market`: write `us` then `tsx` for one day → file has both; rewrite `us` → `tsx` rows unchanged.
  - `test_daily_dates_sorted`.
  - `test_by_stock_roundtrip_and_bucket`: rows for `RY.TO` land only in `bucket_of("RY.TO")`; `read_by_stock("RY.TO")` returns them; `built_through()` returns the date written.
  - `test_writes_only_under_movers_prefix`: every path the fake saw opened for writing starts with `s3://thetradingfloor/movers/`.
  - `test_live_roundtrip`.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement `movers_store.py`.**
- [ ] **Step 4: Run, expect PASS.**
- [ ] **Step 5: Commit** — `git commit -m "feat(movers): S3 daily and by-stock files, Redis live cache"` (stage the two files by path).

---

### Task 4: The 15-minute tick (live lists + closing file)

**Files:**
- Create: `backend/analyzer/analyzer_utils/movers_jobs.py`
- Modify: `backend/analyzer/tasks.py` (add `refresh_movers`), `backend/fintank_backend/settings.py:161` (`CELERY_BEAT_SCHEDULE`)
- Test: `backend/analyzer/test_movers_jobs.py`, `backend/fintank_backend/test_beat_schedule.py`

**Interfaces:**
- Consumes: Task 1 sessions, Task 2 core, Task 3 store, `fmp_stable.batch_quotes(symbols)` (returns rows with v3 alias `changesPercentage` added; use `changePercentage`).
- Produces:
  - `QUOTE_CHUNK = 500`; `fetch_quotes(symbols: list[str]) -> list[dict]` (chunks of `QUOTE_CHUNK`).
  - `load_universe(day: date) -> dict` (Task 2 `build_universe` over the four lists; cached in Django cache under `movers:universe:{day}` for 1 day).
  - `tick(now: datetime) -> dict` → per market one of `"live"`, `"closed-written"`, `"closed-skipped:<reason>"`, `"idle"`. Logic per market: no session today → `idle`; open ≤ now ≤ close → fetch, rank, `put_live` with top 10 (`payload = {"market","session_date","as_of","is_open": true,"lists": top_lists(...,10)}`); now ≥ close + 30 min and that market has no rows in today's daily file → fetch, rank, `check_close`; OK → `write_daily_market(..., source="quotes")` and `put_live` with `is_open: false`; reasons → log error with the reasons, no write. Otherwise `idle`.
  - `refresh_movers` Celery task calling `tick(timezone.now())`; **no** `autoretry_for` (a retry could write a later quote as the close).
  - Beat entry `"refresh_movers"`: `crontab(minute="*/15", hour="13-21", day_of_week="1-5")` (covers 09:30–16:30 ET in EST and EDT; the close tick at 16:30 EDT = 20:30 UTC, at 16:30 EST = 21:30 UTC).

- [ ] **Step 1: Write the failing tests** (patch `fetch_quotes`, `load_universe`, the store's `fs`; `LocMemCache`):
  - `test_open_market_refreshes_live_only`: US open at 14:00 ET → `put_live` called, no daily write.
  - `test_close_written_once`: 16:30 ET on a normal day → daily file has `us` rows with `source == "quotes"`; a second tick at 16:45 → `idle`, no second write.
  - `test_early_close_written_at_1330`: 2026-11-27 13:30 ET → `us` `closed-written`.
  - `test_victoria_day_tsx_idle`: 2026-05-18 16:30 ET → `tsx` `idle`, `us` `closed-written`.
  - `test_failed_check_skips_write`: 50% coverage → `closed-skipped:` with `"coverage"`, no file.
  - `test_beat_entry` (in `test_beat_schedule.py`): entry exists, task path `analyzer.tasks.refresh_movers`, hours `13-21`, minutes `*/15`, weekdays only.
- [ ] **Step 2: Run, expect FAIL** — `manage.py test analyzer.test_movers_jobs fintank_backend.test_beat_schedule`.
- [ ] **Step 3: Implement `movers_jobs.tick`, `fetch_quotes`, `load_universe`, the task and the beat entry.**
- [ ] **Step 4: Confirm the quote shape and chunk size with one live call** (read-only; key from `backend/.env`, never printed): `cd backend && ../../.venv/bin/python manage.py shell -c "from utils.fmp_stable import batch_quotes; r=batch_quotes(['RY.TO','AAPL']); print(sorted(r[0]))"` → keys include `price`, `previousClose`, `changePercentage`, `volume`, `timestamp`, `name`. Then one call with 500 symbols from the S&P 500 list returns 200 with ~500 rows. If 500 fails, lower `QUOTE_CHUNK` and say so in the commit message.
- [ ] **Step 5: Run, expect PASS.**
- [ ] **Step 6: Commit** — stage `movers_jobs.py`, `tasks.py`, `settings.py`, both test files; `git commit -m "feat(movers): 15-minute tick refreshes live lists and writes the daily close"`

---

### Task 5: Backfill, gap fill and Sunday rebuild

**Files:**
- Modify: `backend/analyzer/analyzer_utils/movers_jobs.py`, `backend/analyzer/tasks.py`, `backend/fintank_backend/settings.py`
- Create: `backend/analyzer/management/commands/movers.py` (add `management/__init__.py` and `management/commands/__init__.py` if missing)
- Test: `backend/analyzer/test_movers_backfill.py`, `backend/fintank_backend/test_beat_schedule.py`

**Interfaces:**
- Consumes: Tasks 1–3; price parquets at `s3://thetradingfloor/stock_data/stock_prices/daily/{SYMBOL}_prices.parquet` (date index or `date` column; use split-adjusted `close` and `volume`).
- Produces:
  - `backfill(start: date, end: date, only_missing: bool = True) -> dict` → `{"written": [dates], "skipped": {date: reasons}}`. Reads one symbol's parquet at a time, keeps rows in `[start - 1 trading day, end]`, computes `change_pct` close-to-close, applies the price/volume floor, groups by date and market, ranks, `check_backfill`, writes with `source="prices"`. Membership = today's universe.
  - `rebuild_by_stock(today: date) -> date` (reads daily files from `today - 379 days`, writes buckets, returns last date included).
  - `weekly(today: date) -> dict`: `backfill(last 30 trading days window, only_missing=True)` then `rebuild_by_stock(today)`.
  - Celery task `weekly_movers`; beat entry `crontab(minute=0, hour=12, day_of_week=0)`.
  - Command: `python manage.py movers backfill --years 5`, `python manage.py movers rebuild`, `python manage.py movers close --market us|tsx` (same-evening rerun: refuses unless `now` is after that market's close today and before the next open; reuses the Task 4 close path).

- [ ] **Step 1: Write the failing tests** (fake fs with three tiny price parquets, `LocMemCache`):
  - `test_backfill_writes_prices_source_and_skips_existing`: existing `quotes` file for a date is not overwritten when `only_missing=True`.
  - `test_backfill_skips_day_with_under_50`: tiny universe → that date in `skipped` with a reason.
  - `test_backfill_uses_adjusted_close`: a 2:1 split present in raw but not in `close` → no −50% row.
  - `test_rebuild_keeps_379_days`: rows older than `today - 379` absent; `built_through()` = last daily date.
  - `test_close_command_refuses_next_morning`: after the next open → `CommandError`.
  - `test_beat_weekly_entry`: Sunday 12:00 UTC.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.** Use `BACKFILL_MIN_SYMBOLS` for backfilled days; never call FMP from `backfill`/`weekly`.
- [ ] **Step 4: Run, expect PASS.**
- [ ] **Step 5: Commit** — `git commit -m "feat(movers): backfill from price parquets, Sunday gap fill and by-stock rebuild"` (stage exact paths).

---

### Task 6: API endpoints

**Files:**
- Modify: `backend/analyzer/views.py`, `backend/analyzer/urls.py`
- Test: `backend/analyzer/test_movers_views.py`

**Interfaces:**
- Consumes: Tasks 1–3.
- Produces (all `GET`, under `/api/`):
  - `movers/today/?market=us|tsx` → live payload from `get_live`; on a miss, the latest daily file's top 10 for that market with `is_open: false`; 503 `{"detail": "Movers are temporarily unavailable."}` if neither.
  - `movers/day/?date=YYYY-MM-DD&market=us|tsx` (`date` optional: missing = latest session with a file, or today's live lists while open) → `{"market","date","source","prev","next","lists": top_lists(rows, 20)}`; `prev`/`next` from Task 1 (`next` is `null` after the latest session). Today before the file exists → built from the live cache. No file → 404 `{"detail": "No data for this day."}`. Cache past days for 7 days under `movers:day:{market}:{date}`.
  - `movers/stock/<symbol>/` → `{"symbol","market","through","best":[{date,change_pct,close}],"worst":[...]}` over the last 365 days from `read_by_stock` + daily files after `built_through()`. Not in any list → 404. Cache under `movers:stock:{symbol}:{latest daily date}` for 1 day.
  - Validation: market ∉ {us,tsx}, bad date, future date, or symbol not matching `^[A-Z0-9][A-Z0-9.\-]{0,19}$` → 400 with a safe message (`MoversUnavailable` → 503; never echo exception text).
- [ ] **Step 1: Write the failing tests** (`APIClient`, `LocMemCache`, patched store): each 200 shape (including `movers/day/` without `date`); 400 for `market=uk`, `date=2026-02-30`, a future date; 404 for a holiday date and a non-member; 503 when S3 raises; `test_no_fmp_calls`: patch `utils.fmp_stable._get_list` to raise and call all three endpoints → no call made; `test_stock_new_listing_short_lists`.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement the three views and routes.**
- [ ] **Step 4: Run, expect PASS**, then the whole analyzer suite: `manage.py test analyzer` → all pass (report any failure by name).
- [ ] **Step 5: Commit** — `git commit -m "feat(movers): today, by-date and by-stock endpoints"`.

---

### Task 7: Frontend data layer

**Files:**
- Create: `src/utils/movers/format.mjs`, `src/utils/movers/format.test.mjs`, `src/hooks/useMovers.js`
- Modify: `src/utils/stockApi.js`

**Interfaces:**
- Produces:
  - `fetchMoversToday(market)`, `fetchMoversDay(date, market)`, `fetchStockBiggestDays(symbol)` in `stockApi.js` (same `request(...)` helper as `fetchFundFinder`).
  - `useMoversDay(date, market)`, `useStockBiggestDays(symbol)` (SWR, `revalidateOnFocus: false`, no retry on 400/404, `withIsLoading` like `useFundFinder`).
  - `format.mjs`: `fmtPct(x) -> "+6.2%" | "-5.1%"`, `fmtVolume(n) -> "1.2M"`, `fmtSessionLabel(payload) -> "Updated 14:15 ET" | "Close, Fri 27 Nov"`, `MARKETS = [{value:"us",label:"US"},{value:"tsx",label:"TSX"}]`, `SIZE_LABELS = {us:{large:"Large caps (S&P 500)",small:"Small caps (Russell 2000)"}, tsx:{large:"Large caps (TSX Composite)",small:"Small caps (TSX SmallCap)"}}`, `NO_REASON_COPY = "Moves only. We don't say why a stock moved."`.
- [ ] **Step 1: Write failing tests** in `format.test.mjs` (`node:test`): `fmtPct(6.24) === "+6.2%"`, `fmtPct(-5.06) === "-5.1%"`, `fmtPct(0) === "0.0%"`, `fmtVolume(1234567) === "1.2M"`, open payload → `"Updated 14:15 ET"` from an `as_of` of `2026-11-30T19:15:00Z`, closed payload → `"Close, Fri 27 Nov"`.
- [ ] **Step 2: Run, expect FAIL** — `node --test src/utils/movers/format.test.mjs`.
- [ ] **Step 3: Implement `format.mjs`, the fetchers and the hooks.**
- [ ] **Step 4: Run, expect PASS**; `npm run lint` clean for the touched files.
- [ ] **Step 5: Commit** — `git commit -m "feat(movers): frontend formatters, API calls and hooks"`.

---

### Task 8: Homepage section

**Files:**
- Create: `src/componentsLegacy/Movers/MoversBoard.js` (four lists for one market: large/small × gainers/losers; props `{ payload, n }`)
- Modify: `src/componentsLegacy/Homepage/MoversSection.js` (replace the two gainers/losers `Swiper` blocks; keep the heat map), `src/pages/index.js:20-24` (fetch `movers/today/?market=us` and `?market=tsx`, pass `moverData = {us, tsx}`), `src/data/index.json:16` (copy: "Today's biggest moves among S&P 500, Russell 2000, TSX Composite and TSX SmallCap companies.")

**Interfaces:**
- Consumes: Task 7 formatters, `SIZE_LABELS`.
- Produces: `MoversBoard` (reused by Task 9).
- Behaviour: each row shows symbol, name, price, % change and volume; US/TSX toggle (`ButtonGroup`, default **US**; TSX selected state survives re-render only, no persistence); label from `fmtSessionLabel`; each symbol links to `/stock-data/{symbol}`; link "See past days →" to `/movers`; when a market's payload is `null` that market's board shows "Movers are unavailable right now." The `Swiper`/`MoverReturns` usage for movers is removed (leave the files if other code imports them; check with grep).
- [ ] **Step 1:** Implement; **Step 2:** `npm run lint` clean; **Step 3:** state in the commit body that it was not run in a browser (the owner starts servers); **Step 4: Commit** — `git commit -m "feat(movers): homepage US/TSX large and small cap movers"`.

---

### Task 9: `/movers` page and stock page panel

**Files:**
- Create: `src/pages/movers.js`, `src/componentsLegacy/StockDetail/BiggestDays.js`
- Modify: `src/data/menu.json` (add `{"title": "Biggest Movers", "link": "/movers"}` under Market and Factor Research after Factor Performance), `src/pages/stock-data/[ticker].js` (render `<BiggestDays key={symbol} symbol={symbol} />` after `EarningsNotePanel`)

**Interfaces:**
- Consumes: `useMoversDay`, `useStockBiggestDays`, `MoversBoard` (with `n=20`), formatters.
- Behaviour:
  - `/movers`: query `?date=&market=`; no `date` → call the API without `date` (latest session). ◀/▶ use `prev`/`next`; ▶ disabled when `next` is `null`; date input; US/TSX toggle; 404 → "No trading data for this day."; shows `NO_REASON_COPY` and "History before 2026-12 uses current index members."
  - `BiggestDays`: title "Biggest days, past year"; two columns Best 10 / Worst 10 with date and `fmtPct`; each date links to `/movers?date={date}&market={market}`; returns `null` on 404, error or loading-empty (site rule: hide panels without data); shows `NO_REASON_COPY`.
- [ ] **Step 1:** Implement; **Step 2:** `npm run lint` clean; **Step 3: Commit** — `git commit -m "feat(movers): /movers by-date page, stock page biggest days, menu entry"`.

---

### Task 10: Remove the old FMP movers and update the runbook

**Files:**
- Modify: `backend/analyzer/views.py` (delete `get_gainers_losers_task`), `backend/analyzer/urls.py:10` (delete route), `backend/analyzer/tasks.py` (delete `update_gainers_losers`), `backend/analyzer/analyzer_utils/CorePerformanceTools.py:402-424` (delete `get_biggest_gainers_and_losers`), `backend/pipelines/README.md` is **not** touched; create `docs/market-movers.md` (runbook): commands (`movers backfill --years 5`, `movers rebuild`, `movers close --market`), S3 prefixes, beat entries, and the IAM requirement (PutObject on `thetradingfloor/movers/*`).
- Test: `grep -rn "gainers-losers\|get_biggest_gainers_and_losers\|update_gainers_losers" backend src` → no matches; `manage.py test analyzer fintank_backend` → all pass (name any failure; the known local-only failure `test_allauth_uses_the_last_proxy_hop` is pre-existing).
- [ ] **Step 1:** Delete; **Step 2:** run the grep and the suites; **Step 3: Commit** — `git commit -m "chore(movers): remove FMP biggest-gainers/losers path; movers runbook"`.

---

## Handover (session, not the implementer)

- PR title and description for the owner.
- IAM: numbered console steps adding an inline policy to the server's IAM user allowing `s3:PutObject` on `arn:aws:s3:::thetradingfloor/movers/*` (reads already allowed); done **before** the deploy.
- After the deploy: exact command for the one-time backfill on the server (`docker compose exec -T api python manage.py movers backfill --years 5`, checked against `deploy/docker-compose.yml` service names first), then `movers rebuild`.
- Update RECENT_CHANGES and project_overview (§3/4/5/10/11) in the private docs repo; rebuild the overview HTML.
