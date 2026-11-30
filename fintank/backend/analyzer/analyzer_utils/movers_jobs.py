"""Market movers jobs: the 15-minute tick that refreshes live lists and writes each day's close."""
import logging
from datetime import datetime, timedelta, timezone as dt_timezone
from zoneinfo import ZoneInfo

from django.core.cache import cache

from utils.fmp_stable import batch_quotes

from .CorePerformanceTools import data_getter
from .market_hours import MARKETS, market_session
from .movers_core import LISTS, TOP_HOME, build_universe, check_close, quote_to_row, rank, top_lists
from .movers_store import get_live, put_live, read_daily, write_daily_market

log = logging.getLogger(__name__)

QUOTE_CHUNK = 500
CLOSE_DELAY = timedelta(minutes=30)
# After this, quotes may no longer be the close; the Sunday gap fill writes the day from price parquets.
CLOSE_WINDOW_END = timedelta(minutes=120)
UNIVERSE_TTL = 24 * 3600
LOCAL_TZ = {"us": ZoneInfo("America/New_York"), "tsx": ZoneInfo("America/Toronto")}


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
    """(ranked rows that pass the sanity filter, number of the market's members)."""
    members = {s: m for s, m in load_universe(today).items() if m["market"] == market}
    rows = []
    for q in fetch_quotes(list(members)):
        member = members.get(q.get("symbol"))
        if member is None:
            continue
        row = quote_to_row(q, member, today, tz)
        if row is not None:
            rows.append(row)
    return rank(rows), len(members)


def _payload(market, today, now, is_open, rows):
    return {"market": market, "session_date": today.isoformat(),
            "as_of": now.astimezone(dt_timezone.utc).isoformat(), "is_open": is_open,
            "lists": top_lists(rows, TOP_HOME)}


def _tick_market(market, now: datetime) -> str:
    tz = LOCAL_TZ[market]
    today = now.astimezone(tz).date()
    session = market_session(market, today)
    if session is None:
        return "idle"
    open_, close = session
    if open_ <= now <= close:
        rows, _ = _ranked_rows(market, today, tz)
        put_live(market, _payload(market, today, now, True, rows))
        return "live"
    if close + CLOSE_DELAY <= now <= close + CLOSE_WINDOW_END and not _has_rows(today, market):
        rows, universe_size = _ranked_rows(market, today, tz)
        reasons = check_close(rows, universe_size)
        if reasons:
            log.error("movers close for %s %s held back: %s", market, today, "; ".join(reasons))
            live = get_live(market)
            if live:  # keep the last lists and as_of, but stop calling the market open
                live["is_open"] = False
                put_live(market, live)
            return "closed-skipped:" + "; ".join(reasons)
        write_daily_market(today, market, rows, source="quotes")
        put_live(market, _payload(market, today, now, False, rows))
        return "closed-written"
    return "idle"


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
