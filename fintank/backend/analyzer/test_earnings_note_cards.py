"""GET /api/earnings-notes/: one card per company with a live earnings note."""
import io
import json
from unittest import mock

import pandas as pd
from django.core.cache import cache
from django.test import SimpleTestCase, override_settings
from rest_framework.test import APIClient

from analyzer.analyzer_utils import earnings_hub as eh

LOCMEM_CACHE = {
    'default': {
        'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
        'LOCATION': 'earnings-note-cards-tests',
    }
}

CARDS = "/api/earnings-notes/"
TSX = [{"asset": "RY.TO", "name": "Royal Bank of Canada"}]
SP = [{"asset": "AAPL", "name": "Apple Inc."}, {"asset": "MSFT", "name": "Microsoft Corporation"}]
PROFILES = pd.DataFrame([
    {"symbol": "AAPL", "sector": "Technology", "image": "https://img/AAPL.png"},
    {"symbol": "RY.TO", "sector": "Financial Services", "image": None},
    {"symbol": "MSFT", "sector": float("nan"), "image": float("nan")},
])


def _entry(q, report_date="2026-11-19", lean="neutral", headline="h", withdrawn=False):
    fy, fq = q.split("-Q")
    return {"quarter": q, "fiscal_year": int(fy), "fiscal_quarter": int(fq),
            "report_date": report_date, "lean": lean, "headline": headline,
            "key_points": ["k"], "withdrawn": withdrawn}


def _index(symbol, *entries):
    return {"symbol": symbol, "quarters": list(entries)}


class FakeS3:
    """Stands in for data_getter: constituents, long profiles and S3 key -> JSON."""

    def __init__(self, objects, broken=()):
        self.objects = objects
        self.broken = set(broken)
        self.opened = []
        self.fs = mock.Mock()
        self.fs.open.side_effect = self._open

    def get_index_constituents(self, index):
        return {"tsx": TSX, "sp500": SP}[index]

    def load_long_profiles(self):
        return PROFILES.copy()

    def _open(self, path):
        key = path.removeprefix("s3://thetradingfloor/")
        self.opened.append(key)
        if key in self.broken:
            raise OSError("boom")
        if key not in self.objects:
            raise FileNotFoundError(path)
        return io.BytesIO(json.dumps(self.objects[key]).encode())


def _objects(latest, **indexes):
    out = {"earnings_notes/latest.json": latest}
    for symbol, index in indexes.items():
        out[f"earnings_notes/{symbol.replace('_', '.')}/index.json"] = index
    return out


@override_settings(CACHES=LOCMEM_CACHE)
class NoteCardsTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.client = APIClient()

    def use(self, s3):
        p = mock.patch.object(eh, "data_getter", s3)
        p.start()
        self.addCleanup(p.stop)
        self.s3 = s3
        return s3

    def get(self):
        r = self.client.get(CARDS)
        return r

    def test_one_card_per_company_newest_live_quarter(self):
        self.use(FakeS3(_objects(
            {"AAPL": "2026-Q4", "RY.TO": "2026-Q3"},
            AAPL=_index("AAPL", _entry("2026-Q3", "2026-08-01"),
                        _entry("2026-Q4", "2026-11-02", "bullish", "Record quarter")),
            RY_TO=_index("RY.TO", _entry("2026-Q3", "2026-08-27")),
        )))
        r = self.get()
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(body["count"], 2)
        aapl = next(c for c in body["companies"] if c["symbol"] == "AAPL")
        self.assertEqual((aapl["quarter"], aapl["report_date"], aapl["lean"], aapl["headline"]),
                         ("2026-Q4", "2026-11-02", "bullish", "Record quarter"))

    def test_withdrawn_newest_falls_back_and_all_withdrawn_skipped(self):
        self.use(FakeS3(_objects(
            {"AAPL": "2026-Q3", "MSFT": "2026-Q3"},
            AAPL=_index("AAPL", _entry("2026-Q3", "2026-08-01"),
                        _entry("2026-Q4", "2026-11-02", withdrawn=True)),
            MSFT=_index("MSFT", _entry("2026-Q3", withdrawn=True)),
        )))
        companies = self.get().json()["companies"]
        self.assertEqual([(c["symbol"], c["quarter"]) for c in companies], [("AAPL", "2026-Q3")])

    def test_missing_or_unreadable_index_skips_company(self):
        objects = _objects({"AAPL": "2026-Q4", "MSFT": "2026-Q3", "RY.TO": "2026-Q3"},
                           AAPL=_index("AAPL", _entry("2026-Q4")),
                           RY_TO=_index("RY.TO", _entry("2026-Q3")))
        self.use(FakeS3(objects, broken={"earnings_notes/RY.TO/index.json"}))
        r = self.get()
        self.assertEqual(r.status_code, 200)
        self.assertEqual([c["symbol"] for c in r.json()["companies"]], ["AAPL"])

    def test_name_region_sector_logo(self):
        self.use(FakeS3(_objects(
            {"AAPL": "2026-Q4", "RY.TO": "2026-Q3", "MSFT": "2026-Q3", "XYZ.TO": "2026-Q3", "FOO": "2026-Q3"},
            AAPL=_index("AAPL", _entry("2026-Q4")), RY_TO=_index("RY.TO", _entry("2026-Q3")),
            MSFT=_index("MSFT", _entry("2026-Q3")), XYZ_TO=_index("XYZ.TO", _entry("2026-Q3")),
            FOO=_index("FOO", _entry("2026-Q3")),
        )))
        by = {c["symbol"]: c for c in self.get().json()["companies"]}
        self.assertEqual((by["RY.TO"]["name"], by["RY.TO"]["region"], by["RY.TO"]["sector"]),
                         ("Royal Bank of Canada", "ca", "Financial Services"))
        self.assertEqual((by["AAPL"]["region"], by["AAPL"]["logo"]), ("us", "https://img/AAPL.png"))
        self.assertEqual((by["XYZ.TO"]["name"], by["XYZ.TO"]["region"]), ("XYZ.TO", "ca"))
        self.assertEqual((by["FOO"]["name"], by["FOO"]["region"], by["FOO"]["sector"]), ("FOO", "us", None))
        self.assertIsNone(by["MSFT"]["sector"])
        self.assertEqual(by["MSFT"]["logo"], "https://images.financialmodelingprep.com/symbol/MSFT.png")
        self.assertEqual(by["RY.TO"]["logo"], "https://images.financialmodelingprep.com/symbol/RY.TO.png")

    def test_sorted_newest_report_first_then_symbol(self):
        self.use(FakeS3(_objects(
            {"AAPL": "2026-Q3", "MSFT": "2026-Q3", "RY.TO": "2026-Q3"},
            AAPL=_index("AAPL", _entry("2026-Q3", "2026-08-01")),
            MSFT=_index("MSFT", _entry("2026-Q3", "2026-09-01")),
            RY_TO=_index("RY.TO", _entry("2026-Q3", "2026-08-01")),
        )))
        self.assertEqual([c["symbol"] for c in self.get().json()["companies"]], ["MSFT", "AAPL", "RY.TO"])

    def test_card_cache_reused_until_quarter_changes(self):
        objects = _objects({"AAPL": "2026-Q3", "MSFT": "2026-Q3"},
                           AAPL=_index("AAPL", _entry("2026-Q3")),
                           MSFT=_index("MSFT", _entry("2026-Q3")))
        s3 = self.use(FakeS3(objects))
        self.get()
        cache.delete("home:earnings:cards:v1")
        s3.opened.clear()
        self.get()
        self.assertEqual(s3.opened, ["earnings_notes/latest.json"])

        objects["earnings_notes/latest.json"] = {"AAPL": "2026-Q4", "MSFT": "2026-Q3"}
        objects["earnings_notes/AAPL/index.json"] = _index("AAPL", _entry("2026-Q3"), _entry("2026-Q4", "2026-11-02"))
        cache.delete("home:earnings:cards:v1")
        s3.opened.clear()
        companies = self.get().json()["companies"]
        self.assertEqual(sorted(s3.opened), ["earnings_notes/AAPL/index.json", "earnings_notes/latest.json"])
        self.assertEqual(next(c for c in companies if c["symbol"] == "AAPL")["quarter"], "2026-Q4")

    def test_list_cached_for_an_hour(self):
        s3 = self.use(FakeS3(_objects({"AAPL": "2026-Q3"}, AAPL=_index("AAPL", _entry("2026-Q3")))))
        # Module-level stand-in: django's `cache` proxy is per thread, and cards are built in a pool.
        with mock.patch.object(eh, "cache", mock.Mock(wraps=cache)) as spy:
            self.get()
        ttls = {c.args[0]: c.kwargs.get("timeout") for c in spy.set.call_args_list}
        self.assertEqual(ttls["home:earnings:cards:v1"], 3600)
        # Spread over one to two days so the 640 cards never all expire together.
        self.assertTrue(86400 <= ttls["home:earnings:card:AAPL:2026-Q3:v1"] <= 172800)
        s3.opened.clear()
        self.get()
        self.assertEqual(s3.opened, [])

    def test_latest_read_failure_is_502_and_missing_latest_is_empty(self):
        self.use(FakeS3({}, broken={"earnings_notes/latest.json"}))
        self.assertEqual(self.get().status_code, 502)
        cache.clear()
        self.use(FakeS3({}))
        r = self.get()
        self.assertEqual((r.status_code, r.json()["count"], r.json()["companies"]), (200, 0, []))

    def test_symbol_routes_still_work(self):
        self.use(FakeS3(_objects({"AAPL": "2026-Q3"}, AAPL=_index("AAPL", _entry("2026-Q3")))))
        with mock.patch.object(eh, "get_note_index", return_value={"symbol": "AAPL"}) as getter:
            r = self.client.get("/api/earnings-notes/AAPL/")
        self.assertEqual(r.status_code, 200)
        getter.assert_called_once_with("AAPL")

    def test_card_expiries_are_spread(self):
        latest = {f"S{i}": "2026-Q3" for i in range(40)}
        objects = {"earnings_notes/latest.json": latest}
        for symbol in latest:
            objects[f"earnings_notes/{symbol}/index.json"] = _index(symbol, _entry("2026-Q3"))
        self.use(FakeS3(objects))
        with mock.patch.object(eh, "cache", mock.Mock(wraps=cache)) as spy:
            self.get()
        ttls = {c.kwargs["timeout"] for c in spy.set.call_args_list if c.args[0].startswith("home:earnings:card:")}
        self.assertGreater(len(ttls), 10)
