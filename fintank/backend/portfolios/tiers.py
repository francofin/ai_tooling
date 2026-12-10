"""Who sees what on the public portfolio pages, and the free-tier cut."""
import copy
from datetime import date, timedelta

from django.conf import settings

FREE_HOLDINGS = 10
FREE_ATTRIBUTION_EACH_SIDE = 5
FREE_STAT_KEYS = ("cagr", "sharpe", "max_drawdown")
FREE_DROPPED_FILES = ("trades.json", "holdings_history.json")
CURRENCIES = ("CAD", "USD")


def viewer_tier(user):
    if getattr(settings, "PORTFOLIOS_FREE_FOR_ALL", True):
        return "subscriber"
    if user is None or not getattr(user, "is_authenticated", False):
        return "free"
    if user.is_active and (user.is_staff or user.is_superuser):
        return "subscriber"
    profile = getattr(user, "userprofile", None)  # missing profile raises RelatedObjectDoesNotExist
    return "subscriber" if getattr(profile, "subscription_tier", "free") == "pro" else "free"


def _number(value):
    return value if isinstance(value, (int, float)) else 0.0


def _totals(rows, field):
    out = {}
    for row in rows:
        name = row.get(field)
        if name is None:
            continue
        out[name] = out.get(name, 0.0) + _number(row.get("weight"))
    return out


def _cut_holdings(payload):
    all_rows = payload.get("rows", [])
    top = sorted(all_rows, key=lambda r: _number(r.get("weight")), reverse=True)[:FREE_HOLDINGS]
    return {**payload, "rows": top,
            "country_totals": _totals(all_rows, "country"),
            "sector_totals": _totals(all_rows, "sector")}


def _cut_attribution(payload):
    out = copy.deepcopy(payload)
    side = FREE_ATTRIBUTION_EACH_SIDE
    for horizon in out.get("horizons", {}).values():
        for ccy in CURRENCIES:
            block = horizon.get(ccy)
            if not isinstance(block, dict) or "holdings" not in block:
                continue
            ranked = sorted(block["holdings"], key=lambda h: _number(h.get("contrib")), reverse=True)
            block["holdings"] = ranked if len(ranked) <= 2 * side else ranked[:side] + ranked[-side:]
    return out


def _cut_decisions(payload):
    out = dict(payload)
    out["best_buys"] = list(payload.get("best_buys", []))[:1]
    out["good_sells"] = list(payload.get("good_sells", []))[:1]
    out["worst_buys"] = []
    out["early_sells"] = []
    return out


def _cut_stats(stats):
    return {
        ccy: {"full": {k: v for k, v in block["full"].items() if k in FREE_STAT_KEYS}}
        for ccy, block in (stats or {}).items()
        if isinstance(block, dict) and isinstance(block.get("full"), dict)
    }


def _cut_summary(payload):
    out = dict(payload)
    if "stats" in out:
        out["stats"] = _cut_stats(out["stats"])
    if isinstance(out.get("benchmark"), dict) and "stats" in out["benchmark"]:
        out["benchmark"] = {**out["benchmark"], "stats": _cut_stats(out["benchmark"]["stats"])}
    return out


def cut(files, tier):
    if tier == "subscriber":
        return files
    out = {}
    for name, payload in files.items():
        if name in FREE_DROPPED_FILES:
            continue
        if name == "holdings.json":
            payload = _cut_holdings(payload)
        elif name == "attribution.json":
            payload = _cut_attribution(payload)
        elif name == "decisions.json":
            payload = _cut_decisions(payload)
        elif name == "benchmarks.json":
            payload = {k: v for k, v in payload.items() if k != "stats"}
        elif name == "summary.json":
            payload = _cut_summary(payload)
        out[name] = payload
    return out


def one_year_return(performance, ccy):
    """Trailing one-year return of the chained growth line (backtest, then live on top of it).

    The live segment restarts at 1.0, so it is scaled by the last backtest value, the same
    chaining the page's growth chart uses. None when there is under a year of history."""
    try:
        dates = performance["dates"]
        segments = performance.get("segment") or ["backtest"] * len(dates)
        values = performance[ccy]["portfolio"]
    except (KeyError, TypeError):
        return None
    chained, last_backtest = [], 1.0
    for day, seg, value in zip(dates, segments, values):
        if not isinstance(value, (int, float)):
            continue
        if seg == "live":
            chained.append((day, value * last_backtest))
        else:
            last_backtest = value
            chained.append((day, value))
    if not chained:
        return None
    try:
        last_day = date.fromisoformat(chained[-1][0])
        cutoff = (last_day.replace(year=last_day.year - 1) if not (last_day.month == 2 and last_day.day == 29)
                  else last_day - timedelta(days=365)).isoformat()
    except ValueError:
        return None
    base = None
    for day, value in chained:
        if day <= cutoff:
            base = value
        else:
            break
    if not base:
        return None
    return chained[-1][1] / base - 1
