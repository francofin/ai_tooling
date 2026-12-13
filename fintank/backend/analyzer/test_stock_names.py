from django.core.cache import cache
from django.test import TestCase, override_settings

from stockuploader.models import Stock

LOCMEM = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}


@override_settings(CACHES=LOCMEM)
class AllStockNamesTests(TestCase):
    url = "/api/all-stock-names/"

    def setUp(self):
        cache.clear()
        Stock.objects.create(
            symbol="RY.TO",
            name="Royal Bank of Canada",
            exchange="Toronto Stock Exchange",
            exchange_short_name="TSX",
            description="A long company description " * 50,
            sector="Financial Services",
        )
        Stock.objects.create(symbol="SPY", name="SPDR S&P 500 ETF", exchange_short_name="AMEX", is_etf=True)

    def test_sends_only_the_fields_the_site_reads(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        stocks = response.json()["stocks"]
        self.assertEqual([s["symbol"] for s in stocks], ["RY.TO", "SPY"])
        self.assertEqual(set(stocks[0]), {"symbol", "name", "exchange", "exchange_short_name", "is_etf"})
        self.assertEqual(stocks[0]["exchange_short_name"], "TSX")
        self.assertIs(stocks[1]["is_etf"], True)

    def test_second_request_is_served_from_cache(self):
        self.client.get(self.url)
        Stock.objects.create(symbol="ZZZ", name="Added after caching")
        stocks = self.client.get(self.url).json()["stocks"]
        self.assertNotIn("ZZZ", [s["symbol"] for s in stocks])
