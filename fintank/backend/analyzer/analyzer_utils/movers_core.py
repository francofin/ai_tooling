"""Pure logic for market movers: universe, sanity filter, ranking, checks. No I/O."""
import math
from datetime import date, datetime
from zoneinfo import ZoneInfo

PRICE_FLOOR = 2.0
TOP_HOME = 10
TOP_DAY = 20
TOP_STOCK = 10
COVERAGE_MIN = 0.90
EXTREME_PCT = 50.0
EXTREME_SHARE_MAX = 0.01
BACKFILL_MIN_SYMBOLS = 50
LISTS = {"us": ("sp500", "r2000"), "tsx": ("tsx", "tsx_small_cap")}  # first = large


def build_universe(constituents: dict[str, list[dict]]) -> dict[str, dict]:
    """{symbol: {name, market, size}}; the large list wins when a symbol is in both."""
    universe: dict[str, dict] = {}
    for market, (large, small) in LISTS.items():
        for size, key in (("small", small), ("large", large)):  # large last so it overrides
            for item in constituents.get(key) or []:
                symbol = item.get("asset") or item.get("symbol")
                if not symbol:
                    continue
                universe[symbol] = {"name": item.get("name") or item.get("companyName") or symbol,
                                    "market": market, "size": size}
    return universe


def _num(v) -> float | None:
    """Finite float, or None for missing, non-numeric, NaN or infinite values."""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _on_session(ts: float, session: date, tz: ZoneInfo) -> bool:
    try:
        return datetime.fromtimestamp(ts, tz).date() == session
    except (OverflowError, OSError, ValueError):
        return False


def is_priced(q: dict, session: date, tz: ZoneInfo) -> bool:
    """The quote has a usable price stamped on the session date (before the price floor and volume
    filters): what the close coverage check counts."""
    price, ts = _num(q.get("price")), _num(q.get("timestamp"))
    return price is not None and price > 0 and ts is not None and _on_session(ts, session, tz)


def quote_to_row(q: dict, member: dict, session: date, tz: ZoneInfo) -> dict | None:
    """Row for one FMP quote, or None if the sanity filter drops it."""
    price, pct = _num(q.get("price")), _num(q.get("changePercentage"))
    volume, ts = _num(q.get("volume")), _num(q.get("timestamp"))
    if price is None or pct is None or ts is None or volume is None:
        return None
    if price < PRICE_FLOOR or volume <= 0 or not _on_session(ts, session, tz):
        return None
    return {"symbol": q.get("symbol"), "name": member["name"], "market": member["market"],
            "size": member["size"], "close": price, "prev_close": _num(q.get("previousClose")),
            "change_pct": pct, "volume": volume}


def rank(rows: list[dict]) -> list[dict]:
    """Add rank_gain / rank_loss (1-based within market+size; None when not a gain/loss)."""
    out = [dict(r, rank_gain=None, rank_loss=None) for r in rows]
    groups: dict[tuple, list[dict]] = {}
    for r in out:
        groups.setdefault((r["market"], r["size"]), []).append(r)
    for group in groups.values():
        gains = sorted((r for r in group if r["change_pct"] > 0), key=lambda r: -r["change_pct"])
        losses = sorted((r for r in group if r["change_pct"] < 0), key=lambda r: r["change_pct"])
        for i, r in enumerate(gains, 1):
            r["rank_gain"] = i
        for i, r in enumerate(losses, 1):
            r["rank_loss"] = i
    return out


def top_lists(rows: list[dict], n: int) -> dict:
    """Top n gainers (positive only) and losers (negative only) per size for one market."""
    out = {}
    for size, key in (("large", "large"), ("small", "small")):
        sized = [r for r in rows if r["size"] == size]
        out[key] = {
            "gainers": sorted((r for r in sized if r["change_pct"] > 0), key=lambda r: -r["change_pct"])[:n],
            "losers": sorted((r for r in sized if r["change_pct"] < 0), key=lambda r: r["change_pct"])[:n],
        }
    return out


def check_close(rows: list[dict], priced: int, universe_size: int) -> list[str]:
    """Reasons a close publish should be held back (empty = OK), for one market.

    Coverage is `priced` (members with a session-dated quote, counted before the price floor and volume
    filters) over the universe; the extreme-move check runs on the filtered rows."""
    reasons = []
    coverage = priced / universe_size if universe_size else 0.0
    if coverage < COVERAGE_MIN:
        reasons.append(f"coverage {coverage:.0%} below {COVERAGE_MIN:.0%}")
    extreme = sum(1 for r in rows if abs(r["change_pct"]) > EXTREME_PCT)
    if extreme > EXTREME_SHARE_MAX * len(rows):
        reasons.append(f"extreme moves: {extreme} of {len(rows)} beyond {EXTREME_PCT:.0f}%")
    return reasons


def check_backfill(rows: list[dict]) -> list[str]:
    if len(rows) < BACKFILL_MIN_SYMBOLS:
        return [f"only {len(rows)} symbols, need {BACKFILL_MIN_SYMBOLS}"]
    return []


def biggest_days(rows: list[dict], n: int = TOP_STOCK) -> dict:
    """A stock's best (positive only) and worst (negative only) days; ties by date descending."""
    by_date = sorted(rows, key=lambda r: r["date"], reverse=True)  # stable: ties keep newest first
    best = sorted((r for r in by_date if r["change_pct"] > 0), key=lambda r: -r["change_pct"])[:n]
    worst = sorted((r for r in by_date if r["change_pct"] < 0), key=lambda r: r["change_pct"])[:n]
    return {"best": best, "worst": worst}
