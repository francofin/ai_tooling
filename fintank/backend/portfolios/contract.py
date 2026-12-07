"""File contract for portfolio builds.

A private offline build writes these files, a staff API reads them, and a
publish command copies them. No Django imports: other packages import this.
"""
import hashlib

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

PUBLIC_FORBIDDEN_KEYS = {
    "score", "rank", "components", "rule", "reason", "gate_pass",
    "debt_stop_pass", "liquidity_pass", "exposures", "threshold",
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


def _forbidden_paths(node, path=""):
    if isinstance(node, dict):
        for key, value in node.items():
            if key in PUBLIC_FORBIDDEN_KEYS:
                yield key
            yield from _forbidden_paths(value, f"{path}.{key}")
    elif isinstance(node, list):
        for item in node:
            yield from _forbidden_paths(item, path)


def validate_file(name: str, payload: dict) -> list:
    problems = []
    for key in sorted(REQUIRED_KEYS.get(name, ())):
        if key not in payload:
            problems.append(f"{name}: missing key '{key}'")
    if name in PUBLIC_FILES:
        for key in sorted(set(_forbidden_paths(payload))):
            problems.append(f"{name}: forbidden key '{key}'")
    return problems
