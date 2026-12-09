"""File contract for portfolio builds.

A private offline build writes these files, a staff API reads them, and a
publish command copies them. No Django imports: other packages import this.
"""
import hashlib
import re

BUCKET = "thetradingfloor"
STAGING_PREFIX = "portfolios/staging"
LIVE_PREFIX = "portfolios/live"
STAGING_INDEX_KEY = "portfolios/staging/index.json"
LIVE_INDEX_KEY = "portfolios/live/index.json"

BUILD_ID_RE = r"^\d{8}-\d{4}$"  # UTC YYYYMMDD-HHMM, URL-safe
PID_RE = r"^[a-z0-9_]{1,40}$"

PUBLIC_FILES = (
    "summary.json",
    "performance.json",
    "holdings.json",
    "holdings_history.json",
    "trades.json",
)
REVIEW_FILES = (
    "universe.json",
    "trade_reasons.json",
    "exposures.json",
    "checks.json",
    "research.json",
    "diff.json",
    "state.json",
)

# Build-root manifest keys: portfolio_id, name, build_id, rules_version,
# created_at, inception_date (str|None), checks_verdict ("pass"|"warn"|"fail"),
# version (see public_version), files {"public": [...], "review": [...]}
MANIFEST = "manifest.json"

REQUIRED_KEYS = {
    "summary.json": {
        "portfolio_id", "name", "as_of", "currencies", "inception_date",
        "fit_period", "test_period_start", "stats", "benchmark",
        "disclaimer", "known_limits",
    },
    "performance.json": {"dates", "CAD", "USD", "segment"},
    "holdings.json": {"as_of", "rows", "cash"},
    "holdings_history.json": {"rows"},
    "trades.json": {"rows"},
    "universe.json": {"as_of", "rows"},
    "trade_reasons.json": {"rows"},
    "exposures.json": {"as_of", "factors", "portfolio", "holdings"},
    "checks.json": {"verdict", "results"},
    "research.json": {"fit_period", "grid", "chosen"},
    "diff.json": {"against_build", "added", "removed", "weight_changes", "stats_change"},
    "state.json": {
        "last_decision_date", "weights", "cash", "live_last", "inception_date",
    },
}

# Public files may carry only the keys listed here (an allow-list, at every depth).
# A schema node is None (a plain value, or a list of plain values), a dict of
# {key: node}, or a _Keys(pattern, node) for keys named by data (years, currencies).
# Lists are transparent: each item is checked against the node.


class _Keys:
    def __init__(self, pattern: str, node):
        self.pattern = re.compile(pattern)
        self.node = node


CURRENCY_KEYS = ("CAD", "USD")
SEGMENT_KEYS = ("full", "test", "live")
STAT_KEYS = ("cagr", "annualized_volatility", "sharpe", "sortino", "max_drawdown",
             "calmar", "beta", "up_capture", "down_capture")

_STATS = {**{k: None for k in STAT_KEYS},
          "calendar_year_returns": {_Keys(r"^\d{4}$", None): None}}
_STATS_BY_CURRENCY = {ccy: {seg: _STATS for seg in SEGMENT_KEYS} for ccy in CURRENCY_KEYS}
_SERIES = {"portfolio": None, "benchmark": None}

PUBLIC_SCHEMA = {
    "summary.json": {
        "portfolio_id": None, "name": None, "as_of": None, "currencies": None,
        "inception_date": None, "rules_version": None, "backtest_start": None,
        "fit_period": None, "test_period_start": None, "stats": _STATS_BY_CURRENCY,
        "benchmark": {"name": None, "stats": _STATS_BY_CURRENCY},
        "disclaimer": None, "known_limits": None,
        "rules_changes": {"date": None, "from": None, "to": None},
    },
    "performance.json": {
        "dates": None, "segment": None, **{ccy: _SERIES for ccy in CURRENCY_KEYS},
    },
    "holdings.json": {
        "as_of": None,
        "rows": {"symbol": None, "name": None, "country": None, "sector": None, "weight": None},
        "cash": {_Keys(r"^[A-Z]{2}$", None): None},
    },
    "holdings_history.json": {"rows": {"date": None, "symbol": None, "weight": None}},
    "trades.json": {
        "rows": {"date": None, "symbol": None, "action": None, "weight_before": None,
                 "weight_after": None, "segment": None},
    },
}


def staging_prefix(pid: str, build_id: str) -> str:
    return f"{STAGING_PREFIX}/{pid}/{build_id}"


def live_prefix(pid: str, version: str) -> str:
    return f"{LIVE_PREFIX}/{pid}/{version}"


def public_version(files: dict) -> str:
    h = hashlib.sha256()
    for name in sorted(files):
        h.update(files[name])
    return h.hexdigest()[:16]


def _child(schema, key: str):
    """The schema node for `key` under `schema`, or _MISSING if the key is not allowed."""
    if not isinstance(schema, dict):
        return _MISSING
    if key in schema:
        return schema[key]
    for pattern in schema:
        if isinstance(pattern, _Keys) and pattern.pattern.match(key):
            return pattern.node
    return _MISSING


_MISSING = object()


def _unlisted_keys(node, schema, path=""):
    if isinstance(node, dict):
        for key, value in node.items():
            dotted = f"{path}.{key}" if path else str(key)
            child = _child(schema, str(key))
            if child is _MISSING:
                yield dotted
            else:
                yield from _unlisted_keys(value, child, dotted)
    elif isinstance(node, list):
        for item in node:
            yield from _unlisted_keys(item, schema, path)


def validate_file(name: str, payload: dict) -> list:
    problems = []
    for key in sorted(REQUIRED_KEYS.get(name, ())):
        if key not in payload:
            problems.append(f"{name}: missing key '{key}'")
    if name in PUBLIC_SCHEMA:
        for key in sorted(set(_unlisted_keys(payload, PUBLIC_SCHEMA[name]))):
            problems.append(f"{name}: key '{key}' is not allowed")
    return problems
