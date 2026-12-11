import io
import json
import os
from unittest.mock import patch

import boto3
from django.test import TestCase
from moto import mock_aws

from portfolios import contract
from portfolios.publish import PublishError, main, publish, unpublish

FAKE_AWS = {"AWS_ACCESS_KEY_ID": "testing", "AWS_SECRET_ACCESS_KEY": "testing",
            "AWS_SESSION_TOKEN": "testing", "AWS_DEFAULT_REGION": "us-east-1"}
PID, BID = "small_cap", "20261212-0930"
OTHER = {"portfolio_id": "other", "name": "Other", "version": "abc", "build_id": "20261101-0900",
         "as_of": "2026-11-01", "inception_date": None}


def public_payloads():
    return {
        "summary.json": {k: "x" for k in contract.REQUIRED_KEYS["summary.json"]}
        | {"as_of": "2026-12-11", "inception_date": "2026-12-04"},
        "performance.json": {"dates": [], "CAD": {}, "USD": {}, "segment": []},
        "holdings.json": {"as_of": "2026-12-11", "rows": [], "cash": {}},
        "holdings_history.json": {"rows": []},
        "trades.json": {"rows": []},
        "attribution.json": {"as_of": "2026-12-11", "method": "m", "horizons": {}},
        "benchmarks.json": {"dates": [], "default": "AA", "series": {}, "stats": {}},
        "decisions.json": {"as_of": "2026-12-11", "window_years": 3, "best_buys": [],
                           "good_sells": [], "worst_buys": [], "early_sells": []},
    }


@mock_aws
class PublishTests(TestCase):
    def setUp(self):
        self._env = patch.dict(os.environ, FAKE_AWS)
        self._env.start()
        self.s3 = boto3.client("s3", region_name="us-east-1")
        self.s3.create_bucket(Bucket=contract.BUCKET)
        self.s3.put_object(Bucket=contract.BUCKET, Key=contract.LIVE_INDEX_KEY,
                           Body=json.dumps({"portfolios": [OTHER]}))
        self.stage()

    def tearDown(self):
        self._env.stop()

    def put(self, key, obj):
        self.s3.put_object(Bucket=contract.BUCKET, Key=key, Body=json.dumps(obj).encode())

    def stage(self, verdict="pass", listed=True, payloads=None, skip=(), build_id=BID):
        payloads = payloads or public_payloads()
        prefix = contract.staging_prefix(PID, build_id)
        for name, body in payloads.items():
            if name not in skip:
                self.put(f"{prefix}/public/{name}", body)
        for name in ("universe.json", "checks.json"):
            self.put(f"{prefix}/review/{name}", {"rows": []})
        self.put(f"{prefix}/{contract.MANIFEST}", {
            "portfolio_id": PID, "name": "Fintank Small Cap", "build_id": build_id,
            "checks_verdict": verdict, "inception_date": "2026-12-04",
            "files": {"public": list(payloads), "review": ["universe.json", "checks.json"]}})
        self.put(contract.STAGING_INDEX_KEY, {"builds": (
            [{"portfolio_id": PID, "build_id": build_id, "checks_verdict": verdict}] if listed else [])})

    def keys(self):
        pages = self.s3.get_paginator("list_objects_v2").paginate(Bucket=contract.BUCKET)
        return sorted(o["Key"] for p in pages for o in p.get("Contents", []))

    def live_index(self):
        body = self.s3.get_object(Bucket=contract.BUCKET, Key=contract.LIVE_INDEX_KEY)["Body"]
        return json.loads(body.read())

    def test_only_public_files_copied(self):
        publish(PID, BID, self.s3)
        live = [k for k in self.keys() if k.startswith("portfolios/live/") and k != contract.LIVE_INDEX_KEY]
        self.assertEqual(len(live), len(contract.PUBLIC_FILES))
        for k in live:
            self.assertNotIn("review", k)
            self.assertNotIn("universe", k)
            self.assertNotIn("/public/", k)
            self.assertTrue(k.startswith(f"portfolios/live/{PID}/"))

    def test_index_last_and_merged(self):
        order = []
        real = self.s3.put_object

        class Spy:
            def __getattr__(_, n):
                return getattr(self.s3, n)

            def put_object(_, **kw):
                order.append(kw["Key"])
                return real(**kw)

        written = publish(PID, BID, Spy())
        self.assertEqual(order[-1], contract.LIVE_INDEX_KEY)
        self.assertEqual(written[-1], contract.LIVE_INDEX_KEY)
        self.assertEqual(order.count(contract.LIVE_INDEX_KEY), 1)
        entries = self.live_index()["portfolios"]
        self.assertIn(OTHER, entries)
        mine = [e for e in entries if e["portfolio_id"] == PID]
        self.assertEqual(len(mine), 1)
        self.assertEqual(mine[0]["name"], "Fintank Small Cap")
        self.assertEqual(mine[0]["build_id"], BID)
        self.assertEqual(mine[0]["as_of"], "2026-12-11")
        self.assertEqual(mine[0]["inception_date"], "2026-12-04")
        prefix = contract.live_prefix(PID, mine[0]["version"])
        self.assertIn(f"{prefix}/summary.json", self.keys())

    def test_republish_replaces_own_entry(self):
        publish(PID, BID, self.s3)
        payloads = public_payloads()
        payloads["trades.json"] = {"rows": [1]}
        self.stage(payloads=payloads, build_id="20261219-0930")
        publish(PID, "20261219-0930", self.s3)
        entries = self.live_index()["portfolios"]
        self.assertEqual(len(entries), 2)
        self.assertEqual([e for e in entries if e["portfolio_id"] == PID][0]["build_id"], "20261219-0930")

    def test_fail_verdict_refused(self):
        self.stage(verdict="fail")
        with self.assertRaisesRegex(PublishError, "fail"):
            publish(PID, BID, self.s3)
        self.assertEqual(self.live_index(), {"portfolios": [OTHER]})

    def test_unlisted_build_refused(self):
        self.stage(listed=False)
        with self.assertRaisesRegex(PublishError, "not in portfolios/staging/index.json"):
            publish(PID, BID, self.s3)

    def test_bad_ids_refused(self):
        for pid, bid in (("Bad/..", BID), (PID, "2026-12-12"), (PID, BID + "\n")):
            with self.assertRaises(PublishError):
                publish(pid, bid, self.s3)

    def test_unlisted_key_refused(self):
        payloads = public_payloads()
        payloads["trades.json"] = {"rows": [{"extra": "x"}]}
        self.stage(payloads=payloads)
        with self.assertRaisesRegex(PublishError, "key 'rows.extra' is not allowed"):
            publish(PID, BID, self.s3)
        self.assertEqual(self.live_index(), {"portfolios": [OTHER]})

    def test_manifest_without_a_name_refused(self):
        prefix = contract.staging_prefix(PID, BID)
        for bad in (None, "", "   ", 7):
            manifest = json.loads(self.s3.get_object(
                Bucket=contract.BUCKET, Key=f"{prefix}/manifest.json")["Body"].read())
            manifest["name"] = bad
            self.put(f"{prefix}/manifest.json", manifest)
            with self.assertRaisesRegex(PublishError, "name"):
                publish(PID, BID, self.s3)
        self.assertEqual(self.live_index(), {"portfolios": [OTHER]})

    def test_unpublish_raises_when_a_delete_fails(self):
        publish(PID, BID, self.s3)
        real_del = self.s3.delete_objects

        class PartlyFailing:
            def __getattr__(_, n):
                return getattr(self.s3, n)

            def delete_objects(_, **kw):
                response = real_del(**kw)
                key = kw["Delete"]["Objects"][0]["Key"]
                return {**response, "Errors": [{"Key": key, "Code": "AccessDenied",
                                                "Message": "Access Denied"}]}

        with self.assertRaisesRegex(PublishError, "AccessDenied"):
            unpublish(PID, PartlyFailing(), yes=True)

    def test_missing_public_file_refused(self):
        self.s3.delete_object(Bucket=contract.BUCKET,
                              Key=f"{contract.staging_prefix(PID, BID)}/public/holdings.json")
        with self.assertRaisesRegex(PublishError, "holdings.json"):
            publish(PID, BID, self.s3)
        self.assertFalse([k for k in self.keys() if k.startswith(f"portfolios/live/{PID}/")])

    def test_manifest_naming_a_review_file_as_public_refused(self):
        prefix = contract.staging_prefix(PID, BID)
        manifest = json.loads(self.s3.get_object(
            Bucket=contract.BUCKET, Key=f"{prefix}/manifest.json")["Body"].read())
        manifest["files"]["public"].append("universe.json")
        self.put(f"{prefix}/manifest.json", manifest)
        with self.assertRaisesRegex(PublishError, "universe.json"):
            publish(PID, BID, self.s3)

    def test_dry_run_writes_nothing(self):
        before = self.keys()
        guard = {n: patch.object(type(self.s3), n, side_effect=AssertionError(n))
                 for n in ("put_object", "copy_object", "delete_object", "delete_objects")}
        for p in guard.values():
            p.start()
        try:
            written = publish(PID, BID, self.s3, dry_run=True)
        finally:
            for p in guard.values():
                p.stop()
        self.assertEqual(self.keys(), before)
        self.assertEqual(written[-1], contract.LIVE_INDEX_KEY)
        self.assertEqual(len(written), len(contract.PUBLIC_FILES) + 1)

    def test_unpublish_index_first(self):
        publish(PID, BID, self.s3)
        order = []
        real_put, real_del = self.s3.put_object, self.s3.delete_objects

        class Spy:
            def __getattr__(_, n):
                return getattr(self.s3, n)

            def put_object(_, **kw):
                order.append("index")
                return real_put(**kw)

            def delete_objects(_, **kw):
                order.append("delete")
                return real_del(**kw)

        unpublish(PID, Spy(), yes=True)
        self.assertEqual(order[0], "index")
        self.assertIn("delete", order)
        self.assertEqual(self.live_index(), {"portfolios": [OTHER]})
        self.assertFalse([k for k in self.keys() if k.startswith(f"portfolios/live/{PID}/")])

    def test_unpublish_asks_without_yes(self):
        publish(PID, BID, self.s3)
        before = self.keys()
        with patch("builtins.input", return_value="n"):
            with self.assertRaises(PublishError):
                unpublish(PID, self.s3)
        self.assertEqual(self.keys(), before)

    def test_cli_dry_run_and_login_hint(self):
        out = io.StringIO()
        with patch("sys.stdout", out):
            self.assertEqual(main([PID, BID, "--dry-run"], s3=self.s3), 0)
        self.assertIn("DRY RUN", out.getvalue())
        from botocore.exceptions import NoCredentialsError

        class Broken:
            def __getattr__(_, n):
                raise NoCredentialsError()

        out = io.StringIO()
        with patch("sys.stdout", out):
            self.assertEqual(main([PID, BID], s3=Broken()), 1)
        self.assertIn("Run: aws sso login --profile fintank", out.getvalue())
