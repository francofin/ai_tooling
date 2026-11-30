"""Market movers jobs: the 15-minute tick that refreshes live lists and writes each day's close,
plus the backfill from price parquets and the Sunday gap fill and by-stock rebuild (no FMP calls)."""
import logging
from datetime import date, datetime, timedelta, timezone as dt_timezone
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from django.core.cache import cache

from utils.fmp_stable import batch_quotes

from .CorePerformanceTools import data_getter
from .market_hours import MARKETS, market_session, previous_trading_day, trading_days
from .movers_core import (LISTS, PRICE_FLOOR, TOP_DAY, build_universe, check_backfill, check_close,
                          is_priced, quote_to_row, rank, top_lists)
from .movers_store import (BUCKET_URL, daily_dates, get_live, put_live, read_daily, write_by_stock,
                           write_daily_market)

log = logging.getLogger(__name__)

QUOTE_CHUNK = 500
CLOSE_DELAY = timedelta(minutes=30)
# After this, quotes may no longer be the close; the Sunday gap fill writes the day from price parquets.
CLOSE_WINDOW_END = timedelta(minutes=120)
UNIVERSE_TTL = 24 * 3600
LOCAL_TZ = {"us": ZoneInfo("America/New_York"), "tsx": ZoneInfo("America/Toronto")}
PRICES_PREFIX = "stock_data/stock_prices/daily/"
BY_STOCK_DAYS = 379
# About a year of trading days per pass: each pass rereads the price files but holds one year of rows.
BACKFILL_CHUNK_DAYS = 252
GAP_FILL_DAYS = 30  # trading days per market; older gaps need `manage.py movers backfill`


def fetch_quotes(symbols: list[str]) -> list[dict]:
    """Batch quotes for all symbols, QUOTE_CHUNK symbols per FMP call."""
    symbols = list(symbols)
    quotes = []
    for i in range(0, len(symbols), QUOTE_CHUNK):
        quotes.extend(batch_quotes(symbols[i:i + QUOTE_CHUNK]))
    return quotes


def load_universe(day) -> dict:
    """{symbol: {name, market, size}} over the four lists, cached for the day."""
    key = f"movers:universe:{day.isoformat()}"
    universe = cache.get(key)
    if universe is None:
        lists = [key_ for pair in LISTS.values() for key_ in pair]
        universe = build_universe({k: data_getter.get_index_constituents(k) for k in lists})
        cache.set(key, universe, timeout=UNIVERSE_TTL)
    return universe


def _has_rows(day, market) -> bool:
    df = read_daily(day)
    return df is not None and bool((df["market"] == market).any())


def _ranked_rows(market, today, tz):
    """(ranked rows that pass the sanity filter, members priced for the session, number of members).

    "Priced" is counted before the price floor and volume filters, so small caps under $2 count."""
    members = {s: m for s, m in load_universe(today).items() if m["market"] == market}
    rows, priced = [], set()
    for q in fetch_quotes(list(members)):
        symbol = q.get("symbol")
        member = members.get(symbol)
        if member is None:
            continue
        if is_priced(q, today, tz):
            priced.add(symbol)
        row = quote_to_row(q, member, today, tz)
        if row is not None:
            rows.append(row)
    return rank(rows), len(priced), len(members)


def _payload(market, today, now, is_open, rows):
    return {"market": market, "session_date": today.isoformat(),
            "as_of": now.astimezone(dt_timezone.utc).isoformat(), "is_open": is_open,
            "lists": top_lists(rows, TOP_DAY)}


def _tick_market(market, now: datetime) -> str:
    tz = LOCAL_TZ[market]
    today = now.astimezone(tz).date()
    session = market_session(market, today)
    if session is None:
        return "idle"
    open_, close = session
    if open_ <= now <= close:
        rows, _, _ = _ranked_rows(market, today, tz)
        put_live(market, _payload(market, today, now, True, rows))
        return "live"
    if close + CLOSE_DELAY <= now <= close + CLOSE_WINDOW_END and not _has_rows(today, market):
        return close_market(market, today, now)
    return "idle"


def close_market(market, day, now: datetime) -> str:
    """Write the day's close from quotes if the close checks pass; used by the tick and `movers close`."""
    rows, priced, universe_size = _ranked_rows(market, day, LOCAL_TZ[market])
    reasons = check_close(rows, priced, universe_size)
    if reasons:
        log.error("movers close for %s %s held back: %s", market, day, "; ".join(reasons))
        live = get_live(market)
        if live:  # keep the last lists and as_of, but stop calling the market open
            live["is_open"] = False
            put_live(market, live)
        return "closed-skipped:" + "; ".join(reasons)
    write_daily_market(day, market, rows, source="quotes")
    put_live(market, _payload(market, day, now, False, rows))
    return "closed-written"


def tick(now: datetime) -> dict:
    """One 15-minute tick for every market; a failure in one market leaves the other alone."""
    result = {}
    for market in MARKETS:
        try:
            result[market] = _tick_market(market, now)
        except Exception as exc:  # per market: FMP or S3 failure
            # Only the exception name: request errors carry the URL, which holds the API key.
            log.error("movers tick for %s failed: %s", market, type(exc).__name__)
            result[market] = f"error:{type(exc).__name__}"
    return result


# ---------------------------------------------------------------------------
# Backfill from price parquets, Sunday gap fill, by-stock rebuild. No FMP calls.
# ---------------------------------------------------------------------------
def _read_prices(symbol):
    """Split-adjusted close and volume for one symbol on a DatetimeIndex (oldest first)."""
    with data_getter.fs.open(f"{BUCKET_URL}{PRICES_PREFIX}{symbol}_prices.parquet") as f:
        df = pq.read_table(f, columns=["date", "close", "volume"]).to_pandas()
    if "date" in df.columns:
        df = df.set_index("date")
    df.index = pd.to_datetime(df.index).normalize()
    return df.sort_index()


def _filled_days(market, days) -> set:
    """Days in `days` whose daily file already holds rows for `market`."""
    existing = set(daily_dates()) & set(days)
    return {d for d in existing if _has_rows(d, market)}


def _backfill_market(market, start, end, only_missing, universe):
    """(written days, {day: reasons}, missing price files) for one market, BACKFILL_CHUNK_DAYS at a time."""
    days = trading_days(market, start, end)
    if only_missing:
        days = sorted(set(days) - _filled_days(market, days))
    members = {s: m for s, m in universe.items() if m["market"] == market}
    written, skipped, missing = [], {}, set()
    for i in range(0, len(days), BACKFILL_CHUNK_DAYS):
        chunk = days[i:i + BACKFILL_CHUNK_DAYS]
        log.info("movers backfill %s: %s to %s", market, chunk[0], chunk[-1])
        w, s, m = _backfill_chunk(market, chunk, members)
        written += w
        skipped.update(s)
        missing |= m
    return written, skipped, len(missing)


def _backfill_chunk(market, days, members):
    """(written days, {day: reasons}, symbols without a readable price file) for consecutive `days`.

    Rows are kept as flat numpy arrays (dates as datetime64) so the peak stays at about one chunk.
    """
    first = pd.Timestamp(previous_trading_day(market, days[0]))  # the first day needs the close before it
    last = pd.Timestamp(days[-1])
    wanted = pd.DatetimeIndex([pd.Timestamp(d) for d in days])
    symbols = sorted(members)
    parts, missing = [], set()
    for code, symbol in enumerate(symbols):
        try:
            prices = _read_prices(symbol)
        except FileNotFoundError:
            missing.add(symbol)
            continue
        except (OSError, ValueError, KeyError, pa.ArrowException) as exc:
            log.warning("movers backfill: unreadable prices for %s: %s", symbol, type(exc).__name__)
            missing.add(symbol)
            continue
        window = prices.loc[first:last]
        close = window["close"].to_numpy(dtype="float64")
        volume = window["volume"].to_numpy(dtype="float64")
        prev = np.concatenate(([np.nan], close[:-1]))
        with np.errstate(divide="ignore", invalid="ignore"):
            change = (close / prev - 1) * 100
        keep = (window.index.isin(wanted) & (close >= PRICE_FLOOR) & (volume > 0) & (prev > 0)
                & np.isfinite(change))
        if keep.any():
            parts.append((window.index.values[keep], np.full(keep.sum(), code, dtype="int32"),
                          close[keep], prev[keep], change[keep], volume[keep]))
        if (code + 1) % 500 == 0:
            log.info("movers backfill %s: read %d of %d price files", market, code + 1, len(symbols))
    if parts:
        dates, codes, close, prev, change, volume = (np.concatenate(col) for col in zip(*parts))
        del parts
        order = np.argsort(dates, kind="stable")
        dates, codes, close, prev, change, volume = (a[order] for a in (dates, codes, close, prev, change, volume))
    else:
        dates = np.array([], dtype="datetime64[ns]")
    written, skipped = [], {}
    for day in days:
        lo, hi = np.searchsorted(dates, np.datetime64(pd.Timestamp(day)), side="left"), \
            np.searchsorted(dates, np.datetime64(pd.Timestamp(day)), side="right")
        rows = []
        for j in range(lo, hi):
            symbol = symbols[codes[j]]
            member = members[symbol]
            rows.append({"symbol": symbol, "name": member["name"], "market": market, "size": member["size"],
                         "close": float(close[j]), "prev_close": float(prev[j]),
                         "change_pct": float(change[j]), "volume": float(volume[j])})
        reasons = check_backfill(rows)
        if reasons:
            skipped[day] = [f"{market}: {reason}" for reason in reasons]
            continue
        write_daily_market(day, market, rank(rows), source="prices")
        written.append(day)
    return written, skipped, missing


def _merge(results) -> dict:
    written, skipped, missing = set(), {}, 0
    for w, s, m in results:
        written.update(w)
        for day, reasons in s.items():
            skipped.setdefault(day, []).extend(reasons)
        missing += m
    return {"written": sorted(written), "skipped": dict(sorted(skipped.items())), "missing_files": missing}


def _today():
    return datetime.now(LOCAL_TZ["us"]).date()


def backfill(start: date, end: date, only_missing: bool = True) -> dict:
    """Daily mover files for [start, end] from the price parquets, membership from today's universe.

    Returns {"written": [dates], "skipped": {date: reasons}, "missing_files": n}.
    """
    universe = load_universe(_today())
    return _merge(_backfill_market(m, start, end, only_missing, universe) for m in MARKETS)


def rebuild_by_stock(today: date) -> date | None:
    """Re-sort the last BY_STOCK_DAYS days of daily files into by-stock files; the last day included."""
    cutoff = today - timedelta(days=BY_STOCK_DAYS)
    days = [d for d in daily_dates() if cutoff <= d <= today]
    frames = [df for df in (read_daily(d) for d in days) if df is not None and len(df)]
    if not frames:
        log.warning("movers rebuild: no daily files since %s", cutoff)
        return None
    write_by_stock(pd.concat(frames, ignore_index=True), built_through=days[-1])
    return days[-1]


def weekly(today: date) -> dict:
    """Sunday job: fill missing days in each market's last GAP_FILL_DAYS trading days, then rebuild."""
    end = today - timedelta(days=1)  # never the day in progress
    universe = load_universe(today)
    results = []
    for market in MARKETS:
        window = trading_days(market, end - timedelta(days=GAP_FILL_DAYS * 2), end)[-GAP_FILL_DAYS:]
        if window:
            results.append(_backfill_market(market, window[0], end, only_missing=True, universe=universe))
    result = _merge(results)
    built = rebuild_by_stock(today)
    return {"written": [d.isoformat() for d in result["written"]],
            "skipped": {d.isoformat(): r for d, r in result["skipped"].items()},
            "missing_files": result["missing_files"],
            "built_through": built.isoformat() if built else None}
