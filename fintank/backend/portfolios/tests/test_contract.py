import re
import unittest

from portfolios import contract as c


class ContractTests(unittest.TestCase):
    def test_build_id_pattern(self):
        self.assertTrue(re.match(c.BUILD_ID_RE, "20261212-1405"))
        self.assertFalse(re.match(c.BUILD_ID_RE, "2026-12-12T14:05"))
        self.assertFalse(re.match(c.BUILD_ID_RE, "20261212"))

    def test_prefixes(self):
        self.assertEqual(
            c.staging_prefix("small_cap", "20261212-1405"),
            "portfolios/staging/small_cap/20261212-1405",
        )
        self.assertEqual(c.live_prefix("small_cap", "abc"), "portfolios/live/small_cap/abc")

    def test_public_file_with_an_unlisted_key_is_rejected(self):
        problems = c.validate_file(
            "holdings.json",
            {"as_of": "x", "cash": {}, "rows": [{"symbol": "A", "extra": 1}]},
        )
        self.assertEqual(problems, ["holdings.json: key 'rows.extra' is not allowed"])

    def test_unlisted_key_rejected_at_any_depth(self):
        summary = {k: None for k in c.REQUIRED_KEYS["summary.json"]}
        summary["stats"] = {"CAD": {"full": {"cagr": 0.1, "extra": 1}}}
        self.assertEqual(
            c.validate_file("summary.json", summary),
            ["summary.json: key 'stats.CAD.full.extra' is not allowed"],
        )
        summary["stats"] = {"EUR": {}}
        self.assertEqual(
            c.validate_file("summary.json", summary),
            ["summary.json: key 'stats.EUR' is not allowed"],
        )

    def test_object_where_a_plain_value_belongs_is_rejected(self):
        problems = c.validate_file("trades.json", {"rows": [{"symbol": {"extra": 1}}]})
        self.assertEqual(problems, ["trades.json: key 'rows.symbol.extra' is not allowed"])

    def test_full_public_files_pass(self):
        stats = {k: 0.1 for k in c.STAT_KEYS} | {"calendar_year_returns": {"2018": 0.1}}
        by_ccy = {"CAD": {"full": stats, "test": stats, "live": None},
                  "USD": {"full": stats, "test": None, "live": None}}
        summary = {k: "x" for k in c.REQUIRED_KEYS["summary.json"]} | {
            "rules_version": "v1", "backtest_start": "2010-01-01", "stats": by_ccy,
            "benchmark": {"name": "b", "stats": by_ccy},
            "rules_changes": [{"date": "2026-12-11", "from": "v1", "to": "v2"}]}
        files = {
            "summary.json": summary,
            "performance.json": {"dates": ["2026-12-11"], "segment": ["live"],
                                 "CAD": {"portfolio": [1.0], "benchmark": [1.0]},
                                 "USD": {"portfolio": [1.0], "benchmark": [1.0]}},
            "holdings.json": {"as_of": "x", "cash": {"US": 0.0, "CA": 0.0}, "rows": [
                {"symbol": "A", "name": "A", "country": "US", "sector": "S", "weight": 0.02}]},
            "holdings_history.json": {"rows": [{"date": "x", "symbol": "A", "weight": 0.02}]},
            "trades.json": {"rows": [{"date": "x", "symbol": "A", "action": "add",
                                      "weight_before": 0.0, "weight_after": 0.02,
                                      "segment": "live"}]},
        }
        for name, payload in files.items():
            self.assertEqual(c.validate_file(name, payload), [], name)

    def test_new_public_files_listed(self):
        for name in ("attribution.json", "benchmarks.json", "decisions.json"):
            self.assertIn(name, c.PUBLIC_FILES)
            self.assertIn(name, c.PUBLIC_SCHEMA)

    def _attribution(self):
        return {"as_of": "2026-12-04", "method": "m", "horizons": {"1Y": {
            "start": "2025-12-04", "segment": "backtest",
            "portfolio_return": {"CAD": 0.25, "USD": 0.2},
            "CAD": {"country": {"US": 0.1}, "sector": {"Energy": 0.05},
                    "holdings": [{"symbol": "A", "name": "A", "country": "US",
                                  "sector": "Energy", "contrib": 0.01}],
                    "costs_and_cash": -0.002},
            "USD": {"country": {}, "sector": {}, "holdings": [], "costs_and_cash": 0.0}}}}

    def test_attribution_valid_and_unlisted_key_fails(self):
        ok = self._attribution()
        self.assertEqual(c.validate_file("attribution.json", ok), [])
        ok["horizons"]["1Y"]["CAD"]["holdings"][0]["score"] = 1
        self.assertIn("attribution.json: key 'horizons.1Y.CAD.holdings.score' is not allowed",
                      c.validate_file("attribution.json", ok))

    def test_horizon_key_outside_list_fails(self):
        ok = self._attribution()
        ok["horizons"]["7Y"] = ok["horizons"].pop("1Y")
        self.assertEqual(c.validate_file("attribution.json", ok),
                         ["attribution.json: key 'horizons.7Y' is not allowed"])

    def test_benchmarks_valid_and_null_stats_node_ok(self):
        stats = {k: None for k in c.STAT_KEYS} | {"calendar_year_returns": {"2025": 0.1}}
        node = {"portfolio": dict(stats), "benchmark": dict(stats)}
        ok = {"dates": ["2026-12-04"], "default": "AA",
              "series": {"AA": {"name": "n", "etf_weights": {"XX": 1.0},
                                "CAD": [1.0, None], "USD": [1.0, 1.1]}},
              "stats": {"AA": {"CAD": {"full": node, "test": node, "live": None},
                               "USD": {"full": None, "test": None, "live": None}}}}
        self.assertEqual(c.validate_file("benchmarks.json", ok), [])
        ok["stats"]["AA"]["CAD"]["test"] = {"portfolio": {**stats, "extra": 1}, "benchmark": stats}
        self.assertEqual(c.validate_file("benchmarks.json", ok),
                         ["benchmarks.json: key 'stats.AA.CAD.test.portfolio.extra' is not allowed"])

    def test_decisions_valid_and_reason_key_fails(self):
        row = {"symbol": "A", "name": "A", "country": "US", "sector": "S", "bought": "2025-01-01",
               "sold": "2025-06-01", "months": 5, "return": 0.1, "contrib": 0.01,
               "after_sale_6m": -0.02, "segment": "live"}
        ok = {"as_of": "x", "window_years": 3, "best_buys": [row], "good_sells": [],
              "worst_buys": [], "early_sells": []}
        self.assertEqual(c.validate_file("decisions.json", ok), [])
        ok["best_buys"] = [{**row, "reason": "r"}]
        self.assertEqual(c.validate_file("decisions.json", ok),
                         ["decisions.json: key 'best_buys.reason' is not allowed"])

    def test_summary_requires_tagline(self):
        summary = {k: None for k in c.REQUIRED_KEYS["summary.json"] if k != "tagline"}
        self.assertIn("summary.json: missing key 'tagline'", c.validate_file("summary.json", summary))

    def test_every_public_file_has_an_allow_list(self):
        self.assertEqual(set(c.PUBLIC_SCHEMA), set(c.PUBLIC_FILES))

    def test_review_file_keys_are_not_restricted(self):
        payload = {k: [] for k in c.REQUIRED_KEYS["universe.json"]}
        payload["rows"] = [{"anything": 1, "nested": {"more": 2}}]
        self.assertEqual(c.validate_file("universe.json", payload), [])

    def test_missing_key_reported(self):
        self.assertEqual(
            c.validate_file("trades.json", {}), ["trades.json: missing key 'rows'"]
        )

    def test_version_is_stable_and_order_free(self):
        a = {"summary.json": b"1", "trades.json": b"2"}
        b = {"trades.json": b"2", "summary.json": b"1"}
        self.assertEqual(c.public_version(a), c.public_version(b))
        self.assertEqual(len(c.public_version(a)), 16)
        self.assertNotEqual(c.public_version(a), c.public_version({**a, "trades.json": b"3"}))
