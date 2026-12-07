from unittest import mock

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from portfolios import store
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
