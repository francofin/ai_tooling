import io
import json
from unittest import mock

from django.core.cache import cache
from django.test import TestCase, override_settings

from portfolios import contract, store

LOCMEM = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}


class FakeFS:
    def __init__(self, objects):
        self.objects = objects
        self.reads = []

    def open(self, path, mode="rb"):
        self.reads.append(path)
        if path not in self.objects:
            raise FileNotFoundError(path)
        return io.BytesIO(json.dumps(self.objects[path]).encode())


def key(*parts):
    return "/".join((contract.BUCKET,) + parts)


PID, BID = "small_cap", "20261212-0930"
PREFIX = contract.staging_prefix(PID, BID)


def objects(listed=True):
    o = {
        key(PREFIX, "manifest.json"): {
            "build_id": BID,
            "files": {"public": ["summary.json"], "review": ["checks.json", "research.json"]},
        },
        key(PREFIX, "public", "summary.json"): {"name": "x"},
        key(PREFIX, "review", "checks.json"): {"verdict": "fail", "results": []},
        key(PREFIX, "review", "research.json"): {"grid": [{"v": "inf"}]},
    }
    if listed:
        o[key(contract.STAGING_INDEX_KEY)] = {
            "builds": [{"portfolio_id": PID, "build_id": BID}]
        }
    else:
        o[key(contract.STAGING_INDEX_KEY)] = {"builds": []}
    return o


@override_settings(CACHES=LOCMEM)
class StoreTests(TestCase):
    def setUp(self):
        cache.clear()

    def patch(self, fs):
        return mock.patch("portfolios.store.get_fs", return_value=fs)

    def test_index_lists_entries(self):
        with self.patch(FakeFS(objects())):
            self.assertEqual(store.staging_index()[0]["build_id"], BID)

    def test_missing_index_is_empty(self):
        with self.patch(FakeFS({})):
            self.assertEqual(store.staging_index(), [])

    def test_build_returns_existing_files_as_stored(self):
        with self.patch(FakeFS(objects())):
            b = store.staged_build(PID, BID)
        self.assertEqual(set(b["public"]), {"summary.json"})
        self.assertEqual(b["review"]["research.json"], {"grid": [{"v": "inf"}]})

    def test_missing_listed_file_is_skipped(self):
        o = objects()
        del o[key(PREFIX, "review", "research.json")]
        with self.patch(FakeFS(o)):
            self.assertEqual(set(store.staged_build(PID, BID)["review"]), {"checks.json"})

    def test_unlisted_build_not_found(self):
        with self.patch(FakeFS(objects(listed=False))):
            with self.assertRaises(store.BuildNotFound):
                store.staged_build(PID, BID)

    def test_s3_error_is_unavailable(self):
        fs = mock.Mock()
        fs.open.side_effect = OSError("down")
        with self.patch(fs):
            with self.assertRaises(store.StoreUnavailable):
                store.staging_index()

    def test_build_cached(self):
        fs = FakeFS(objects())
        with self.patch(fs):
            store.staged_build(PID, BID)
            n = len(fs.reads)
            store.staged_build(PID, BID)
        self.assertEqual(len(fs.reads), n)
