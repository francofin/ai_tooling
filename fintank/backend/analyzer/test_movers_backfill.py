import io
from datetime import date, datetime, timedelta
from types import SimpleNamespace
from unittest import mock
from zoneinfo import ZoneInfo

import pandas as pd
from django.core.cache import cache
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, override_settings

from analyzer.analyzer_utils import movers_jobs as jobs
from analyzer.analyzer_utils import movers_store as store
from analyzer.management.commands import movers as movers_command
from analyzer.test_movers_store import LOCMEM_CACHE, ROOT, FakeFS

ET = ZoneInfo("America/New_York")
# 2026-11-26 is US Thanksgiving: no US row that day.
PRICE_DAYS = [date(2026, 11, 19), date(2026, 11, 20), date(2026, 11, 23), date(2026, 11, 24),
              date(2026, 11, 25), date(2026, 11, 27)]
US_SYMBOLS = [f"S{i:02d}" for i in range(55)]
UNIVERSE = {s: {"name": f"{s} Inc", "market": "us", "size": "large" if i < 30 else "small"}
            for i, s in enumerate(US_SYMBOLS)}


def _price_key(symbol):
    return f"{ROOT}stock_data/stock_prices/daily/{symbol}_prices.parquet"


def _price_parquet(closes, days=PRICE_DAYS, volume=1000.0, raw=None, returns=0.0):
    """Price file shaped like build_price_parquets: DatetimeIndex named date, oldest first."""
    index = pd.DatetimeIndex(pd.to_datetime(days[:len(closes)]), name="date")
    raw = closes if raw is None else raw
    df = pd.DataFrame({"open": raw, "high": raw, "low": raw, "close": closes,
                       "adjClose": raw, "volume": volume, "returns": returns}, index=index)
    buf = io.BytesIO()
    df.to_parquet(buf)
    return buf.getvalue()


@override_settings(CACHES=LOCMEM_CACHE)
class BackfillTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.fs = FakeFS()
        for name in ("store", "jobs"):
            module = store if name == "store" else jobs
            p = mock.patch.object(module, "data_getter", SimpleNamespace(fs=self.fs))
            p.start()
            self.addCleanup(p.stop)
        self.universe = dict(UNIVERSE)
        p = mock.patch.object(jobs, "load_universe", side_effect=lambda day: self.universe)
        p.start()
        self.addCleanup(p.stop)
        p = mock.patch.object(jobs, "batch_quotes", side_effect=AssertionError("no FMP calls"))
        p.start()
        self.addCleanup(p.stop)

    def _write_prices(self, symbols=US_SYMBOLS):
        for i, s in enumerate(symbols):
            base = 10.0 + i
            closes = [base, base * 1.01, base * 1.02, base * 0.99, base * 1.03, base * 1.04]
            self.fs.files[_price_key(s)] = _price_parquet(closes)

    def test_backfill_writes_prices_source_and_skips_existing(self):
        self._write_prices()
        quotes_rows = [{"symbol": "S00", "name": "S00 Inc", "market": "us", "size": "large", "close": 1.0,
                        "prev_close": 1.0, "change_pct": 9.9, "volume": 1.0, "rank_gain": 1, "rank_loss": None}]
        store.write_daily_market(date(2026, 11, 24), "us", quotes_rows, source="quotes")

        result = jobs.backfill(date(2026, 11, 23), date(2026, 11, 27))

        self.assertEqual(result["written"], [date(2026, 11, 23), date(2026, 11, 25), date(2026, 11, 27)])
        kept = store.read_daily(date(2026, 11, 24))
        self.assertEqual(list(kept["source"]), ["quotes"])
        self.assertEqual(kept["change_pct"].tolist(), [9.9])

        df = store.read_daily(date(2026, 11, 23))
        self.assertEqual(set(df["source"]), {"prices"})
        self.assertEqual(len(df), 55)
        s01 = df[df["symbol"] == "S01"].iloc[0]
        self.assertEqual((s01["name"], s01["market"], s01["size"]), ("S01 Inc", "us", "large"))
        self.assertAlmostEqual(s01["prev_close"], 11.0 * 1.01)
        self.assertAlmostEqual(s01["change_pct"], (1.02 / 1.01 - 1) * 100)
        self.assertFalse(pd.isna(s01["rank_gain"]))
        self.assertTrue(pd.isna(s01["rank_loss"]))
        # 11-27 is ranked against 11-25, the previous row (11-26 has no US row).
        s05 = store.read_daily(date(2026, 11, 27)).set_index("symbol").loc["S05"]
        self.assertAlmostEqual(s05["change_pct"], (1.04 / 1.03 - 1) * 100)
        self.assertEqual(store.read_daily(date(2026, 11, 26)), None)

    def test_backfill_overwrites_when_only_missing_false(self):
        self._write_prices()
        store.write_daily_market(date(2026, 11, 24), "us", [], source="quotes")
        result = jobs.backfill(date(2026, 11, 24), date(2026, 11, 24), only_missing=False)
        self.assertEqual(result["written"], [date(2026, 11, 24)])
        self.assertEqual(set(store.read_daily(date(2026, 11, 24))["source"]), {"prices"})

    def test_backfill_skips_day_with_under_50(self):
        self.universe = {s: UNIVERSE[s] for s in US_SYMBOLS[:3]}
        self._write_prices(US_SYMBOLS[:3])
        result = jobs.backfill(date(2026, 11, 23), date(2026, 11, 23))
        self.assertEqual(result["written"], [])
        self.assertIn(date(2026, 11, 23), result["skipped"])
        self.assertIn("only 3 symbols, need 50", "; ".join(result["skipped"][date(2026, 11, 23)]))
        self.assertEqual(store.read_daily(date(2026, 11, 23)), None)

    def test_backfill_uses_adjusted_close(self):
        self._write_prices()
        # 2:1 split on 11-24: the raw-looking columns halve, the split-adjusted close does not.
        closes = [100.0, 101.0, 102.0, 103.0, 104.0, 105.0]
        raw = [200.0, 202.0, 204.0, 103.0, 104.0, 105.0]
        returns = [0.0, 0.01, 0.01, -0.495, 0.01, 0.01]
        self.fs.files[_price_key("S00")] = _price_parquet(closes, raw=raw, returns=returns)

        jobs.backfill(date(2026, 11, 24), date(2026, 11, 24))

        row = store.read_daily(date(2026, 11, 24)).set_index("symbol").loc["S00"]
        self.assertAlmostEqual(row["change_pct"], (103.0 / 102.0 - 1) * 100)
        self.assertAlmostEqual(row["close"], 103.0)

    def test_backfill_floor_and_missing_files(self):
        self._write_prices()
        self.universe["GONE"] = {"name": "Gone", "market": "us", "size": "small"}
        self.fs.files[_price_key("S54")] = _price_parquet([1.0, 1.5, 1.9, 1.2, 1.1, 1.3])
        self.fs.files[_price_key("S53")] = _price_parquet([10.0] * 6, volume=0.0)
        result = jobs.backfill(date(2026, 11, 23), date(2026, 11, 23))
        self.assertEqual(result["missing_files"], 1)
        symbols = set(store.read_daily(date(2026, 11, 23))["symbol"])
        self.assertNotIn("S54", symbols)
        self.assertNotIn("S53", symbols)
        self.assertEqual(len(symbols), 53)

    def test_backfill_across_chunk_boundary_keeps_prev_close(self):
        self._write_prices()
        self.universe["GONE"] = {"name": "Gone", "market": "us", "size": "small"}
        with mock.patch.object(jobs, "BACKFILL_CHUNK_DAYS", 2):  # chunks: [11-23, 11-24], [11-25, 11-27]
            result = jobs.backfill(date(2026, 11, 23), date(2026, 11, 27))
        self.assertEqual(result["written"], [date(2026, 11, 23), date(2026, 11, 24), date(2026, 11, 25),
                                             date(2026, 11, 27)])
        self.assertEqual(result["missing_files"], 1)  # counted once, not once per chunk
        s07 = store.read_daily(date(2026, 11, 25)).set_index("symbol").loc["S07"]
        self.assertAlmostEqual(s07["prev_close"], 17.0 * 0.99)  # 11-24's close, from the previous chunk
        self.assertAlmostEqual(s07["change_pct"], (1.03 / 0.99 - 1) * 100)

    def test_weekly_fills_last_30_trading_days_then_rebuilds(self):
        with mock.patch.object(jobs, "_backfill_market", return_value=([], {}, 0)) as fill, \
                mock.patch.object(jobs, "rebuild_by_stock", return_value=date(2026, 11, 27)) as rebuild:
            result = jobs.weekly(date(2026, 11, 29))
        windows = {c.args[0]: (c.args[1], c.args[2], c.kwargs["only_missing"]) for c in fill.call_args_list}
        # 30 US trading days back from Fri 11-27 (Thanksgiving skipped) start on 10-16.
        self.assertEqual(windows["us"], (date(2026, 10, 16), date(2026, 11, 28), True))
        # TSX was open on 11-26, so its 30 days start later, on 10-19.
        self.assertEqual(windows["tsx"], (date(2026, 10, 19), date(2026, 11, 28), True))
        rebuild.assert_called_once_with(date(2026, 11, 29))
        self.assertEqual(result["built_through"], "2026-11-27")
        self.assertEqual(result["written"], [])


@override_settings(CACHES=LOCMEM_CACHE)
class RebuildTests(SimpleTestCase):
    def setUp(self):
        self.fs = FakeFS()
        p = mock.patch.object(store, "data_getter", SimpleNamespace(fs=self.fs))
        p.start()
        self.addCleanup(p.stop)

    def _day(self, day, symbol="AAPL"):
        store.write_daily_market(day, "us", [{"symbol": symbol, "name": symbol, "market": "us", "size": "large",
                                              "close": 10.0, "prev_close": 9.0, "change_pct": 1.0, "volume": 1.0,
                                              "rank_gain": 1, "rank_loss": None}], source="prices")

    def test_rebuild_keeps_379_days(self):
        today = date(2026, 11, 29)
        for day in (today - timedelta(days=400), today - timedelta(days=380), today - timedelta(days=379),
                    date(2026, 11, 27)):
            self._day(day)
        self.assertEqual(jobs.rebuild_by_stock(today), date(2026, 11, 27))
        dates = sorted(store.read_by_stock("AAPL")["date"])
        self.assertEqual(dates, [(today - timedelta(days=379)).isoformat(), "2026-11-27"])
        self.assertEqual(store.built_through(), date(2026, 11, 27))


@override_settings(CACHES=LOCMEM_CACHE)
class CloseCommandTests(SimpleTestCase):
    def _run(self, now, market="us"):
        with mock.patch.object(movers_command.timezone, "now", return_value=now), \
                mock.patch.object(movers_command, "close_market", return_value="closed-written") as close:
            call_command("movers", "close", "--market", market, stdout=io.StringIO())
        return close

    def test_close_command_refuses_next_morning(self):
        with self.assertRaisesMessage(CommandError, "after"):
            self._run(datetime(2026, 12, 1, 10, 0, tzinfo=ET))

    def test_close_command_refuses_before_close_delay(self):
        with self.assertRaises(CommandError):
            self._run(datetime(2026, 11, 30, 16, 15, tzinfo=ET))

    def test_close_command_runs_same_evening(self):
        close = self._run(datetime(2026, 11, 30, 21, 0, tzinfo=ET))
        close.assert_called_once_with("us", date(2026, 11, 30), datetime(2026, 11, 30, 21, 0, tzinfo=ET))

    def test_close_command_runs_overnight_before_next_open(self):
        close = self._run(datetime(2026, 12, 1, 8, 0, tzinfo=ET))
        self.assertEqual(close.call_args.args[1], date(2026, 11, 30))

    def test_close_command_held_back_is_an_error(self):
        now = datetime(2026, 11, 30, 21, 0, tzinfo=ET)
        with mock.patch.object(movers_command.timezone, "now", return_value=now), \
                mock.patch.object(movers_command, "close_market", return_value="closed-skipped:coverage 50%"), \
                self.assertRaisesMessage(CommandError, "coverage 50%"):
            call_command("movers", "close", "--market", "us", stdout=io.StringIO())


class BackfillCommandTests(SimpleTestCase):
    def test_backfill_command_window(self):
        now = datetime(2026, 11, 30, 9, 0, tzinfo=ET)
        result = {"written": [date(2026, 11, 27)], "skipped": {date(2026, 11, 26): ["us: only 0 symbols, need 50"]},
                  "missing_files": 2}
        out = io.StringIO()
        with mock.patch.object(movers_command.timezone, "now", return_value=now), \
                mock.patch.object(movers_command, "backfill", return_value=result) as fill, \
                mock.patch.object(movers_command, "rebuild_by_stock", return_value=date(2026, 11, 27)) as rebuild:
            call_command("movers", "backfill", "--years", "5", stdout=out)
        fill.assert_called_once_with(date(2021, 11, 29), date(2026, 11, 29), only_missing=True)
        self.assertIn("1 days written, 1 skipped, 2 price files missing", out.getvalue())
        rebuild.assert_called_once_with(date(2026, 11, 30))
        self.assertIn("by-stock files rebuilt through 2026-11-27", out.getvalue())

    def test_backfill_command_says_when_nothing_to_rebuild(self):
        result = {"written": [], "skipped": {}, "missing_files": 0}
        out = io.StringIO()
        with mock.patch.object(movers_command, "backfill", return_value=result), \
                mock.patch.object(movers_command, "rebuild_by_stock", return_value=None):
            call_command("movers", "backfill", stdout=out)
        self.assertIn("no daily files in the past year; by-stock files not rebuilt", out.getvalue())

    def test_rebuild_command(self):
        with mock.patch.object(movers_command, "rebuild_by_stock", return_value=None):
            with self.assertRaises(CommandError):
                call_command("movers", "rebuild", stdout=io.StringIO())
