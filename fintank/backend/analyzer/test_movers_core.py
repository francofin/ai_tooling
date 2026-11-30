from datetime import date, datetime
from zoneinfo import ZoneInfo
from django.test import SimpleTestCase
from analyzer.analyzer_utils import movers_core as mc

ET = ZoneInfo("America/New_York")
SESSION = date(2026, 11, 27)
TS = int(datetime(2026, 11, 27, 12, 0, tzinfo=ET).timestamp())
TS_PREV = int(datetime(2026, 11, 25, 12, 0, tzinfo=ET).timestamp())
MEMBER = {"name": "Acme", "market": "us", "size": "large"}


def quote(**kw):
    q = {"price": 10.0, "previousClose": 9.0, "changePercentage": 11.1, "volume": 1000, "timestamp": TS}
    q.update(kw)
    return q


def row(symbol, pct, size="large", market="us"):
    return {"symbol": symbol, "name": symbol, "market": market, "size": size,
            "close": 10.0, "prev_close": 9.0, "change_pct": pct, "volume": 1}


class UniverseTests(SimpleTestCase):
    def test_large_wins_when_in_both_lists(self):
        u = mc.build_universe({
            "tsx": [{"asset": "RY.TO", "name": "Royal"}],
            "tsx_small_cap": [{"asset": "RY.TO", "name": "Royal"}, {"asset": "XYZ.TO", "name": "Xyz"}],
        })
        self.assertEqual(u["RY.TO"]["size"], "large")
        self.assertEqual(u["XYZ.TO"]["size"], "small")
        self.assertEqual(u["XYZ.TO"]["market"], "tsx")


class FilterTests(SimpleTestCase):
    def test_filter_drops_under_two_dollars_zero_volume_stale_and_missing(self):
        sym = {"symbol": "A"}
        def f(**kw):
            return mc.quote_to_row({**sym, **quote(**kw)}, MEMBER, SESSION, ET)
        self.assertIsNone(f(price=1.99))
        self.assertIsNone(f(volume=0))
        self.assertIsNone(f(timestamp=TS_PREV))
        self.assertIsNone(f(price=None))
        r = f(price=2.00, volume=1)
        self.assertEqual(r["symbol"], "A")
        self.assertEqual(r["close"], 2.0)
        self.assertEqual(r["prev_close"], 9.0)
        self.assertEqual(r["name"], "Acme")

    def test_nan_and_non_numeric_fields_are_dropped(self):
        def f(**kw):
            return mc.quote_to_row({"symbol": "A", **quote(**kw)}, MEMBER, SESSION, ET)
        self.assertIsNone(f(changePercentage=float("nan")))
        self.assertIsNone(f(price=float("inf")))
        self.assertIsNone(f(volume="lots"))
        self.assertIsNone(f(timestamp="yesterday"))
        self.assertIsNone(f(timestamp=float("nan")))
        r = f(price="10.5", changePercentage="2.5", volume="100")
        self.assertEqual((r["close"], r["change_pct"], r["volume"]), (10.5, 2.5, 100.0))

    def test_big_moves_are_kept(self):
        r = mc.quote_to_row({"symbol": "A", **quote(changePercentage=240.0)}, MEMBER, SESSION, ET)
        self.assertEqual(r["change_pct"], 240.0)


class RankingTests(SimpleTestCase):
    def test_selloff_gainers_list_is_short_and_positive_only(self):
        rows = [row(f"U{i}", 1.0 + i) for i in range(3)] + [row(f"D{i}", -1.0 - i) for i in range(30)]
        out = mc.top_lists(rows, 10)
        g, l = out["large"]["gainers"], out["large"]["losers"]
        self.assertEqual(len(g), 3)
        self.assertTrue(all(r["change_pct"] > 0 for r in g))
        self.assertEqual(len(l), 10)
        self.assertEqual([r["change_pct"] for r in l], sorted(r["change_pct"] for r in l))
        self.assertEqual(out["small"], {"gainers": [], "losers": []})

    def test_rank_is_per_size(self):
        rows = mc.rank([row("L1", 5.0), row("L2", 3.0), row("S1", 4.0, "small"), row("S2", -2.0, "small")])
        by = {r["symbol"]: r for r in rows}
        self.assertEqual(by["L1"]["rank_gain"], 1)
        self.assertEqual(by["L2"]["rank_gain"], 2)
        self.assertEqual(by["S1"]["rank_gain"], 1)
        self.assertEqual(by["S2"]["rank_loss"], 1)
        self.assertIsNone(by["S2"]["rank_gain"])
        self.assertIsNone(by["L1"]["rank_loss"])


class CheckTests(SimpleTestCase):
    def test_check_close(self):
        rows = [row(f"A{i}", 1.0) for i in range(89)]
        self.assertTrue(any("coverage" in r for r in mc.check_close(rows, 89, 100)))
        two = [row(f"A{i}", 1.0) for i in range(98)] + [row("X", 60.0), row("Y", 60.0)]
        self.assertTrue(any("extreme" in r for r in mc.check_close(two, 100, 100)))
        one = [row(f"A{i}", 1.0) for i in range(99)] + [row("X", 60.0)]
        self.assertEqual(mc.check_close(one, 100, 100), [])

    def test_coverage_counts_priced_members_not_rows_past_the_floor(self):
        # 60 rows above the floor, 35 more priced under C$2: 95 of 100 priced.
        rows = [row(f"A{i}", 1.0) for i in range(60)]
        self.assertEqual(mc.check_close(rows, 95, 100), [])
        self.assertTrue(any("coverage" in r for r in mc.check_close(rows, 60, 100)))

    def test_is_priced(self):
        self.assertTrue(mc.is_priced(quote(price=1.2, volume=0), SESSION, ET))
        self.assertTrue(mc.is_priced(quote(price="0.5"), SESSION, ET))
        self.assertFalse(mc.is_priced(quote(timestamp=TS_PREV), SESSION, ET))
        self.assertFalse(mc.is_priced(quote(price=None), SESSION, ET))
        self.assertFalse(mc.is_priced(quote(price=0), SESSION, ET))
        self.assertFalse(mc.is_priced(quote(price=float("nan")), SESSION, ET))
        self.assertFalse(mc.is_priced(quote(timestamp="later"), SESSION, ET))

    def test_check_backfill_needs_50(self):
        self.assertEqual(len(mc.check_backfill([row(f"A{i}", 1.0) for i in range(49)])), 1)
        self.assertEqual(mc.check_backfill([row(f"A{i}", 1.0) for i in range(50)]), [])


class BiggestDaysTests(SimpleTestCase):
    def test_biggest_days_new_listing(self):
        days = [{"date": f"2026-11-0{i}", "change_pct": p, "close": 10.0}
                for i, p in enumerate([5, 3, -2, 1, -4, 2], start=1)]
        out = mc.biggest_days(days)
        self.assertEqual(len(out["best"]), 4)
        self.assertEqual(len(out["worst"]), 2)
        self.assertEqual(out["best"][0]["change_pct"], 5)
        self.assertEqual(out["worst"][0]["change_pct"], -4)
