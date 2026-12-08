import json

from django.test import SimpleTestCase, override_settings

from portfolios import local_store, store

PID, BID = "small_cap", "20261207-1630"


def write(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload))


def make_build(root, pid=PID, bid=BID, manifest=True):
    base = root / pid / bid
    write(base / "public" / "summary.json", {"name": "x"})
    write(base / "review" / "checks.json", {"verdict": "pass", "results": []})
    write(base / "review" / "secret.json", {"leak": True})
    if manifest:
        write(base / "manifest.json", {
            "portfolio_id": pid, "build_id": bid, "name": "Name", "rules_version": "r1",
            "created_at": "2026-12-07T16:30:00Z", "checks_verdict": "pass", "version": "v1",
            "files": {"public": ["summary.json", "evil.json"],
                      "review": ["checks.json", "secret.json"]},
        })
    return base


def make_run(root, run_id, view=True, **kw):
    if view:
        write(root / "diagnostics" / run_id / "view.json", {"title": "T", "kind": "k",
                                                            "created_at": run_id, **kw})
    else:
        (root / "diagnostics" / run_id).mkdir(parents=True)


class LocalStoreTests(SimpleTestCase):
    def setUp(self):
        import tempfile
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        from pathlib import Path
        self.root = Path(self._tmp.name)

    def on(self):
        return override_settings(DEBUG=True, PORTFOLIOS_LOCAL_DIR=str(self.root))

    def test_build_listed_with_source_local(self):
        make_build(self.root)
        with self.on():
            entries = local_store.local_index()
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["source"], "local")
        self.assertEqual(entries[0]["portfolio_id"], PID)
        self.assertEqual(entries[0]["checks_verdict"], "pass")
        self.assertNotIn("files", entries[0])

    def test_without_manifest_not_listed_and_not_found(self):
        make_build(self.root, manifest=False)
        with self.on():
            self.assertEqual(local_store.local_index(), [])
            with self.assertRaises(store.BuildNotFound):
                local_store.local_build(PID, BID)

    def test_malformed_manifest_skipped_and_not_found(self):
        for payload in ([1, 2], {"files": ["a"]}, "text"):
            base = make_build(self.root, manifest=False)
            write(base / "manifest.json", payload)
            with self.on():
                self.assertEqual(local_store.local_index(), [])
                with self.assertRaises(store.BuildNotFound):
                    local_store.local_build(PID, BID)

    def test_debug_false_reads_nothing(self):
        make_build(self.root)
        make_run(self.root, BID)
        with override_settings(DEBUG=False, PORTFOLIOS_LOCAL_DIR=str(self.root)):
            self.assertIsNone(local_store.local_dir())
            self.assertEqual(local_store.local_index(), [])
            self.assertEqual(local_store.diagnostics_index(), [])
            with self.assertRaises(store.BuildNotFound):
                local_store.local_build(PID, BID)
            with self.assertRaises(store.BuildNotFound):
                local_store.diagnostics_view(BID)

    def test_missing_dir_is_off(self):
        with override_settings(DEBUG=True, PORTFOLIOS_LOCAL_DIR=str(self.root / "nope")):
            self.assertIsNone(local_store.local_dir())

    def test_bad_ids_not_found(self):
        make_build(self.root)
        with self.on():
            for pid, bid in (("../x", BID), (PID, "../x"), (PID, "20261207-16xx"),
                             ("diagnostics", BID), (PID, BID + "\n")):
                with self.assertRaises(store.BuildNotFound):
                    local_store.local_build(pid, bid)
            for run in ("../x", "20261207-16xx", "a/b"):
                with self.assertRaises(store.BuildNotFound):
                    local_store.diagnostics_view(run)

    def test_only_contract_files_returned(self):
        make_build(self.root)
        with self.on():
            build = local_store.local_build(PID, BID)
        self.assertEqual(set(build), {"manifest", "public", "review"})
        self.assertEqual(set(build["public"]), {"summary.json"})
        self.assertEqual(set(build["review"]), {"checks.json"})

    def test_diagnostics_folder_not_a_pid(self):
        make_run(self.root, BID)
        write(self.root / "diagnostics" / BID / "manifest.json", {"portfolio_id": "diagnostics"})
        with self.on():
            self.assertEqual(local_store.local_index(), [])

    def test_diagnostics_skip_missing_view_and_newest_first(self):
        make_run(self.root, "20261201-0900")
        make_run(self.root, "20261205-0900")
        make_run(self.root, "20261206-0900", view=False)
        with self.on():
            runs = local_store.diagnostics_index()
            view = local_store.diagnostics_view("20261205-0900")
        self.assertEqual([r["run_id"] for r in runs], ["20261205-0900", "20261201-0900"])
        self.assertEqual(set(runs[0]), {"run_id", "title", "kind", "created_at"})
        self.assertEqual(view["title"], "T")
        with self.on(), self.assertRaises(store.BuildNotFound):
            local_store.diagnostics_view("20261206-0900")

    def test_index_newest_first(self):
        make_build(self.root, bid="20261201-0900")
        make_build(self.root, bid="20261207-0900")
        with self.on():
            ids = [e["build_id"] for e in local_store.local_index()]
        self.assertEqual(ids, ["20261207-0900", "20261201-0900"])
