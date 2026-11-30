"""Market movers maintenance.

  python manage.py movers backfill --years 5   daily files from the price parquets (missing days only),
                                               then the by-stock rebuild
  python manage.py movers rebuild              re-sort the past year into by-stock files
  python manage.py movers close --market us    same-evening rerun of a market's close from quotes

backfill and rebuild read S3 only; close calls FMP quotes, like the 15-minute tick.

Run the one-off backfill in the api container (docker compose exec api python manage.py movers
backfill --years 5), not the Celery worker. That container's memory limit is shared with the gunicorn
workers serving the site, so the backfill works a year of trading days at a time (BACKFILL_CHUNK_DAYS).
It holds about 100 MB above Django's own footprint and rereads the price files once per year covered.
"""
from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from analyzer.analyzer_utils.market_hours import (MARKETS, last_session_date, market_session,
                                                  next_trading_day)
from analyzer.analyzer_utils.movers_jobs import (CLOSE_DELAY, LOCAL_TZ, backfill, close_market,
                                                 rebuild_by_stock)


class Command(BaseCommand):
    help = "Market movers: backfill from price parquets, rebuild by-stock files, rerun a close."

    def add_arguments(self, parser):
        sub = parser.add_subparsers(dest="action", required=True)
        fill = sub.add_parser("backfill", help="Write missing daily files from the price parquets.")
        fill.add_argument("--years", type=int, default=5)
        sub.add_parser("rebuild", help="Rebuild the by-stock files from the past year of daily files.")
        close = sub.add_parser("close", help="Rerun a market's close tonight (before the next open).")
        close.add_argument("--market", choices=MARKETS, required=True)

    def handle(self, *args, **options):
        action = options["action"]
        if action == "backfill":
            self._backfill(options["years"])
        elif action == "rebuild":
            self._rebuild()
        else:
            self._close(options["market"])

    def _today(self):
        return timezone.now().astimezone(LOCAL_TZ["us"]).date()

    def _backfill(self, years):
        if years < 1:
            raise CommandError("--years must be at least 1")
        end = self._today() - timedelta(days=1)
        start = end - timedelta(days=round(365.25 * years))
        result = backfill(start, end, only_missing=True)
        for day, reasons in result["skipped"].items():
            self.stdout.write(f"skipped {day}: {'; '.join(reasons)}")
        self.stdout.write(self.style.SUCCESS(
            f"backfill {start} to {end}: {len(result['written'])} days written, "
            f"{len(result['skipped'])} skipped, {result['missing_files']} price files missing"))
        # The stock pages read the by-stock files; rebuild them so they cover what was just written.
        built = rebuild_by_stock(self._today())
        if built is None:
            self.stdout.write("no daily files in the past year; by-stock files not rebuilt")
        else:
            self.stdout.write(self.style.SUCCESS(f"by-stock files rebuilt through {built}"))

    def _rebuild(self):
        built = rebuild_by_stock(self._today())
        if built is None:
            raise CommandError("no daily files in the past year; run `movers backfill` first")
        self.stdout.write(self.style.SUCCESS(f"by-stock files rebuilt through {built}"))

    def _close(self, market):
        now = timezone.now()
        day = last_session_date(market, now)
        _, close = market_session(market, day)
        next_open, _ = market_session(market, next_trading_day(market, day))
        if not close + CLOSE_DELAY <= now <= next_open:
            local = LOCAL_TZ[market]
            raise CommandError(
                f"{market} close can only be rerun after {(close + CLOSE_DELAY).astimezone(local):%Y-%m-%d %H:%M %Z} "
                f"and before the next open at {next_open.astimezone(local):%Y-%m-%d %H:%M %Z}; "
                f"now is {now.astimezone(local):%Y-%m-%d %H:%M %Z}. Older days are filled from price "
                f"files by `movers backfill` or the Sunday job.")
        result = close_market(market, day, now)
        if result.startswith("closed-skipped:"):
            raise CommandError(f"{market} close for {day} held back: {result.removeprefix('closed-skipped:')}")
        self.stdout.write(self.style.SUCCESS(f"{market} close for {day} written"))
