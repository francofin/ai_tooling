"""Reads staged portfolio builds from S3 for the staff review page.

Only builds listed in the staging index are served: the offline upload writes
the index last, so a half-finished upload is never visible. Results are cached
in Redis as gzipped JSON, like journal/article_store.py.
"""
import gzip
import json
import logging

from django.core.cache import cache

from utils.StockCalculations import get_fs

from . import contract

logger = logging.getLogger(__name__)

INDEX_CACHE_KEY = "portfolios:staging:index:v1"
INDEX_CACHE_TTL = 60
BUILD_CACHE_TTL = 7 * 86400  # a staged build never changes


class BuildNotFound(Exception):
    """The build is not listed in the staging index."""


class StoreUnavailable(Exception):
    """S3 could not be read, or a listed build is unreadable."""


def _cache_get(key):
    blob = cache.get(key)
    if not blob:
        return None
    try:
        return json.loads(gzip.decompress(blob))
    except Exception:
        logger.warning("portfolios: discarding unreadable cache entry %s", key)
        cache.delete(key)
        return None


def _cache_set(key, payload, ttl):
    cache.set(key, gzip.compress(json.dumps(payload).encode("utf-8")), timeout=ttl)


def _read_json(key):
    with get_fs().open(f"{contract.BUCKET}/{key}", "rb") as handle:
        return json.loads(handle.read().decode("utf-8"))


def staging_index():
    cached = _cache_get(INDEX_CACHE_KEY)
    if cached is not None:
        return cached
    try:
        builds = _read_json(contract.STAGING_INDEX_KEY).get("builds", [])
    except FileNotFoundError:
        builds = []  # nothing staged yet
    except Exception as error:
        raise StoreUnavailable("staging index unreadable") from error
    builds = [{**b, "source": "staging"} for b in builds]
    _cache_set(INDEX_CACHE_KEY, builds, INDEX_CACHE_TTL)
    return builds


def staged_build(pid, build_id):
    if not any(
        b.get("portfolio_id") == pid and b.get("build_id") == build_id
        for b in staging_index()
    ):
        raise BuildNotFound(f"{pid}/{build_id}")

    key = f"portfolios:build:{pid}:{build_id}:v1"
    cached = _cache_get(key)
    if cached is not None:
        return cached

    prefix = contract.staging_prefix(pid, build_id)
    try:
        manifest = _read_json(f"{prefix}/{contract.MANIFEST}")
        listed = manifest.get("files", {})
        result = {"manifest": manifest, "public": {}, "review": {}}
        for folder, allowed in (
            ("public", contract.PUBLIC_FILES),
            ("review", contract.REVIEW_FILES),
        ):
            for name in listed.get(folder, []):
                if name not in allowed:
                    continue
                try:
                    result[folder][name] = _read_json(f"{prefix}/{folder}/{name}")
                except FileNotFoundError:
                    continue  # a failed build may lack some listed files
    except Exception as error:
        raise StoreUnavailable(f"build {pid}/{build_id} unreadable") from error
    _cache_set(key, result, BUILD_CACHE_TTL)
    return result


def review_index():
    """Local builds (DEBUG only) merged with staged ones; local wins on a clash."""
    from . import local_store

    local = local_store.local_index()
    try:
        staged = staging_index()
    except StoreUnavailable:
        if local_store.local_dir() is None:
            raise
        logger.warning("portfolios: S3 unavailable, listing local builds only")
        staged = []
    seen = {(b["portfolio_id"], b["build_id"]) for b in local}
    merged = local + [
        b for b in staged if (b.get("portfolio_id"), b.get("build_id")) not in seen
    ]
    merged.sort(key=lambda b: str(b.get("build_id", "")), reverse=True)
    return merged


def review_build(pid, build_id):
    from . import local_store

    try:
        return local_store.local_build(pid, build_id)
    except BuildNotFound:
        return staged_build(pid, build_id)
