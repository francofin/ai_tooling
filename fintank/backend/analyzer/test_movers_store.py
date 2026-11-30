import io
from datetime import date
from types import SimpleNamespace
from unittest import mock

import pandas as pd
from django.core.cache import cache
from django.test import SimpleTestCase, override_settings

from analyzer.analyzer_utils import movers_store as store

LOCMEM_CACHE = {
    'default': {
        'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
        'LOCATION': 'movers-store-tests',
    }
}
ROOT = "s3://thetradingfloor/"
DAY = date(2026, 11, 27)


class _Writer(io.BytesIO):
    def __init__(self, files, path):
        super().__init__()
        self.files, self.path = files, path

    def close(self):
        if not self.closed:
            self.files[self.path] = self.getvalue()
        super().close()


class FakeFS:
    """Dict-of-bytes stand-in for the s3fs filesystem."""

    def __init__(self):
        self.files = {}
        self.written = []
        self.ls_calls = []
        self.invalidated = []

    def open(self, path, mode="rb"):
        if mode == "wb":
            self.written.append(path)
            return _Writer(self.files, path)
        if path not in self.files:
            raise FileNotFoundError(path)
        return io.BytesIO(self.files[path])

    def cat_file(self, path):
        if path not in self.files:
            raise FileNotFoundError(path)
        return self.files[path]

    def invalidate_cache(self, path=None):
        self.invalidated.append(path)

    def exists(self, path):
        return path in self.files

    def ls(self, prefix, detail=False, refresh=False):
        self.ls_calls.append(refresh)
        prefix = prefix.rstrip("/") + "/"
        out = [p.removeprefix(ROOT) for p in self.files if p.startswith(prefix)]
        if not out:
            raise FileNotFoundError(prefix)
        return ["thetradingfloor/" + p for p in out]


class StaleListingFS(FakeFS):
    """Like s3fs in a second process: open() goes through a listing taken earlier, so it misses files
    written since and reads only the size recorded then. cat_file is a direct GET."""

    def __init__(self):
        super().__init__()
        self.listed = {}

    def snapshot(self):
        self.listed = {p: len(b) for p, b in self.files.items()}

    def open(self, path, mode="rb"):
        if mode == "wb":
            return super().open(path, mode)
        if path not in self.listed:
            raise FileNotFoundError(path)
        return io.BytesIO(self.files[path][:self.listed[path]])


def _row(symbol, market, change=1.5):
    return {"symbol": symbol, "name": symbol, "market": market, "size": "large", "close": 10.0,
            "prev_close": 9.0, "change_pct": change, "volume": 1000, "rank_gain": 1, "rank_loss": 5}


@override_settings(CACHES=LOCMEM_CACHE)
class MoversStoreTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.fs = FakeFS()
        patcher = mock.patch.object(store, "data_getter", SimpleNamespace(fs=self.fs))
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_write_daily_market_keeps_other_market(self):
        store.write_daily_market(DAY, "us", [_row("AAPL", "us")], "fmp")
        store.write_daily_market(DAY, "tsx", [_row("RY.TO", "tsx")], "fmp")
        df = store.read_daily(DAY)
        self.assertEqual(list(df.columns), store.DAILY_COLUMNS)
        self.assertEqual(set(df["symbol"]), {"AAPL", "RY.TO"})
        tsx_before = df[df["market"] == "tsx"].reset_index(drop=True)
        store.write_daily_market(DAY, "us", [_row("MSFT", "us"), _row("NVDA", "us")], "fmp")
        df = store.read_daily(DAY)
        self.assertEqual(set(df[df["market"] == "us"]["symbol"]), {"MSFT", "NVDA"})
        pd.testing.assert_frame_equal(df[df["market"] == "tsx"].reset_index(drop=True), tsx_before)
        self.assertEqual(set(df["date"]), {"2026-11-27"})

    def test_read_daily_missing_is_none(self):
        self.assertIsNone(store.read_daily(DAY))

    def test_daily_dates_sorted(self):
        self.assertEqual(store.daily_dates(), [])
        for d in (date(2026, 11, 27), date(2026, 11, 25), date(2026, 11, 26)):
            store.write_daily_market(d, "us", [_row("AAPL", "us")], "fmp")
        self.fs.files[ROOT + "movers/daily/notes.txt"] = b"x"
        self.assertEqual(store.daily_dates(), [date(2026, 11, 25), date(2026, 11, 26), date(2026, 11, 27)])

    def test_daily_dates_lists_with_refresh_and_caches(self):
        store.write_daily_market(DAY, "us", [_row("AAPL", "us")], "fmp")
        self.assertEqual(store.daily_dates(), [DAY])
        self.assertEqual(store.daily_dates(), [DAY])
        self.assertEqual(self.fs.ls_calls, [True])

    def test_write_daily_market_invalidates_cached_dates_and_latest(self):
        store.write_daily_market(DAY, "us", [_row("AAPL", "us")], "fmp")
        self.assertEqual(store.daily_dates(), [DAY])
        for key in ("movers:latest:us", "movers:latest:tsx"):
            cache.set(key, "stale", 300)
        nxt = date(2026, 11, 30)
        store.write_daily_market(nxt, "us", [_row("AAPL", "us")], "fmp")
        self.assertEqual(store.daily_dates(), [DAY, nxt])
        self.assertIsNone(cache.get("movers:latest:us"))
        self.assertIsNone(cache.get("movers:latest:tsx"))

    def test_by_stock_roundtrip_and_bucket(self):
        df = pd.DataFrame([{**_row("RY.TO", "tsx"), "date": "2026-11-27", "source": "fmp"},
                           {**_row("AAPL", "us"), "date": "2026-11-27", "source": "fmp"}])
        store.write_by_stock(df, DAY)
        self.assertEqual(store.built_through(), DAY)
        self.assertIn(ROOT + "movers/by_stock/_built.json", self.fs.files)
        got = store.read_by_stock("RY.TO")
        self.assertEqual(list(got["symbol"]), ["RY.TO"])
        path = f"{ROOT}{store.BY_STOCK_PREFIX}{store.bucket_of('RY.TO'):02d}.parquet"
        stored = pd.read_parquet(io.BytesIO(self.fs.files[path]))
        self.assertIn("RY.TO", set(stored["symbol"]))
        other = [p for p in self.fs.files if p.endswith(".parquet") and p != path]
        for p in other:
            self.assertNotIn("RY.TO", set(pd.read_parquet(io.BytesIO(self.fs.files[p]))["symbol"]))
        self.assertTrue(store.read_by_stock("ZZZ").empty)

    def test_built_through_none_when_absent(self):
        self.assertIsNone(store.built_through())

    def test_writes_only_under_movers_prefix(self):
        store.write_daily_market(DAY, "us", [_row("AAPL", "us")], "fmp")
        store.write_by_stock(store.read_daily(DAY), DAY)
        self.assertTrue(self.fs.written)
        for p in self.fs.written:
            self.assertTrue(p.startswith("s3://thetradingfloor/movers/"), p)

    def test_read_error_raises_unavailable(self):
        self.fs.cat_file = lambda *a, **k: (_ for _ in ()).throw(PermissionError("denied"))
        with self.assertRaises(store.MoversUnavailable):
            store.read_daily(DAY)

    def test_daily_dates_drops_the_s3fs_listing_cache(self):
        store.write_daily_market(DAY, "us", [_row("AAPL", "us")], "fmp")
        store.daily_dates()
        self.assertEqual(self.fs.invalidated, [ROOT + "movers/daily/"])

    def test_corrupt_daily_file_raises_unavailable(self):
        self.fs.files[ROOT + "movers/daily/2026-11-27.parquet"] = b"PAR1 truncated"
        with self.assertRaises(store.MoversUnavailable):
            store.read_daily(DAY)

    def test_corrupt_by_stock_file_raises_unavailable(self):
        path = f"{ROOT}{store.BY_STOCK_PREFIX}{store.bucket_of('AAPL'):02d}.parquet"
        self.fs.files[path] = b"not parquet"
        with self.assertRaises(store.MoversUnavailable):
            store.read_by_stock("AAPL")

    def test_bad_built_marker_raises_unavailable(self):
        for raw in (b"{not json", b"{}", b'{"built_through": "soon"}'):
            self.fs.files[ROOT + store.META_KEY] = raw
            with self.assertRaises(store.MoversUnavailable, msg=raw):
                store.built_through()

    def test_live_roundtrip(self):
        self.assertIsNone(store.get_live("us"))
        store.put_live("us", {"gainers": [1, 2]})
        self.assertEqual(store.get_live("us"), {"gainers": [1, 2]})
        self.assertIsNone(store.get_live("tsx"))
        self.assertEqual(store.live_key("us"), "home:movers:us:v1")


@override_settings(CACHES=LOCMEM_CACHE)
class StaleListingTests(SimpleTestCase):
    """A gunicorn worker or the Celery worker whose s3fs listing predates the latest writes."""

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.fs = StaleListingFS()
        patcher = mock.patch.object(store, "data_getter", SimpleNamespace(fs=self.fs))
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_file_written_after_the_listing_is_read(self):
        self.fs.snapshot()
        store.write_daily_market(DAY, "us", [_row("AAPL", "us")], "fmp")
        self.assertEqual(list(store.read_daily(DAY)["symbol"]), ["AAPL"])

    def test_rewritten_file_is_read_in_full(self):
        store.write_daily_market(DAY, "us", [_row("AAPL", "us")], "fmp")
        self.fs.snapshot()
        store.write_daily_market(DAY, "tsx", [_row(f"S{i}.TO", "tsx") for i in range(50)], "fmp")
        df = store.read_daily(DAY)
        self.assertEqual(len(df), 51)

    def test_merge_keeps_the_other_market_written_after_the_listing(self):
        self.fs.snapshot()
        store.write_daily_market(DAY, "us", [_row("AAPL", "us")], "fmp")
        store.write_daily_market(DAY, "tsx", [_row("RY.TO", "tsx")], "fmp")
        self.assertEqual(set(store.read_daily(DAY)["market"]), {"us", "tsx"})


class IamPolicyTests(SimpleTestCase):
    """The web server writes movers files (backfill, rebuild, `movers close` run in the api container)."""

    def test_policy_allows_put_on_movers_prefix(self):
        from pathlib import Path
        import json
        path = Path(__file__).resolve().parents[2] / "deploy" / "iam-django-policy.json"
        if not path.exists():  # backend copied without the repo, e.g. inside the api image
            self.skipTest("deploy/ not present")
        statements = {s["Sid"]: s for s in json.loads(path.read_text())["Statement"]}
        movers = statements["WriteMovers"]
        self.assertEqual((movers["Effect"], movers["Action"], movers["Resource"]),
                         ("Allow", "s3:PutObject", "arn:aws:s3:::thetradingfloor/movers/*"))
