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
