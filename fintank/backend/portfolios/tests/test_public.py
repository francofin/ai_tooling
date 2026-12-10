import copy
import json
import tempfile
from pathlib import Path
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import SimpleTestCase, TestCase, override_settings
from rest_framework.test import APIClient

from portfolios import contract, store, tiers
from users.models import UserProfile
from portfolios.tests.test_store import LOCMEM, FakeFS, key

PID, VERSION = "small_cap", "abc123"
LIST = "/api/portfolios/"
DETAIL = f"/api/portfolios/{PID}/"
ENTRY = {"portfolio_id": PID, "name": "Small Cap", "version": VERSION,
         "build_id": "20261212-0930", "as_of": "2026-12-11", "inception_date": "2026-12-20"}

STATS = {seg: {"cagr": 0.1, "sharpe": 1.0, "max_drawdown": -0.2, "sortino": 2.0,
               "calendar_year_returns": {"2025": 0.1}} for seg in ("full", "test", "live")}


def rows(n):
    return [{"symbol": f"S{i}", "name": f"N{i}", "country": "US" if i % 2 else "CA",
             "sector": "Tech" if i % 3 else "Energy", "weight": round(0.01 + i / 1000, 4)}
            for i in range(n)]


def contribs(n):
    return [{"symbol": f"S{i}", "name": f"N{i}", "country": "US", "sector": "Tech",
             "contrib": (i - n / 2) / 100} for i in range(n)]


def decision_rows(n, tag):
    return [{"symbol": f"{tag}{i}", "name": "n", "country": "US", "sector": "Tech",
             "bought": "2025-01-01", "sold": None, "months": 3, "return": 0.1,
             "contrib": 0.01, "after_sale_6m": None, "segment": "backtest"} for i in range(n)]


def make_files():
    ccy_stats = {"CAD": copy.deepcopy(STATS), "USD": copy.deepcopy(STATS)}
    attr_ccy = {"country": {"US": 0.01}, "sector": {"Tech": 0.01},
                "holdings": contribs(12), "costs_and_cash": -0.001}
    return {
        "summary.json": {"portfolio_id": PID, "name": "Small Cap", "tagline": "Tag",
                         "as_of": "2026-12-11", "inception_date": "2026-12-20",
                         "stats": copy.deepcopy(ccy_stats),
                         "benchmark": {"name": "B", "stats": copy.deepcopy(ccy_stats)}},
        "performance.json": {"dates": ["2025-12-10", "2026-12-10", "2026-12-11"],
                             "segment": ["backtest", "backtest", "live"],
                             "CAD": {"portfolio": [1.0, 1.2, 1.0], "benchmark": [1, 1, 1]},
                             "USD": {"portfolio": [1.0, 1.0, 1.0], "benchmark": [1, 1, 1]}},
        "holdings.json": {"as_of": "2026-12-11", "rows": rows(15), "cash": {"CA": 0.02}},
        "holdings_history.json": {"rows": []},
        "trades.json": {"rows": [{"date": "2026-01-01"}]},
        "attribution.json": {"as_of": "x", "method": "m", "horizons": {
            "1Y": {"start": "s", "segment": "g", "portfolio_return": {"CAD": 0.5, "USD": 0.5},
                   "CAD": copy.deepcopy(attr_ccy), "USD": copy.deepcopy(attr_ccy)}}},
        "benchmarks.json": {"dates": [], "default": "SPY",
                            "series": {"SPY": {"name": "SPY"}}, "stats": {"SPY": {}}},
        "decisions.json": {"as_of": "x", "window_years": 3,
                           "best_buys": decision_rows(4, "B"), "good_sells": decision_rows(3, "G"),
                           "worst_buys": decision_rows(4, "W"), "early_sells": decision_rows(2, "E")},
    }


def live_objects(pid=PID, version=VERSION, entry=None):
    o = {key(contract.LIVE_INDEX_KEY): {"portfolios": [entry or {**ENTRY, "portfolio_id": pid,
                                                                 "version": version}]}}
    for name, payload in make_files().items():
        o[key(contract.live_prefix(pid, version), name)] = payload
    return o


class OneYearTests(SimpleTestCase):
    def perf(self, dates, seg, vals):
        return {"dates": dates, "segment": seg, "CAD": {"portfolio": vals}, "USD": {"portfolio": vals}}

    def test_chains_live_onto_last_backtest(self):
        p = self.perf(["2025-12-10", "2026-06-01", "2026-12-11"],
                      ["backtest", "backtest", "live"], [1.0, 1.2, 1.0])
        # live 1.0 -> chained 1.2; one year before 2026-12-11 is 2025-12-11 -> at or before: 2025-12-10 (1.0)
        self.assertAlmostEqual(tiers.one_year_return(p, "CAD"), 0.2)

    def test_none_under_a_year(self):
        p = self.perf(["2026-06-01", "2026-12-11"], ["backtest", "backtest"], [1.0, 1.1])
        self.assertIsNone(tiers.one_year_return(p, "CAD"))

    def test_none_on_missing_data(self):
        self.assertIsNone(tiers.one_year_return({}, "CAD"))


@override_settings(CACHES=LOCMEM)
class PublicTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.User = get_user_model()

    def fs(self, objs=None):
        self.fake = FakeFS(live_objects() if objs is None else objs)
        return mock.patch("portfolios.store.get_fs", return_value=self.fake)

    def user(self, name, **kw):
        return self.User.objects.create_user(
            username=name, email=f"{name}@example.com", password="pw",
            first_name="T", last_name="U", **kw)

    def test_list_empty_when_no_index(self):
        with self.fs({}):
            r = self.client.get(LIST)
        self.assertEqual((r.status_code, r.json()), (200, {"portfolios": []}))

    def test_list_503_on_s3_error(self):
        with mock.patch("portfolios.store.get_fs", side_effect=RuntimeError("boom")):
            self.assertEqual(self.client.get(LIST).status_code, 503)

    def test_list_headline(self):
        with self.fs():
            r = self.client.get(LIST)
        item = r.json()["portfolios"][0]
        self.assertEqual(item["tagline"], "Tag")
        cad = item["headline"]["CAD"]
        self.assertEqual((cad["cagr"], cad["benchmark_cagr"]), (0.1, 0.1))
        self.assertAlmostEqual(cad["one_year"], 0.2)
        self.assertAlmostEqual(item["headline"]["USD"]["one_year"], 0.0)

    @override_settings(DEBUG=False)
    def test_list_twice_with_warm_cache_same_body(self):
        with self.fs():
            first = self.client.get(LIST)
            second = self.client.get(LIST)
        self.assertEqual((first.status_code, second.status_code), (200, 200))
        self.assertEqual(first.json(), second.json())
        self.assertEqual(set(second.json()), {"portfolios"})

    @override_settings(DEBUG=False)
    def test_list_503_when_a_build_read_fails_and_nothing_cached(self):
        from portfolios import views
        with self.fs(), mock.patch("portfolios.store.live_build",
                                   side_effect=store.StoreUnavailable("x")):
            r = self.client.get(LIST)
        self.assertEqual(r.status_code, 503)
        self.assertIsNone(cache.get(views.LIST_CACHE_KEY))

    def test_unknown_pid_404(self):
        with self.fs():
            self.assertEqual(self.client.get("/api/portfolios/nope/").status_code, 404)

    def test_review_route_is_not_a_portfolio(self):
        with self.fs(live_objects(pid="review")):
            self.assertEqual(self.client.get("/api/portfolios/review/").status_code, 404)

    @override_settings(PORTFOLIOS_FREE_FOR_ALL=False)
    def test_free_cut_is_exact(self):
        with self.fs():
            body = self.client.get(DETAIL).json()
        self.assertEqual(body["tier"], "free")
        self.assertFalse(body["free_for_all"])
        f = body["files"]
        self.assertNotIn("trades.json", f)
        self.assertNotIn("holdings_history.json", f)
        self.assertEqual(len(f["holdings.json"]["rows"]), 10)
        self.assertEqual(f["holdings.json"]["rows"][0]["weight"], max(r["weight"] for r in rows(15)))
        self.assertAlmostEqual(sum(f["holdings.json"]["country_totals"].values()),
                               sum(r["weight"] for r in rows(15)))
        self.assertIn("sector_totals", f["holdings.json"])
        for ccy in ("CAD", "USD"):
            h = f["attribution.json"]["horizons"]["1Y"][ccy]["holdings"]
            self.assertEqual(len(h), 10)
            self.assertEqual(h[0]["contrib"], max(x["contrib"] for x in contribs(12)))
            self.assertEqual(h[-1]["contrib"], min(x["contrib"] for x in contribs(12)))
        d = f["decisions.json"]
        self.assertEqual((len(d["best_buys"]), len(d["good_sells"])), (1, 1))
        self.assertEqual((d["worst_buys"], d["early_sells"]), ([], []))
        self.assertIn("series", f["benchmarks.json"])
        self.assertNotIn("stats", f["benchmarks.json"])
        for stats in (f["summary.json"]["stats"], f["summary.json"]["benchmark"]["stats"]):
            for ccy in ("CAD", "USD"):
                self.assertEqual(set(stats[ccy]), {"full"})
                self.assertEqual(set(stats[ccy]["full"]), {"cagr", "sharpe", "max_drawdown"})

    @override_settings(PORTFOLIOS_FREE_FOR_ALL=False)
    def test_pro_and_staff_get_everything(self):
        pro = self.user("pro")
        UserProfile.objects.create(user=pro, subscription_tier="pro")
        for u in (pro, self.user("st", is_staff=True)):
            cache.clear()
            self.client.force_authenticate(u)
            with self.fs():
                body = self.client.get(DETAIL).json()
            self.assertEqual(body["tier"], "subscriber")
            self.assertEqual(set(body["files"]), set(contract.PUBLIC_FILES))
            self.assertEqual(len(body["files"]["holdings.json"]["rows"]), 15)

    @override_settings(PORTFOLIOS_FREE_FOR_ALL=False)
    def test_user_without_profile_is_free(self):
        u = self.user("np")
        self.assertFalse(UserProfile.objects.filter(user=u).exists())
        self.assertEqual(tiers.viewer_tier(u), "free")
        UserProfile.objects.create(user=u)
        self.assertEqual(tiers.viewer_tier(self.User.objects.get(pk=u.pk)), "free")

    @override_settings(PORTFOLIOS_FREE_FOR_ALL=False)
    def test_garbage_token_is_anonymous_not_401(self):
        with self.fs():
            for url in (DETAIL, LIST):
                r = self.client.get(url, HTTP_AUTHORIZATION="Bearer garbage")
                self.assertEqual(r.status_code, 200)
            self.assertEqual(self.client.get(DETAIL, HTTP_AUTHORIZATION="Bearer garbage").json()["tier"], "free")

    @override_settings(PORTFOLIOS_FREE_FOR_ALL=False)
    def test_valid_token_for_pro_is_subscriber(self):
        from rest_framework_simplejwt.tokens import AccessToken
        pro = self.user("pro2")
        UserProfile.objects.create(user=pro, subscription_tier="pro")
        with self.fs():
            r = self.client.get(DETAIL, HTTP_AUTHORIZATION=f"Bearer {AccessToken.for_user(pro)}")
        self.assertEqual(r.json()["tier"], "subscriber")

    def test_free_for_all_flag_not_stale_from_cache(self):
        pro = self.user("pro3")
        UserProfile.objects.create(user=pro, subscription_tier="pro")
        self.client.force_authenticate(pro)
        with self.fs():
            self.assertTrue(self.client.get(DETAIL).json()["free_for_all"])
            with override_settings(PORTFOLIOS_FREE_FOR_ALL=False):
                body = self.client.get(DETAIL).json()
        self.assertEqual((body["tier"], body["free_for_all"]), ("subscriber", False))

    def test_free_for_all_default_gives_subscriber(self):
        with self.fs():
            body = self.client.get(DETAIL).json()
        self.assertEqual(body["tier"], "subscriber")
        self.assertTrue(body["free_for_all"])
        self.assertEqual(set(body["files"]), set(contract.PUBLIC_FILES))

    def test_cache_key_includes_tier(self):
        with self.fs():
            with override_settings(PORTFOLIOS_FREE_FOR_ALL=False):
                self.assertEqual(self.client.get(DETAIL).json()["tier"], "free")
            self.assertEqual(self.client.get(DETAIL).json()["tier"], "subscriber")
        from portfolios import views
        self.assertIsNotNone(cache.get(views.detail_cache_key(PID, VERSION, "free")))
        self.assertIsNotNone(cache.get(views.detail_cache_key(PID, VERSION, "subscriber")))

    def _local(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name) / PID / "20261212-0930"
        for name, payload in make_files().items():
            (base / "public").mkdir(parents=True, exist_ok=True)
            (base / "public" / name).write_text(json.dumps(payload))
        (base / "manifest.json").write_text(json.dumps({
            "portfolio_id": PID, "build_id": "20261212-0930", "name": "Small Cap",
            "version": "v1", "inception_date": "2026-12-20",
            "files": {"public": list(contract.PUBLIC_FILES), "review": []}}))
        return tmp.name

    def test_debug_falls_back_to_local_build(self):
        with override_settings(DEBUG=True, PORTFOLIOS_LOCAL_DIR=self._local()), self.fs({}):
            r = self.client.get(DETAIL)
            listed = self.client.get(LIST).json()["portfolios"]
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["entry"]["portfolio_id"], PID)
        self.assertEqual(r.json()["entry"]["as_of"], "2026-12-11")
        self.assertEqual([p["portfolio_id"] for p in listed], [PID])

    def test_no_local_fallback_in_production(self):
        with override_settings(DEBUG=False, PORTFOLIOS_LOCAL_DIR=self._local()), self.fs({}):
            self.assertEqual(self.client.get(DETAIL).status_code, 404)
            self.assertEqual(self.client.get(LIST).json(), {"portfolios": []})
