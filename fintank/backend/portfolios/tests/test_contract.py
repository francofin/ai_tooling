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

    def test_public_file_with_score_is_rejected(self):
        problems = c.validate_file(
            "holdings.json",
            {"as_of": "x", "cash": {}, "rows": [{"symbol": "A", "score": 1}]},
        )
        self.assertTrue(any("score" in p for p in problems))

    def test_review_file_may_hold_scores(self):
        payload = {k: [] for k in c.REQUIRED_KEYS["universe.json"]}
        payload["rows"] = [{"score": 1}]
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
