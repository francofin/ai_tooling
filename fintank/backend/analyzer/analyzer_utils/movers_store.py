"""Storage for market movers: daily parquet files and by-stock shards in S3, live lists in Redis.

Everything lives under s3://thetradingfloor/movers/. This is the only module that
reads or writes those files; the Celery jobs and API views go through it.
"""
import gzip
import hashlib
import io
import json
from datetime import date

import pandas as pd
import requests
from django.core.cache import cache

from .CorePerformanceTools import data_getter

BUCKET_URL = "s3://thetradingfloor/"
DAILY_PREFIX = "movers/daily/"
BY_STOCK_PREFIX = "movers/by_stock/"
META_KEY = BY_STOCK_PREFIX + "_built.json"
BUCKETS = 64
LIVE_TTL = 7 * 24 * 3600
DATES_KEY = "movers:dates"
DATES_TTL = 300
LATEST_TTL = 300


def latest_key(market):
    return f"movers:latest:{market}"


DAILY_COLUMNS = ["date", "market", "size", "symbol", "name", "close", "prev_close", "change_pct", "volume",
                 "rank_gain", "rank_loss", "source"]

_READ_ERRORS = (requests.RequestException, ValueError, OSError)


class MoversUnavailable(Exception):
    """S3 failed; nothing was read."""


def bucket_of(symbol):
    return int(hashlib.md5(symbol.encode()).hexdigest(), 16) % BUCKETS


def _read_bytes(key):
    """File bytes, None if the file does not exist."""
    try:
        with data_getter.fs.open(BUCKET_URL + key) as f:
            return f.read()
    except FileNotFoundError:
        return None
    except _READ_ERRORS as exc:
        raise MoversUnavailable(f"could not read {key}") from exc


def _write_bytes(key, data):
    with data_getter.fs.open(BUCKET_URL + key, "wb") as f:
        f.write(data)


def _to_parquet(df):
    buf = io.BytesIO()
    df.to_parquet(buf, index=False)
    return buf.getvalue()


def _daily_key(day):
    return f"{DAILY_PREFIX}{day.isoformat()}.parquet"


def _by_stock_key(bucket):
    return f"{BY_STOCK_PREFIX}{bucket:02d}.parquet"


def read_daily(day):
    raw = _read_bytes(_daily_key(day))
    return None if raw is None else pd.read_parquet(io.BytesIO(raw))


def write_daily_market(day, market, rows, source):
    """Replace one market's rows in the day's file; the other market is untouched."""
    new = pd.DataFrame(rows).assign(date=day.isoformat(), source=source)
    new = new.reindex(columns=DAILY_COLUMNS)
    existing = read_daily(day)
    if existing is not None:
        kept = existing[existing["market"] != market]
        new = pd.concat([kept, new], ignore_index=True) if len(kept) else new
    _write_bytes(_daily_key(day), _to_parquet(new[DAILY_COLUMNS]))
    cache.delete_many([DATES_KEY, latest_key("us"), latest_key("tsx")])


def daily_dates():
    """Sorted dates of the daily files. The S3 listing is refreshed (s3fs would otherwise serve its
    in-process listing cache forever) and kept in the Django cache for DATES_TTL."""
    cached = cache.get(DATES_KEY)
    if cached is not None:
        return [date.fromisoformat(d) for d in cached]
    try:
        paths = data_getter.fs.ls(BUCKET_URL + DAILY_PREFIX, refresh=True)
    except FileNotFoundError:
        paths = []
    except _READ_ERRORS as exc:
        raise MoversUnavailable("could not list daily files") from exc
    days = []
    for path in paths:
        name = str(path).rsplit("/", 1)[-1]
        if not name.endswith(".parquet"):
            continue
        try:
            days.append(date.fromisoformat(name.removesuffix(".parquet")))
        except ValueError:
            continue
    days.sort()
    cache.set(DATES_KEY, [d.isoformat() for d in days], timeout=DATES_TTL)
    return days


def write_by_stock(df, built_through):
    """Write the full history sharded by symbol bucket (all 64 files), then the built-through marker."""
    buckets = df["symbol"].map(bucket_of)
    for bucket in range(BUCKETS):
        _write_bytes(_by_stock_key(bucket), _to_parquet(df[buckets == bucket]))
    _write_bytes(META_KEY, json.dumps({"built_through": built_through.isoformat()}).encode())


def read_by_stock(symbol):
    raw = _read_bytes(_by_stock_key(bucket_of(symbol)))
    if raw is None:
        return pd.DataFrame(columns=DAILY_COLUMNS)
    df = pd.read_parquet(io.BytesIO(raw))
    return df[df["symbol"] == symbol].reset_index(drop=True)


def built_through():
    raw = _read_bytes(META_KEY)
    if raw is None:
        return None
    return date.fromisoformat(json.loads(raw)["built_through"])


def live_key(market):
    return f"home:movers:{market}:v1"


def put_live(market, payload):
    cache.set(live_key(market), gzip.compress(json.dumps(payload).encode()), timeout=LIVE_TTL)


def get_live(market):
    blob = cache.get(live_key(market))
    return None if blob is None else json.loads(gzip.decompress(blob))
