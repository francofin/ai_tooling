from datetime import date, datetime
from zoneinfo import ZoneInfo
from django.test import SimpleTestCase
from analyzer.analyzer_utils import market_hours as mh
ET = ZoneInfo("America/New_York")

class SessionTests(SimpleTestCase):
    def test_victoria_day_tsx_closed_nyse_open(self):
        self.assertIsNone(mh.market_session("tsx", date(2026, 5, 18)))
        self.assertIsNotNone(mh.market_session("us", date(2026, 5, 18)))
    def test_us_thanksgiving_friday_early_close(self):
        _, close = mh.market_session("us", date(2026, 11, 27))
        self.assertEqual(close.astimezone(ET).hour, 13)
    def test_previous_and_next_skip_holidays(self):
        self.assertEqual(mh.previous_trading_day("tsx", date(2026, 5, 19)), date(2026, 5, 15))
        self.assertEqual(mh.next_trading_day("us", date(2026, 11, 25)), date(2026, 11, 27))
    def test_last_session_before_open_is_previous_day(self):
        now = datetime(2026, 11, 30, 9, 0, tzinfo=ET)
        self.assertEqual(mh.last_session_date("us", now), date(2026, 11, 27))
    def test_trading_days_inclusive(self):
        self.assertEqual(mh.trading_days("us", date(2026, 11, 26), date(2026, 11, 30)),
                         [date(2026, 11, 27), date(2026, 11, 30)])
