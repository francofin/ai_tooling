import tempfile
from pathlib import Path
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from portfolios import store
from portfolios.tests.test_local_store import make_build, make_run
from portfolios.tests.test_store import BID, LOCMEM, PID, FakeFS, objects

LIST = "/api/portfolios/review/"
BUILD = f"/api/portfolios/review/{PID}/{BID}/"


@override_settings(CACHES=LOCMEM)
class ViewTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        User = get_user_model()
        self.make = lambda name, **kw: User.objects.create_user(
            username=name, email=f"{name}@example.com", password="pw",
            first_name="T", last_name="U", **kw
        )

    def fs(self, **kw):
        return mock.patch("portfolios.store.get_fs", return_value=FakeFS(objects(**kw)))

    def test_anonymous_gets_404(self):
        with self.fs():
            self.assertEqual(self.client.get(LIST).status_code, 404)
            self.assertEqual(self.client.get(BUILD).status_code, 404)

    def test_non_staff_gets_404(self):
        self.client.force_authenticate(self.make("u"))
        with self.fs():
            self.assertEqual(self.client.get(LIST).status_code, 404)
            self.assertEqual(self.client.get(BUILD).status_code, 404)

    def test_inactive_staff_gets_404(self):
        self.client.force_authenticate(self.make("i", is_staff=True, is_active=False))
        with self.fs():
            self.assertEqual(self.client.get(LIST).status_code, 404)

    def test_staff_lists_builds(self):
        self.client.force_authenticate(self.make("s", is_staff=True))
        with self.fs():
            r = self.client.get(LIST)
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.json()["builds"][0]["build_id"], BID)
            b = self.client.get(BUILD)
        self.assertEqual(b.status_code, 200)
        self.assertEqual(set(b.json()), {"manifest", "public", "review"})

    def test_superuser_allowed(self):
        self.client.force_authenticate(self.make("su", is_superuser=True))
        with self.fs():
            self.assertEqual(self.client.get(LIST).status_code, 200)

    def test_staff_jwt_works(self):
        from rest_framework_simplejwt.tokens import AccessToken

        token = AccessToken.for_user(self.make("j", is_staff=True))
        with self.fs():
            r = self.client.get(LIST, HTTP_AUTHORIZATION=f"Bearer {token}")
        self.assertEqual(r.status_code, 200)

    def test_unlisted_build_is_404(self):
        self.client.force_authenticate(self.make("s", is_staff=True))
        with self.fs(listed=False):
            self.assertEqual(self.client.get(BUILD).status_code, 404)

    def test_bad_build_id_is_404(self):
        self.client.force_authenticate(self.make("s", is_staff=True))
        with self.fs():
            self.assertEqual(
                self.client.get(f"/api/portfolios/review/{PID}/2026-12-12/").status_code, 404
            )
            self.assertEqual(
                self.client.get(f"/api/portfolios/review/{PID}/{BID}%0A/").status_code, 404
            )

    def test_s3_down_is_503(self):
        self.client.force_authenticate(self.make("s", is_staff=True))
        fs = mock.Mock()
        fs.open.side_effect = OSError("down")
        with mock.patch("portfolios.store.get_fs", return_value=fs):
            self.assertEqual(self.client.get(LIST).status_code, 503)

    def test_build_cached_by_id(self):
        self.client.force_authenticate(self.make("s", is_staff=True))
        fs = FakeFS(objects())
        with mock.patch("portfolios.store.get_fs", return_value=fs):
            self.client.get(BUILD)
            n = len(fs.reads)
            self.client.get(BUILD)
        self.assertEqual(len(fs.reads), n)


DIAG = "/api/portfolios/review/diagnostics/"
RUN = "20261207-0900"


@override_settings(CACHES=LOCMEM)
class LocalViewTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        User = get_user_model()
        self.staff = User.objects.create_user(
            username="s", email="s@example.com", password="pw",
            first_name="T", last_name="U", is_staff=True)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def local(self):
        return override_settings(DEBUG=True, PORTFOLIOS_LOCAL_DIR=str(self.root))

    def test_local_listed_when_s3_down(self):
        make_build(self.root, bid="20261207-1630")
        fs = mock.Mock()
        fs.open.side_effect = OSError("down")
        self.client.force_authenticate(self.staff)
        with self.local(), mock.patch("portfolios.store.get_fs", return_value=fs):
            r = self.client.get(LIST)
            b = self.client.get("/api/portfolios/review/small_cap/20261207-1630/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual([x["source"] for x in r.json()["builds"]], ["local"])
        self.assertEqual(b.status_code, 200)

    def test_merge_local_wins_and_staging_marked(self):
        make_build(self.root, pid=PID, bid=BID)
        self.client.force_authenticate(self.staff)
        with self.local(), mock.patch(
            "portfolios.store.get_fs", return_value=FakeFS(objects())
        ):
            builds = self.client.get(LIST).json()["builds"]
        self.assertEqual(len(builds), 1)
        self.assertEqual(builds[0]["source"], "local")

    def test_staging_entries_marked_staging(self):
        self.client.force_authenticate(self.staff)
        with mock.patch("portfolios.store.get_fs", return_value=FakeFS(objects())):
            builds = self.client.get(LIST).json()["builds"]
        self.assertEqual(builds[0]["source"], "staging")

    @override_settings(DEBUG=False)
    def test_debug_off_ignores_local_folder(self):
        make_build(self.root, bid="20261207-1630")
        self.client.force_authenticate(self.staff)
        with override_settings(PORTFOLIOS_LOCAL_DIR=str(self.root)), mock.patch(
            "portfolios.store.get_fs", return_value=FakeFS(objects(listed=False))
        ):
            self.assertEqual(self.client.get(LIST).json()["builds"], [])
            r = self.client.get("/api/portfolios/review/small_cap/20261207-1630/")
        self.assertEqual(r.status_code, 404)

    def test_unfinished_local_build_is_404(self):
        make_build(self.root, bid="20261207-1630", manifest=False)
        self.client.force_authenticate(self.staff)
        with self.local(), mock.patch(
            "portfolios.store.get_fs", return_value=FakeFS(objects(listed=False))
        ):
            self.assertEqual(self.client.get(LIST).json()["builds"], [])
            r = self.client.get("/api/portfolios/review/small_cap/20261207-1630/")
        self.assertEqual(r.status_code, 404)

    def test_diagnostics_non_staff_404(self):
        make_run(self.root, RUN)
        User = get_user_model()
        self.client.force_authenticate(User.objects.create_user(
            username="u", email="u@example.com", password="pw",
            first_name="T", last_name="U"))
        with self.local():
            self.assertEqual(self.client.get(DIAG).status_code, 404)
            self.assertEqual(self.client.get(f"{DIAG}{RUN}/").status_code, 404)

    def test_diagnostics_staff_list_and_detail(self):
        make_run(self.root, RUN)
        self.client.force_authenticate(self.staff)
        with self.local():
            runs = self.client.get(DIAG).json()["runs"]
            detail = self.client.get(f"{DIAG}{RUN}/")
            missing = self.client.get(f"{DIAG}20261208-0900/")
            tricks = self.client.get(f"{DIAG}..%2Fx/")
        self.assertEqual(runs[0]["run_id"], RUN)
        self.assertEqual(detail.json()["title"], "T")
        self.assertEqual(missing.status_code, 404)
        self.assertEqual(tricks.status_code, 404)

    @override_settings(DEBUG=False)
    def test_diagnostics_s3_only_mode(self):
        self.client.force_authenticate(self.staff)
        self.assertEqual(self.client.get(DIAG).json(), {"runs": []})
        self.assertEqual(self.client.get(f"{DIAG}{RUN}/").status_code, 404)
