import json
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest import mock
from zoneinfo import ZoneInfo

from django.core.cache import cache
from django.test import SimpleTestCase, override_settings

from analyzer.analyzer_utils import movers_jobs as jobs
from analyzer.analyzer_utils import movers_store as store
from analyzer.test_movers_store import LOCMEM_CACHE, FakeFS

ET = ZoneInfo("America/New_York")

UNIVERSE = {
    **{s: {"name": s, "market": "us", "size": "large"} for s in ("AAPL", "MSFT", "NVDA", "AMZN")},
    **{s: {"name": s, "market": "us", "size": "small"} for s in ("SMA", "SMB", "SMC", "SMD")},
    **{s: {"name": s, "market": "tsx", "size": "large"} for s in ("RY.TO", "TD.TO")},
    **{s: {"name": s, "market": "tsx", "size": "small"} for s in ("SA.TO", "SB.TO")},
}


def _et(y, m, d, hh, mm):
    return datetime(y, m, d, hh, mm, tzinfo=ET)


def _quotes_at(when, keep=1.0, cheap=None, stale=None):
    """fetch_quotes stand-in: one valid quote per symbol, stamped `when`; keeps the first `keep` share.
    `cheap` prices that share of the kept quotes at 1.50 (under the floor); `stale` stamps that share
    a day earlier."""
    def fetch(symbols):
        symbols = list(symbols)[: max(1, int(len(symbols) * keep))]
        n_cheap = int(len(symbols) * cheap) if cheap else 0
        n_stale = int(len(symbols) * stale) if stale else 0
        return [{"symbol": s, "price": 1.5 if i < n_cheap else 20.0 + i, "previousClose": 20.0,
                 "changePercentage": (i % 5) - 2.0 + 0.5, "volume": 1000,
                 "timestamp": int((when - timedelta(days=1) if i < n_stale else when).timestamp()), "name": s}
                for i, s in enumerate(symbols)]
    return fetch


@override_settings(CACHES=LOCMEM_CACHE)
class TickTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.fs = FakeFS()
        p = mock.patch.object(store, "data_getter", SimpleNamespace(fs=self.fs))
        p.start()
        self.addCleanup(p.stop)
        p = mock.patch.object(jobs, "load_universe", return_value=UNIVERSE)
        p.start()
        self.addCleanup(p.stop)

    def _tick(self, now, keep=1.0, **kw):
        with mock.patch.object(jobs, "fetch_quotes", side_effect=_quotes_at(now, keep, **kw)) as fetch:
            result = jobs.tick(now)
        return result, fetch

    def test_open_market_refreshes_live_only(self):
        now = _et(2026, 11, 30, 14, 0)
        with mock.patch.object(jobs, "put_live", wraps=store.put_live) as put_live:
            result, _ = self._tick(now)
        self.assertEqual(result, {"us": "live", "tsx": "live"})
        self.assertEqual(self.fs.written, [])
        payload = store.get_live("us")
        self.assertTrue(payload["is_open"])
        self.assertEqual(payload["market"], "us")
        self.assertEqual(payload["session_date"], "2026-11-30")
        self.assertEqual(payload["as_of"], "2026-11-30T19:00:00+00:00")
        self.assertEqual(set(payload["lists"]), {"large", "small"})
        self.assertTrue(payload["lists"]["large"]["gainers"])
        self.assertEqual(put_live.call_count, 2)
        json.dumps(payload)

    def test_close_written_once(self):
        result, _ = self._tick(_et(2026, 11, 30, 16, 30))
        self.assertEqual(result, {"us": "closed-written", "tsx": "closed-written"})
        df = store.read_daily(datetime(2026, 11, 30).date())
        us = df[df["market"] == "us"]
        self.assertEqual(len(us), 8)
        self.assertEqual(set(us["source"]), {"quotes"})
        self.assertFalse(store.get_live("us")["is_open"])
        writes = len(self.fs.written)

        result, fetch = self._tick(_et(2026, 11, 30, 16, 45))
        self.assertEqual(result, {"us": "idle", "tsx": "idle"})
        self.assertEqual(len(self.fs.written), writes)
        fetch.assert_not_called()

    def test_between_close_and_close_tick_is_idle(self):
        result, fetch = self._tick(_et(2026, 11, 30, 16, 15))
        self.assertEqual(result, {"us": "idle", "tsx": "idle"})
        fetch.assert_not_called()

    def test_past_close_window_is_idle(self):
        result, fetch = self._tick(_et(2026, 11, 30, 19, 0))
        self.assertEqual(result, {"us": "idle", "tsx": "idle"})
        fetch.assert_not_called()
        self.assertEqual(self.fs.written, [])

    def test_early_close_written_at_1330(self):
        result, _ = self._tick(_et(2026, 11, 27, 13, 30))
        self.assertEqual(result["us"], "closed-written")
        self.assertEqual(result["tsx"], "live")

    def test_victoria_day_tsx_idle(self):
        result, _ = self._tick(_et(2026, 5, 18, 16, 30))
        self.assertEqual(result, {"us": "closed-written", "tsx": "idle"})
        df = store.read_daily(datetime(2026, 5, 18).date())
        self.assertEqual(set(df["market"]), {"us"})

    def test_failed_check_skips_write(self):
        intraday = {"market": "us", "session_date": "2026-11-30", "as_of": "2026-11-30T20:45:00+00:00",
                    "is_open": True, "lists": {"large": {"gainers": [{"symbol": "AAPL"}], "losers": []}}}
        store.put_live("us", intraday)
        with self.assertLogs(jobs.log, level="ERROR") as logs:
            result, _ = self._tick(_et(2026, 11, 30, 16, 30), keep=0.5)
        self.assertTrue(result["us"].startswith("closed-skipped:"))
        self.assertIn("coverage", result["us"])
        self.assertIn("coverage", "\n".join(logs.output))
        self.assertEqual(self.fs.written, [])
        self.assertEqual(store.get_live("us"), dict(intraday, is_open=False))

    def test_close_coverage_counts_priced_members_under_the_floor(self):
        result, _ = self._tick(_et(2026, 11, 30, 16, 30), cheap=0.5)
        self.assertEqual(result, {"us": "closed-written", "tsx": "closed-written"})
        df = store.read_daily(datetime(2026, 11, 30).date())
        self.assertEqual(len(df[df["market"] == "us"]), 4)
        self.assertTrue((df["close"] >= 2.0).all())

    def test_close_coverage_fails_on_stale_quotes(self):
        with self.assertLogs(jobs.log, level="ERROR"):
            result, _ = self._tick(_et(2026, 11, 30, 16, 30), stale=0.5)
        self.assertIn("coverage", result["us"])
        self.assertIn("coverage", result["tsx"])
        self.assertEqual(self.fs.written, [])

    def test_one_market_failure_does_not_stop_the_other(self):
        now = _et(2026, 11, 30, 14, 0)
        good = _quotes_at(now)

        def fetch(symbols):
            if any(s.endswith(".TO") for s in symbols):
                raise ConnectionError("boom")
            return good(symbols)

        with mock.patch.object(jobs, "fetch_quotes", side_effect=fetch), \
                self.assertLogs(jobs.log, level="ERROR"):
            result = jobs.tick(now)
        self.assertEqual(result, {"us": "live", "tsx": "error:ConnectionError"})


@override_settings(CACHES=LOCMEM_CACHE)
class HelperTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    def test_fetch_quotes_chunks(self):
        symbols = [f"S{i}" for i in range(jobs.QUOTE_CHUNK * 2 + 3)]
        with mock.patch.object(jobs, "batch_quotes", side_effect=lambda chunk: [{"symbol": s} for s in chunk]) as bq:
            out = jobs.fetch_quotes(symbols)
        self.assertEqual([len(c.args[0]) for c in bq.call_args_list], [500, 500, 3])
        self.assertEqual(len(out), len(symbols))

    def test_load_universe_cached_for_the_day(self):
        lists = {"sp500": [{"asset": "AAPL", "name": "Apple"}], "r2000": [], "tsx": [], "tsx_small_cap": []}
        getter = SimpleNamespace(get_index_constituents=mock.Mock(side_effect=lambda k: lists[k]))
        day = datetime(2026, 11, 30).date()
        with mock.patch.object(jobs, "data_getter", getter):
            first = jobs.load_universe(day)
            second = jobs.load_universe(day)
        self.assertEqual(first, {"AAPL": {"name": "Apple", "market": "us", "size": "large"}})
        self.assertEqual(second, first)
        self.assertEqual(getter.get_index_constituents.call_count, 4)
        self.assertIsNotNone(cache.get("movers:universe:2026-11-30"))
