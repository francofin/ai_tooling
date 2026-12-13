from django.test import TestCase


class RobotsTxtTests(TestCase):
    def test_allows_api_and_blocks_the_rest(self):
        response = self.client.get("/robots.txt")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response["Content-Type"].startswith("text/plain"))
        body = response.content.decode()
        self.assertIn("Allow: /api/", body)
        self.assertIn("Disallow: /\n", body)


class NoIndexHeaderTests(TestCase):
    def test_api_response_is_noindex(self):
        response = self.client.get("/robots.txt")
        self.assertEqual(response["X-Robots-Tag"], "noindex")

    def test_header_on_not_found(self):
        response = self.client.get("/no-such-page-for-crawl-test/")
        self.assertEqual(response["X-Robots-Tag"], "noindex")
