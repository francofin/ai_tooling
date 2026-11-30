from datetime import datetime, time
import pytz
from zoneinfo import ZoneInfo
from django.utils import timezone
from datetime import timedelta
import pandas_market_calendars as mcal

NY_TZ = ZoneInfo("America/New_York")
NYSE = mcal.get_calendar("NYSE")


def is_market_open_now():
    now = timezone.now().astimezone(NY_TZ)

    # Check weekday
    if now.weekday() >= 5:  # Saturday/Sunday
        return False

    # Check holiday / trading day
    schedule = NYSE.schedule(
        start_date=now.date(),
        end_date=now.date()
    )

    if schedule.empty:
        return False

    market_open = schedule.iloc[0]["market_open"].tz_convert(NY_TZ)
    market_close = schedule.iloc[0]["market_close"].tz_convert(NY_TZ)

    return market_open <= now <= market_close

def get_effective_market_date():
    """
    Returns:
        date object representing:
        - today if market is open
        - last trading day if market is closed
    """
    now = timezone.now().astimezone(NY_TZ)
    today = now.date()

    if is_market_open_now():
        return today

    # Look back far enough to cover long weekends/holidays
    start = today - timedelta(days=10)

    schedule = NYSE.schedule(start_date=start, end_date=today)

    if schedule.empty:
        raise RuntimeError("No NYSE trading days found")

    # Last trading day before now
    last_trading_day = schedule.index[-1].date()
    return last_trading_day

# ---------------------------------------------------------------------------
# Per-market trading sessions (US = NYSE, TSX)
# ---------------------------------------------------------------------------
MARKETS = ("us", "tsx")
_CALENDARS = {"us": NYSE, "tsx": mcal.get_calendar("TSX")}
_SEARCH_DAYS = 14


def _calendar(market):
    try:
        return _CALENDARS[market]
    except KeyError:
        raise ValueError(f"Unknown market {market!r}; expected one of {MARKETS}")


def market_session(market, day):
    """(open, close) as aware datetimes for `day`, or None on a non-trading day."""
    schedule = _calendar(market).schedule(start_date=day, end_date=day)
    if schedule.empty:
        return None
    row = schedule.iloc[0]
    return row["market_open"].to_pydatetime(), row["market_close"].to_pydatetime()


def trading_days(market, start, end):
    """Trading days between start and end, inclusive."""
    if end < start:
        return []
    days = _calendar(market).valid_days(start_date=start, end_date=end)
    return [d.date() for d in days]


def previous_trading_day(market, day):
    """Latest trading day strictly before `day`."""
    days = trading_days(market, day - timedelta(days=_SEARCH_DAYS), day - timedelta(days=1))
    if not days:
        raise RuntimeError(f"No {market} trading day found before {day}")
    return days[-1]


def next_trading_day(market, day):
    """Earliest trading day strictly after `day`."""
    days = trading_days(market, day + timedelta(days=1), day + timedelta(days=_SEARCH_DAYS))
    if not days:
        raise RuntimeError(f"No {market} trading day found after {day}")
    return days[0]


def last_session_date(market, now):
    """Today if a session opened today and now >= open, else the previous trading day."""
    local_tz = NY_TZ if market == "us" else ZoneInfo("America/Toronto")
    local_now = now.astimezone(local_tz)
    today = local_now.date()
    session = market_session(market, today)
    if session is not None and local_now >= session[0]:
        return today
    return previous_trading_day(market, today)
