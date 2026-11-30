from datetime import date, timedelta
from unittest import mock

import pandas as pd
from django.core.cache import cache
from django.test import SimpleTestCase, override_settings
from rest_framework.test import APIClient

from analyzer.analyzer_utils import movers_store as store
from analyzer.analyzer_utils.movers_core import rank

LOCMEM_CACHE = {'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
                            'LOCATION': 'movers-view-tests'}}
TODAY = date(2026, 11, 30)
FRI, THU = date(2026, 11, 27), date(2026, 11, 25)  # 11-26 is a US holiday (Thanksgiving)
UNIVERSE = {"AAA": {"name": "Aaa", "market": "us", "size": "large"},
            "BBB": {"name": "Bbb", "market": "us", "size": "small"},
            "NEW": {"name": "New Co", "market": "us", "size": "small"},
            "RY.TO": {"name": "RBC", "market": "tsx", "size": "large"}}


def _row(symbol, pct, market="us", size="large"):
    return {"symbol": symbol, "name": symbol, "market": market, "size": size, "close": 10.0 + pct,
            "prev_close": 10.0, "change_pct": pct, "volume": 1000.0}


def _daily(day, rows, source="close"):
    df = pd.DataFrame(rank(rows)).assign(date=day.isoformat(), source=source)
    return df.reindex(columns=store.DAILY_COLUMNS)


class FakeStore:
    def __init__(self, daily=None, by_stock=None, built=None, live=None):
        self.daily, self.by_stock, self.built, self.live = daily or {}, by_stock, built, live or {}

    def patches(self):
        return [mock.patch.object(store, "read_daily", lambda d: self.daily.get(d)),
                mock.patch.object(store, "daily_dates", lambda: sorted(self.daily)),
                mock.patch.object(store, "built_through", lambda: self.built),
                mock.patch.object(store, "get_live", lambda m: self.live.get(m)),
                mock.patch.object(store, "read_by_stock", self._by_stock),
                mock.patch("analyzer.analyzer_utils.movers_jobs.load_universe", lambda d: UNIVERSE),
                mock.patch("analyzer.views._today", lambda: TODAY)]

    def _by_stock(self, symbol):
        df = self.by_stock if self.by_stock is not None else pd.DataFrame(columns=store.DAILY_COLUMNS)
        return df[df["symbol"] == symbol].reset_index(drop=True)


@override_settings(CACHES=LOCMEM_CACHE)
class MoversViewTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.addCleanup(mock.patch.stopall)

    def use(self, **kw):
        fake = FakeStore(**kw)
        for p in fake.patches():
            p.start()
        return fake

    def live_payload(self, session=TODAY):
        return {"market": "us", "session_date": session.isoformat(), "as_of": "2026-11-30T15:00:00+00:00",
                "is_open": True, "lists": {"large": {"gainers": [_row("AAA", 3.0)], "losers": []},
                                           "small": {"gainers": [], "losers": []}}}

    def test_today_returns_live_payload(self):
        live = self.live_payload()
        self.use(live={"us": live})
        r = self.client.get("/api/movers/today/?market=us")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json(), live)

    def test_today_falls_back_to_latest_file_closed(self):
        self.use(daily={FRI: _daily(FRI, [_row("AAA", 2.0), _row("BBB", -1.0, size="small")])})
        body = self.client.get("/api/movers/today/?market=us").json()
        self.assertFalse(body["is_open"])
        self.assertEqual(body["session_date"], "2026-11-27")
        self.assertEqual(body["lists"]["large"]["gainers"][0]["symbol"], "AAA")
        self.assertEqual(body["lists"]["small"]["losers"][0]["symbol"], "BBB")

    def test_today_503_when_nothing(self):
        self.use()
        r = self.client.get("/api/movers/today/?market=us")
        self.assertEqual(r.status_code, 503)
        self.assertEqual(r.json(), {"detail": "Movers are temporarily unavailable."})

    def test_today_slices_to_ten(self):
        live = self.live_payload()
        live["lists"]["large"]["gainers"] = [_row(f"S{i}", 30.0 - i) for i in range(20)]
        self.use(live={"us": live})
        body = self.client.get("/api/movers/today/?market=us").json()
        self.assertEqual(len(body["lists"]["large"]["gainers"]), 10)
        self.assertEqual(body["lists"]["large"]["gainers"][0]["symbol"], "S0")

    def test_today_file_fallback_slices_to_ten(self):
        self.use(daily={FRI: _daily(FRI, [_row(f"S{i}", 1.0 + i) for i in range(15)])})
        body = self.client.get("/api/movers/today/?market=us").json()
        self.assertEqual(len(body["lists"]["large"]["gainers"]), 10)

    def test_day_from_live_serves_twenty(self):
        live = self.live_payload()
        live["lists"]["large"]["gainers"] = [_row(f"S{i}", 30.0 - i) for i in range(20)]
        self.use(live={"us": live})
        body = self.client.get("/api/movers/day/?market=us").json()
        self.assertEqual(len(body["lists"]["large"]["gainers"]), 20)

    def test_cached_past_day_reads_no_parquet(self):
        fake = self.use(daily={THU: _daily(THU, [_row("AAA", 1.0)]), FRI: _daily(FRI, [_row("AAA", 2.0)])})
        url = "/api/movers/day/?market=us&date=2026-11-25"
        first = self.client.get(url).json()
        reads = mock.Mock(side_effect=AssertionError("read_daily on cache hit"))
        with mock.patch.object(store, "read_daily", reads):
            self.assertEqual(self.client.get(url).json(), first)

    def test_day_shape_and_neighbours(self):
        self.use(daily={THU: _daily(THU, [_row("AAA", 1.0)]), FRI: _daily(FRI, [_row("AAA", 2.0)])})
        body = self.client.get("/api/movers/day/?market=us&date=2026-11-25").json()
        self.assertEqual(set(body), {"market", "date", "source", "is_open", "as_of", "prev", "next", "lists"})
        self.assertEqual((body["prev"], body["next"], body["source"]), ("2026-11-24", "2026-11-27", "close"))
        self.assertEqual((body["is_open"], body["as_of"]), (False, None))
        item = body["lists"]["large"]["gainers"][0]
        self.assertIsNone(item["rank_loss"])
        self.assertEqual(item["rank_gain"], 1)

    def test_day_without_date_is_latest_and_next_null(self):
        self.use(daily={THU: _daily(THU, [_row("AAA", 1.0)]), FRI: _daily(FRI, [_row("AAA", 2.0)])})
        body = self.client.get("/api/movers/day/?market=us").json()
        self.assertEqual(body["date"], "2026-11-27")
        self.assertIsNone(body["next"])

    def test_day_today_before_file_uses_live(self):
        self.use(daily={FRI: _daily(FRI, [_row("AAA", 2.0)])}, live={"us": self.live_payload()})
        body = self.client.get("/api/movers/day/?market=us").json()
        self.assertEqual((body["date"], body["source"]), ("2026-11-30", "live"))
        self.assertEqual((body["is_open"], body["as_of"]), (True, "2026-11-30T15:00:00+00:00"))
        self.assertEqual(body["prev"], "2026-11-27")
        self.assertEqual(self.client.get("/api/movers/day/?market=us&date=2026-11-30").json()["source"], "live")

    def test_day_nan_becomes_null(self):
        row = _row("AAA", 2.0)
        row["prev_close"] = float("nan")
        self.use(daily={FRI: _daily(FRI, [row])})
        item = self.client.get("/api/movers/day/?market=us&date=2026-11-27").json()["lists"]["large"]["gainers"][0]
        self.assertIsNone(item["prev_close"])

    def test_day_validation(self):
        self.use(daily={FRI: _daily(FRI, [_row("AAA", 2.0)])})
        for q in ("market=uk", "market=us&date=2026-02-30", "market=us&date=2026-12-25", "market=us&date=20261127"):
            self.assertEqual(self.client.get(f"/api/movers/day/?{q}").status_code, 400, q)
        self.assertEqual(self.client.get("/api/movers/today/?market=uk").status_code, 400)

    def test_day_404_for_holiday(self):
        self.use(daily={FRI: _daily(FRI, [_row("AAA", 2.0)])})
        r = self.client.get("/api/movers/day/?market=us&date=2026-11-26")
        self.assertEqual(r.status_code, 404)
        self.assertEqual(r.json(), {"detail": "No data for this day."})

    def test_day_404_when_file_lacks_market(self):
        self.use(daily={FRI: _daily(FRI, [_row("AAA", 2.0)])})
        self.assertEqual(self.client.get("/api/movers/day/?market=tsx&date=2026-11-27").status_code, 404)

    def test_stock_shape_merges_by_stock_and_new_days(self):
        hist = pd.concat([_daily(date(2026, 11, 20), [_row("AAA", 5.0)]),
                          _daily(date(2026, 11, 23), [_row("AAA", -4.0)]),
                          _daily(date(2024, 1, 3), [_row("AAA", 90.0)])])
        self.use(by_stock=hist, built=date(2026, 11, 23),
                 daily={FRI: _daily(FRI, [_row("AAA", 7.0)]), date(2026, 11, 23): _daily(date(2026, 11, 23), [_row("AAA", -4.0)])})
        body = self.client.get("/api/movers/stock/AAA/").json()
        self.assertEqual((body["symbol"], body["market"], body["through"]), ("AAA", "us", "2026-11-27"))
        self.assertEqual([b["change_pct"] for b in body["best"]], [7.0, 5.0])
        self.assertEqual(body["best"][0], {"date": "2026-11-27", "change_pct": 7.0, "close": 17.0})
        self.assertEqual([w["change_pct"] for w in body["worst"]], [-4.0])

    def test_stock_without_built_marker_reads_only_the_last_ten_files(self):
        days = [date(2026, 11, 2) + timedelta(days=i) for i in range(28)]
        fake = self.use(daily={d: _daily(d, [_row("AAA", 1.0 + i)]) for i, d in enumerate(days)})
        reads = []
        real = fake.daily.get
        with mock.patch.object(store, "read_daily", lambda d: reads.append(d) or real(d)):
            body = self.client.get("/api/movers/stock/AAA/").json()
        self.assertEqual(reads, days[-10:])
        self.assertEqual(body["best"][0]["date"], days[-1].isoformat())
        self.assertEqual(len(body["best"]), 10)

    def test_stock_dedupes_a_day_in_both_by_stock_and_daily(self):
        # A rebuild in progress: 11-27 already in the by-stock file but built_through still says 11-23.
        hist = pd.concat([_daily(date(2026, 11, 23), [_row("AAA", -4.0)]), _daily(FRI, [_row("AAA", 7.0)])])
        self.use(by_stock=hist, built=date(2026, 11, 23), daily={FRI: _daily(FRI, [_row("AAA", 7.0)])})
        body = self.client.get("/api/movers/stock/AAA/").json()
        self.assertEqual([b["date"] for b in body["best"]], ["2026-11-27"])

    def test_today_fallback_looks_back_at_most_ten_files(self):
        days = [date(2026, 11, 2) + timedelta(days=i) for i in range(12)]
        daily = {d: _daily(d, [_row("RY.TO", 1.0, market="tsx")]) for d in days}
        daily[days[0]] = _daily(days[0], [_row("AAA", 1.0)])
        daily[days[1]] = _daily(days[1], [_row("AAA", 1.0)])
        fake = self.use(daily=daily)
        reads = []
        real = fake.daily.get
        with mock.patch.object(store, "read_daily", lambda d: reads.append(d) or real(d)):
            self.assertEqual(self.client.get("/api/movers/today/?market=us").status_code, 503)
            self.assertEqual(self.client.get("/api/movers/day/?market=us").status_code, 404)
        self.assertEqual(reads, list(reversed(days[-10:])) * 2)

    def test_stock_new_listing_short_lists(self):
        self.use(daily={FRI: _daily(FRI, [_row("NEW", 3.0, size="small")])})
        body = self.client.get("/api/movers/stock/NEW/").json()
        self.assertEqual(len(body["best"]), 1)
        self.assertEqual(body["worst"], [])

    def test_stock_404_non_member_and_400_bad_symbol(self):
        self.use()
        self.assertEqual(self.client.get("/api/movers/stock/ZZZZ/").status_code, 404)
        self.assertEqual(self.client.get("/api/movers/stock/AA$A/").status_code, 400)
        self.assertEqual(self.client.get("/api/movers/stock/" + "A" * 21 + "/").status_code, 400)

    def test_503_when_s3_raises(self):
        self.use()
        boom = mock.Mock(side_effect=store.MoversUnavailable("secret-bucket-detail"))
        with mock.patch.object(store, "daily_dates", boom):
            for url in ("/api/movers/today/", "/api/movers/day/", "/api/movers/stock/AAA/"):
                r = self.client.get(url)
                self.assertEqual(r.status_code, 503, url)
                self.assertEqual(r.json(), {"detail": "Movers are temporarily unavailable."})

    def test_no_fmp_calls(self):
        self.use(daily={FRI: _daily(FRI, [_row("AAA", 2.0)])}, live={"us": self.live_payload()})
        with mock.patch("utils.fmp_stable._get_list", side_effect=AssertionError("FMP called")) as fmp:
            for url in ("/api/movers/today/", "/api/movers/day/", "/api/movers/stock/AAA/"):
                self.assertEqual(self.client.get(url).status_code, 200, url)
            fmp.assert_not_called()
