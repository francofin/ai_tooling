# Market movers runbook

Daily biggest gainers and losers for the US and TSX markets, stored in S3 and Redis. No FMP calls are made by the backfill, the weekly task or any request.

## Beat entries

Defined in `backend/fintank_backend/settings.py` (`CELERY_BEAT_SCHEDULE`). Production runs `celery worker -B` (file scheduler), so only entries in that dict run.

| Entry | Schedule |
|---|---|
| `refresh_movers` | every 15 min, 13:00-21:45 UTC (hour 13-21, minute */15), Mon-Fri |
| `weekly_movers` | Sunday 12:00 UTC |

### The 15-minute tick
- Refreshes the live lists while a market is open. Redis keys `home:movers:{us|tsx}:v1` hold the top 20; the homepage shows 10.
- Writes `movers/daily/{date}.parquet` once per market, between close + 30 min and close + 120 min, after the checks pass (at least 90% of the market's members with a quote dated that session, counted before the $2 floor and volume filters; under 1% of the kept rows beyond +/-50%). If the checks fail, the Sunday task fills the day from price parquets.

### The Sunday task
- Gap-fills the last 30 trading days per market from `stock_data/stock_prices/daily/{SYMBOL}_prices.parquet`.
- Rebuilds `movers/by_stock/{00..63}.parquet` and `_built.json` (last 365 + 14 days).

## Launch order

1. Grant the IAM write (below) and deploy.
2. Run `movers backfill --years 5` once in the api container. It writes the daily files, then rebuilds the by-stock files by itself (it prints "by-stock files rebuilt through {date}"); no separate `movers rebuild` is needed.
3. From then on the beat entries keep it current. Until `_built.json` exists the stock panel reads only the last 10 daily files.

## Commands

Run from `backend/` as `python manage.py movers ...`. On the server, run them in the api container; every `docker compose` command there needs `IMAGE_TAG` exported first:

```
cd /opt/fintank && export IMAGE_TAG=$(cat .image-tag) && docker compose exec -T api python manage.py movers backfill --years 5
```

To check the evening close, read the worker log (times are UTC; the close is written 30 to 120 minutes after the bell):

```
cd /opt/fintank && export IMAGE_TAG=$(cat .image-tag) && docker compose logs worker --since 5h | grep -i movers
```

Look for `'us': 'closed-written', 'tsx': 'closed-written'`.

- `backfill --years 5`: one-off history load, then the by-stock rebuild. Run it in the api container, not the worker (memory).
- `rebuild`: rebuild the `movers/by_stock/` shards and `_built.json`.
- `close --market us|tsx`: write the day's close by hand. Same evening only, after close + 30 min and before the next open.

## S3 (bucket `thetradingfloor`)

- `movers/daily/{date}.parquet`
- `movers/by_stock/{00..63}.parquet`, `movers/by_stock/_built.json`
- Source prices: `stock_data/stock_prices/daily/{SYMBOL}_prices.parquet`

IAM: the web server's IAM user needs `s3:PutObject` on `thetradingfloor/movers/*` (statement `WriteMovers` in `deploy/iam-django-policy.json`; apply it to the live user before the backfill). Reads are already allowed.

## Endpoints and caches

| Endpoint | Cache |
|---|---|
| `/api/movers/today/?market=` | `movers:dates`, `movers:latest:{market}` (5 min, cleared on write) |
| `/api/movers/day/?market=&date=` | `movers:day:{market}:{date}` (7 days) |
| `/api/movers/stock/<SYMBOL>/` | `movers:stock:{symbol}:{date}` (1 day) |

## Frontend

- Homepage section: US/TSX toggle, large/small caps, top 10.
- `/movers` page: top 20, browse by date.
- Stock page panel: "Biggest days, past year".
- Menu entry: "Biggest Movers".
