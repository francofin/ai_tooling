import logging
import re

from django.shortcuts import render, HttpResponseRedirect, get_object_or_404, redirect
from django.http import HttpResponse
from pytz import timezone
from requests import get
import boto3
import gzip
import json
from django.conf import settings
from .analyzer_utils.CorePerformanceTools import home_crypto_cache, home_etf_cache, economic_data_cache, json_safe, _load_cached_json
from utils.StockCalculations import GetData
from utils.safe_errors import client_safe_message, server_error_response
from django.core.cache import cache
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
import pandas as pd
from rest_framework import status, mixins, generics, viewsets, parsers
from django.core.paginator import Paginator, EmptyPage, PageNotAnInteger
from stockuploader.models import Stock, ETF, ProfileStock, Crypto
from rest_framework.response import Response
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from .serializers import StockSerializer
from rest_framework.pagination import PageNumberPagination

logger = logging.getLogger(__name__)

data_getter = GetData()

home_index_cache = "home:index_performance:v2"

@api_view(['GET'])
def get_all_stock_names_available(request):
    # Replace with new models just for stock names, not linked to user. 
    from .analyzer_utils.CorePerformanceTools import stock_name_cache
    data = cache.get(stock_name_cache)

    if data:
        payload = json.loads(gzip.decompress(data))
        return Response(payload,status=status.HTTP_200_OK)

    # fallback: try to load once even if market is closed
    from .analyzer_utils.CorePerformanceTools import get_all_stock_names
    data = get_all_stock_names()

    # Answer with what was just built (and cached). This used to call the view
    # again with the DRF request, which DRF rejects, so a cold cache was a 500.
    if data:
        return Response(data, status=status.HTTP_200_OK)

    return Response(
        {"detail": "Data temporarily unavailable"},
        status=503
    )

@api_view(['GET'])
def get_index_history_task(request, symbol):
    cache_key = f"home:index_chart:{symbol}:v1"

    def _decompress_and_respond(compressed):
        raw = gzip.decompress(compressed)
        data = json.loads(raw.decode("utf-8"))
        payload = data_getter.format_index_prices(data['data'])
        return Response({'data': payload, 'index_name': data['name']}, status=status.HTTP_200_OK)

    compressed = cache.get(cache_key)
    if compressed:
        try:
            return _decompress_and_respond(compressed)
        except Exception:
            pass

    try:
        from .analyzer_utils.CorePerformanceTools import refresh_index_chart
        # Only the requested chart: a cold cache costs one FMP call per card,
        # not a 15-call refresh per card (the Celery task refreshes them all).
        refresh_index_chart(symbol)
        compressed = cache.get(cache_key)
        if compressed:
            return _decompress_and_respond(compressed)
    except Exception as e:
        return server_error_response(logger, "get_index_history_task", e, key="error")

    return Response({"error": "Index data not found"}, status=status.HTTP_404_NOT_FOUND)


@api_view(['GET'])
def get_index_performance_task(request):  
    data = cache.get(home_index_cache)

    if data:
        payload = json.loads(gzip.decompress(data))
        return Response(payload,status=status.HTTP_200_OK)

    # fallback: try to load once even if market is closed
    from .analyzer_utils.CorePerformanceTools import get_index_performance
    data = get_index_performance()

    if data:
        return Response(data, status=200)

    return Response(
        {"detail": "Data temporarily unavailable"},
        status=503
    )

@api_view(['GET'])
def get_etf_performance_task(request):  
    data = cache.get(home_etf_cache)

    if data:
        payload = json.loads(gzip.decompress(data))
        return Response(payload,status=status.HTTP_200_OK)

    from .analyzer_utils.CorePerformanceTools import get_etf_performance
    data = get_etf_performance()

    if data:
        return Response(data, status=200)

    return Response(
        {"detail": "Data temporarily unavailable"},
        status=503
    )


@api_view(['GET'])
def get_crypto_performance_task(request):  
    data = cache.get(home_crypto_cache)

    if data:
        payload = json.loads(gzip.decompress(data))
        return Response(payload,status=status.HTTP_200_OK)

    from .analyzer_utils.CorePerformanceTools import get_crypto_performance
    data = get_crypto_performance()

    if data:
        return Response(data, status=200)

    return Response(
        {"detail": "Data temporarily unavailable"},
        status=503
    )

@api_view(['GET'])
def get_sector_industry_task(request, exchange):  
    cache_key = f"home:sector_performance:{exchange}:v1"
    try:
        compressed = cache.get(cache_key)
        if compressed:
            decompressed_data = json.loads(gzip.decompress(compressed))
            return Response(decompressed_data,status=status.HTTP_200_OK)
    except Exception:
        pass

    try:
        from .analyzer_utils.CorePerformanceTools import get_sector_performance_snapshot
        get_sector_performance_snapshot()
        compressed = cache.get(cache_key)
        if compressed:
            decompressed_data = json.loads(gzip.decompress(compressed))
            return Response(decompressed_data, status=status.HTTP_200_OK)
    except Exception as e:
        return server_error_response(logger, "get_sector_industry_task", e, key="error")

    return Response({"detail": "Data temporarily unavailable"}, status=503)


@api_view(['GET'])
def get_constituent_returns(request, universe):
    cache_key = f"home:universe_constituents_returns:{universe}:v1"
    
    try:
        compresssed = cache.get(cache_key)
        if compresssed:
            decompressed_data = json.loads(gzip.decompress(compresssed))
            universe_data = decompressed_data['universe_data']
            heat_map = decompressed_data['heat_map']
            payload = {
                'universe_data': universe_data,
                'heat_map': heat_map
            }
            return Response(payload,status=status.HTTP_200_OK)

    except Exception:
        pass

    try:
        from .analyzer_utils.CorePerformanceTools import get_universe_constituents_returns
        get_universe_constituents_returns()
        compresssed = cache.get(cache_key)
        if compresssed:
            decompressed_data = json.loads(gzip.decompress(compresssed))
            return Response(
                {
                    "universe_data": decompressed_data["universe_data"],
                    "heat_map": decompressed_data["heat_map"],
                },
                status=status.HTTP_200_OK,
            )
    except Exception as e:
        return server_error_response(logger, "get_constituent_returns", e, key="error")

    return Response({"detail": "Data temporarily unavailable"}, status=503)


@api_view(['GET'])
def get_economic_data_task(request):
    """Whole /capital-markets payload. The page pulls this in
    getServerSideProps, so every visit is a request -- it must never touch S3."""
    compressed = cache.get(economic_data_cache)

    if not compressed:
        # Cold cache: build it once, then fall through to the cached bytes.
        try:
            from .analyzer_utils.CorePerformanceTools import get_economic_data
            get_economic_data()
            compressed = cache.get(economic_data_cache)
        except Exception as e:
            return server_error_response(logger, "get_economic_data_task", e, status=status.HTTP_503_SERVICE_UNAVAILABLE)

    if not compressed:
        return Response({"detail": "Data temporarily unavailable"},
                        status=status.HTTP_503_SERVICE_UNAVAILABLE)

    # Unlike the other cached endpoints this one returns the stored bytes as the
    # response body rather than decompress -> json.loads -> DRF re-render: the
    # payload is ~2.7 MB of yield history and that round trip is pure waste on
    # every SSR request. Clients that advertise gzip (Next's fetch does) get the
    # cached blob verbatim.
    if 'gzip' in request.META.get('HTTP_ACCEPT_ENCODING', ''):
        response = HttpResponse(compressed, content_type='application/json')
        response['Content-Encoding'] = 'gzip'
        return response

    try:
        return HttpResponse(gzip.decompress(compressed), content_type='application/json')
    except Exception:
        return Response({"detail": "Data temporarily unavailable"},
                        status=status.HTTP_503_SERVICE_UNAVAILABLE)


@api_view(['GET'])
def get_universe_profiles_task(request, universe):
    from .analyzer_utils.CorePerformanceTools import UNIVERSE_PROFILE_SLUGS, UNIVERSE_PROFILES_CACHE_KEY
    if universe not in UNIVERSE_PROFILE_SLUGS:
        return Response({"error": f"Unknown universe '{universe}'"}, status=status.HTTP_400_BAD_REQUEST)

    cache_key = UNIVERSE_PROFILES_CACHE_KEY.format(universe=universe)

    try:
        compressed = cache.get(cache_key)
        if compressed:
            # _load_cached_json, not a bare json.loads: json.dumps writes NaN
            # without complaint and json.loads reads it straight back, so a blob
            # cached by the pre-fix writer stays poisoned for its full 24h TTL
            # and keeps 500ing the renderer. Normalising on the way out lets
            # those entries heal themselves instead of needing a manual flush.
            payload = _load_cached_json(compressed)
            return Response(payload, status=status.HTTP_200_OK)
    except Exception:
        pass

    try:
        from .analyzer_utils.CorePerformanceTools import get_universe_profiles
        data = get_universe_profiles(universe)
        return Response(data, status=status.HTTP_200_OK)
    except Exception as e:
        return server_error_response(logger, "get_universe_profiles_task", e, key="error")


@api_view(['GET'])
def get_company_profile(request, symbol):
    cache_key = "company:profiles:v1"

    try:
        compressed = cache.get(cache_key)
        if compressed:
            records = data_getter.file_decompressor(compressed)

            # Find matching symbol. ETF records carry NaN in the equity-only
            # fields (ceo, no_of_employees), which the DRF renderer rejects
            # after this view returns -- so every ETF 500'd here until the
            # payload was normalised.
            return Response(json_safe(records[symbol.upper()]), status=status.HTTP_200_OK)

    except Exception:
        pass

    # Fallback: refresh cache once
    try:
        from .analyzer_utils.CorePerformanceTools import get_company_profiles
        data = get_company_profiles()
        decompressed_profiles = data_getter.file_decompressor(data)
        return Response(json_safe(decompressed_profiles[symbol.upper()]), status=status.HTTP_200_OK)
    except KeyError:
        return Response({"detail": f"Symbol '{symbol}' not found"}, status=status.HTTP_404_NOT_FOUND)
    except Exception:
        pass

    return Response(
        {"detail": "Data temporarily unavailable"},
        status=status.HTTP_503_SERVICE_UNAVAILABLE
    )


@api_view(['GET'])
def get_stock_price_data(request, symbol):
    from .analyzer_utils.CorePerformanceTools import get_stock_price_data as _getter
    try:
        payload = _getter(symbol)
        return Response(payload, status=status.HTTP_200_OK)
    except Exception as e:
        return server_error_response(logger, "get_stock_price_data", e)


@api_view(['GET'])
def get_stock_long_profile(request, symbol):
    from .analyzer_utils.CorePerformanceTools import get_stock_long_profile as _getter
    try:
        record = _getter(symbol)
        return Response(record, status=status.HTTP_200_OK)
    except KeyError:
        return Response({"detail": f"Symbol '{symbol}' not found"}, status=status.HTTP_404_NOT_FOUND)
    except Exception as e:
        return server_error_response(logger, "get_stock_long_profile", e)


@api_view(['GET'])
def get_stock_quote(request, symbol):
    from .analyzer_utils.stock_quote import get_stock_quote as _getter, QuoteUnavailable
    try:
        payload = _getter(symbol)
        return Response(payload, status=status.HTTP_200_OK)
    except KeyError:
        return Response({"detail": f"No quote for '{symbol}'"}, status=status.HTTP_404_NOT_FOUND)
    except QuoteUnavailable as e:
        return Response({"detail": client_safe_message(e)}, status=status.HTTP_502_BAD_GATEWAY)
    except Exception as e:
        return server_error_response(logger, "get_stock_quote", e)


@api_view(['GET'])
def get_analyst_view(request, symbol):
    from .analyzer_utils.analyst_view import get_analyst_view as _getter, AnalystUnavailable
    try:
        payload = _getter(symbol)
        return Response(payload, status=status.HTTP_200_OK)
    except KeyError:
        return Response({"detail": f"No analyst data for '{symbol}'"}, status=status.HTTP_404_NOT_FOUND)
    except AnalystUnavailable as e:
        # Class name only: the cause's message can hold the FMP URL with the apikey.
        logger.warning("analyst view upstream failed for %s: %s", symbol, type(e.__cause__).__name__)
        return Response({"detail": client_safe_message(e)}, status=status.HTTP_502_BAD_GATEWAY)
    except Exception as e:
        return server_error_response(logger, "get_analyst_view", e)


@api_view(['GET'])
def get_analyst_quarterly(request, symbol):
    from .analyzer_utils.analyst_view import get_quarterly_estimates as _getter, AnalystUnavailable
    try:
        payload = _getter(symbol)
        return Response(payload, status=status.HTTP_200_OK)
    except KeyError:
        return Response({"detail": f"No analyst data for '{symbol}'"}, status=status.HTTP_404_NOT_FOUND)
    except AnalystUnavailable as e:
        logger.warning("analyst quarterly upstream failed for %s: %s", symbol, type(e.__cause__).__name__)
        return Response({"detail": client_safe_message(e)}, status=status.HTTP_502_BAD_GATEWAY)
    except Exception as e:
        return server_error_response(logger, "get_analyst_quarterly", e)


CALENDAR_WEEK_MAX_DAYS = 365


def _toronto_today():
    from datetime import datetime
    from zoneinfo import ZoneInfo
    return datetime.now(ZoneInfo("America/Toronto")).date()


def _earnings_response(request, getter_name, *args):
    from .analyzer_utils import earnings_hub
    try:
        return Response(getattr(earnings_hub, getter_name)(*args), status=status.HTTP_200_OK)
    except KeyError:
        return Response({"detail": "No earnings notes found"}, status=status.HTTP_404_NOT_FOUND)
    except earnings_hub.NotesUnavailable as e:
        # Class name only: the cause's message can hold the FMP URL with the apikey.
        logger.warning("earnings %s upstream failed: %s", getter_name, type(e.__cause__).__name__)
        return Response({"detail": client_safe_message(e)}, status=status.HTTP_502_BAD_GATEWAY)
    except Exception as e:
        return server_error_response(logger, getter_name, e)


@api_view(['GET'])
def get_earnings_calendar(request):
    from datetime import date
    today = _toronto_today()
    raw = request.query_params.get("week")
    if raw:
        try:
            week = date.fromisoformat(raw)
        except ValueError:
            return Response({"detail": "week must be YYYY-MM-DD"}, status=status.HTTP_400_BAD_REQUEST)
        # Bounded: far dates are never useful, each one is an FMP call and a
        # cache entry, and the year ends would overflow the Monday-Friday maths.
        if abs((week - today).days) > CALENDAR_WEEK_MAX_DAYS:
            return Response({"detail": "week must be within a year of today"},
                            status=status.HTTP_400_BAD_REQUEST)
    else:
        week = today
    return _earnings_response(request, "get_earnings_calendar", week)


@api_view(['GET'])
def get_earnings_notes(request, symbol):
    return _earnings_response(request, "get_note_index", symbol)


@api_view(['GET'])
def get_earnings_note_cards(request):
    """Every company with a live earnings note, one card each."""
    return _earnings_response(request, "get_note_cards")


@api_view(['GET'])
def get_earnings_note(request, symbol, quarter):
    return _earnings_response(request, "get_note", symbol, quarter)


def _fund_response(request, symbol=None):
    from .analyzer_utils import fund_finder
    try:
        params = request.query_params
        if symbol is not None:
            if "," in symbol:
                raise fund_finder.BadQuery("one symbol only")
            params = {"include": symbol, "listed": params.get("listed")}
        # The stock-page shortcut builds params without "leveraged": never shown there.
        include, exclude, listed, leveraged = fund_finder.parse_query(params)
        limit = fund_finder.HOLDING_LIMIT if symbol is not None else fund_finder.DEFAULT_LIMIT
        payload = fund_finder.find_funds(include, exclude, listed, limit, leveraged)
        return Response(payload, status=status.HTTP_200_OK)
    except fund_finder.BadQuery as e:
        return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)
    except fund_finder.FundsUnavailable as e:
        logger.warning("fund finder upstream failed: %s", type(e.__cause__).__name__)
        return Response({"detail": fund_finder.UNAVAILABLE}, status=status.HTTP_502_BAD_GATEWAY)
    except Exception as e:
        return server_error_response(logger, "fund_finder", e)


@api_view(['GET'])
def get_fund_finder(request):
    return _fund_response(request)


@api_view(['GET'])
def get_fund_symbols(request):
    """Symbols and names for the Fund Finder search box."""
    from .analyzer_utils import fund_finder
    try:
        return Response({"symbols": fund_finder.symbol_list()}, status=status.HTTP_200_OK)
    except fund_finder.FundsUnavailable as e:
        logger.warning("fund symbols upstream failed: %s", type(e.__cause__).__name__)
        return Response({"detail": fund_finder.UNAVAILABLE}, status=status.HTTP_502_BAD_GATEWAY)
    except Exception as e:
        return server_error_response(logger, "fund_symbols", e)


@api_view(['GET'])
def get_funds_holding(request, symbol):
    return _fund_response(request, symbol)


@api_view(['GET'])
def get_stock_price_data_monthly(request, symbol):
    from .analyzer_utils.CorePerformanceTools import get_stock_price_data_monthly as _getter
    try:
        payload = _getter(symbol)
        return Response(payload, status=status.HTTP_200_OK)
    except Exception as e:
        return server_error_response(logger, "get_stock_price_data_monthly", e)


@api_view(['GET'])
def get_financial_statements(request, symbol, universe, statement_type):
    from .analyzer_utils.CorePerformanceTools import get_financial_statements as _getter, VALID_UNIVERSES, VALID_STATEMENT_TYPES
    if universe not in VALID_UNIVERSES:
        return Response({"detail": f"Unknown universe '{universe}'"}, status=status.HTTP_400_BAD_REQUEST)
    if statement_type not in VALID_STATEMENT_TYPES:
        return Response({"detail": f"Unknown statement_type '{statement_type}'"}, status=status.HTTP_400_BAD_REQUEST)
    try:
        payload = _getter(symbol, universe, statement_type)
        return Response(payload, status=status.HTTP_200_OK)
    except KeyError as e:
        return Response({"detail": client_safe_message(e)}, status=status.HTTP_404_NOT_FOUND)
    except Exception as e:
        return server_error_response(logger, "get_financial_statements", e)


@api_view(['GET'])
def get_financial_statements_auto(request, symbol, statement_type):
    """Statements without an explicit universe -- the backend resolves it."""
    from .analyzer_utils.CorePerformanceTools import get_financial_statements_resolved as _getter, VALID_STATEMENT_TYPES
    from .analyzer_utils.universe_lookup import UniverseIndexUnavailable
    if statement_type not in VALID_STATEMENT_TYPES:
        return Response({"detail": f"Unknown statement_type '{statement_type}'"}, status=status.HTTP_400_BAD_REQUEST)
    try:
        payload = _getter(symbol, statement_type)
        return Response(payload, status=status.HTTP_200_OK)
    except UniverseIndexUnavailable as e:
        return Response({"detail": client_safe_message(e)}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
    except KeyError as e:
        return Response({"detail": client_safe_message(e)}, status=status.HTTP_404_NOT_FOUND)
    except Exception as e:
        return server_error_response(logger, "get_financial_statements_auto", e)


@api_view(['GET'])
def get_index_page_series(request, slug):
    """Headline price series + moving averages for /indexes/<slug>.

    Also carries the curated peer list, so the frontend never hardcodes
    comparison indexes again.
    """
    from .analyzer_utils.index_tools import get_index_series as _getter
    try:
        payload = _getter(
            slug,
            frequency=request.GET.get('frequency', 'daily'),
            years=request.GET.get('years', 5),
        )
        return Response(payload, status=status.HTTP_200_OK)
    except KeyError as e:
        return Response({"detail": client_safe_message(e)}, status=status.HTTP_404_NOT_FOUND)
    except (ValueError, TypeError) as e:
        return Response({"detail": client_safe_message(e)}, status=status.HTTP_400_BAD_REQUEST)
    except Exception as e:
        return server_error_response(logger, "get_index_page_series", e)


@api_view(['GET'])
def get_index_page_comparison(request, slug, peer_key):
    """One index against one peer -- replaces getcomparisondatapackone..five."""
    from .analyzer_utils.index_tools import get_index_comparison as _getter
    try:
        payload = _getter(slug, peer_key, years=request.GET.get('years', 5))
        return Response(payload, status=status.HTTP_200_OK)
    except KeyError as e:
        return Response({"detail": client_safe_message(e)}, status=status.HTTP_404_NOT_FOUND)
    except (ValueError, TypeError) as e:
        return Response({"detail": client_safe_message(e)}, status=status.HTTP_400_BAD_REQUEST)
    except Exception as e:
        return server_error_response(logger, "get_index_page_comparison", e)


@api_view(['GET'])
def get_index_page_risk(request, slug):
    """Constituent contribution to index volatility and to period return."""
    from .analyzer_utils.index_tools import get_index_risk as _getter
    try:
        payload = _getter(slug, limit=request.GET.get('limit', 20))
        return Response(payload, status=status.HTTP_200_OK)
    except KeyError as e:
        return Response({"detail": client_safe_message(e)}, status=status.HTTP_404_NOT_FOUND)
    except (ValueError, TypeError) as e:
        return Response({"detail": client_safe_message(e)}, status=status.HTTP_400_BAD_REQUEST)
    except Exception as e:
        return server_error_response(logger, "get_index_page_risk", e)


@api_view(['GET'])
def get_index_page_sector_contribution(request, slug):
    """Sector contribution to index return, and constituent breadth, by window."""
    from .analyzer_utils.index_tools import get_index_sector_contribution as _getter
    try:
        payload = _getter(slug)
        return Response(payload, status=status.HTTP_200_OK)
    except KeyError as e:
        return Response({"detail": client_safe_message(e)}, status=status.HTTP_404_NOT_FOUND)
    except (ValueError, TypeError) as e:
        return Response({"detail": client_safe_message(e)}, status=status.HTTP_400_BAD_REQUEST)
    except Exception as e:
        return server_error_response(logger, "get_index_page_sector_contribution", e)


@api_view(['GET'])
def get_index_page_quotes(request, slug):
    """Constituent quotes -- movers panel and PE-ranked valuation table."""
    from .analyzer_utils.index_tools import get_index_quotes as _getter
    try:
        payload = _getter(slug)
        return Response(payload, status=status.HTTP_200_OK)
    except KeyError as e:
        return Response({"detail": client_safe_message(e)}, status=status.HTTP_404_NOT_FOUND)
    except Exception as e:
        return server_error_response(logger, "get_index_page_quotes", e)


@api_view(['GET'])
def get_stock_quintiles_task(request, frequency, universe):
    """Factor decile performance for one index list at one frequency."""
    from .analyzer_utils.factor_tools import get_factor_ranks as _getter
    try:
        payload = _getter(frequency, universe)
        return Response(payload, status=status.HTTP_200_OK)
    except KeyError as e:
        return Response({"detail": client_safe_message(e)}, status=status.HTTP_404_NOT_FOUND)
    except (ValueError, TypeError) as e:
        return Response({"detail": client_safe_message(e)}, status=status.HTTP_400_BAD_REQUEST)
    except Exception as e:
        return server_error_response(logger, "get_stock_quintiles_task", e)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_watchlist_performance(request, symbol):
    """Price series and period returns for one stock on the caller's watchlist.

    Adds no upstream API calls. The daily series comes from
    CorePerformanceTools.get_stock_price_data, which is already backed by the S3
    parquet and a 24h per-symbol Redis entry, so a symbol held by many users is
    still one read per day. See
    docs/superpowers/plans/2026-08-22-watchlist-performance.md.

    Scoped to the requesting user's watchlist rather than accepting any symbol:
    without that check this would be an unauthenticated-equivalent route to
    precomputed stats for the whole universe.
    """
    from .analyzer_utils.CorePerformanceTools import get_stock_price_data as _prices
    from .analyzer_utils.watchlist_performance import period_returns, since_added_return
    from .analyzer_utils.market_hours import get_effective_market_date

    entry = (
        ProfileStock.objects
        .filter(user=request.user, stock__symbol__iexact=symbol, stock__isnull=False)
        .select_related('stock')
        .first()
    )
    if entry is None:
        return Response(
            {"detail": f"'{symbol}' is not on your watchlist."},
            status=status.HTTP_404_NOT_FOUND,
        )

    try:
        payload = _prices(entry.stock.symbol)
    except Exception:
        # A symbol with no parquet in the bucket is an expected gap, not a fault.
        return Response(
            {"detail": f"No price history available for '{entry.stock.symbol}'."},
            status=status.HTTP_404_NOT_FOUND,
        )

    dates = payload.get('dates') or []
    prices = (payload.get('series') or {}).get('adjClose') or []

    if not dates or not prices:
        return Response(
            {"detail": f"No price history available for '{entry.stock.symbol}'."},
            status=status.HTTP_404_NOT_FOUND,
        )

    # The period figures depend only on the symbol and the trading day, so they
    # are cached per symbol rather than per user -- the arithmetic runs once a
    # day however many watchlists hold it.
    try:
        market_date = get_effective_market_date()
    except Exception:
        market_date = date.today()

    periods_key = f"watchlist:perf:{entry.stock.symbol.upper()}:{market_date}:v1"
    periods = cache.get(periods_key)
    if periods is None:
        periods = period_returns(dates, prices)
        cache.set(periods_key, periods, timeout=86400)

    # Depends on this user's own date_added, so it is computed per request. It is
    # a binary search and a division over data already in hand.
    since_added = since_added_return(dates, prices, entry.date_added)

    return Response(
        json_safe({
            "symbol": entry.stock.symbol,
            "name": entry.stock.name,
            "date_added": entry.date_added,
            "dates": dates,
            "prices": prices,
            "periods": periods,
            "since_added": since_added,
        }),
        status=status.HTTP_200_OK,
    )


@api_view(['GET'])
def get_technicals(request, symbol):
    """Candles, volume and technical indicators for one symbol.

    Replaces the five endpoints build-comparison.js was written against, none
    of which ever existed in a urls.py. Those were one billed FMP call per
    indicator; this is one cached parquet read per symbol and no FMP call.

    `indicators` is optional: omitting it returns candles and volume alone, so
    a freshly added ticker renders its price chart before anything is toggled.

    Status split copied from get_index_page_series above -- not from
    get_stock_price_data, which is a blanket 500.
    """
    from .analyzer_utils.technicals import get_technicals as _getter
    try:
        payload = _getter(symbol, request.GET.get('indicators'))
        return Response(payload, status=status.HTTP_200_OK)
    except KeyError as e:
        # str(KeyError('msg')) is "'msg'" -- args[0] avoids shipping the quotes.
        detail = client_safe_message(e.args[0] if e.args else e)
        return Response({"detail": detail}, status=status.HTTP_404_NOT_FOUND)
    except (ValueError, TypeError) as e:
        return Response({"detail": client_safe_message(e)}, status=status.HTTP_400_BAD_REQUEST)
    except Exception as e:
        return server_error_response(logger, "get_technicals", e)


# ---- Market movers: read-only; they read S3 and the Redis live cache, never FMP ----

MOVERS_MARKETS = ("us", "tsx")
MOVERS_UNAVAILABLE = "Movers are temporarily unavailable."
MOVERS_ITEM_KEYS = ("symbol", "name", "market", "size", "close", "prev_close", "change_pct", "volume",
                    "rank_gain", "rank_loss")
MOVERS_DAY_TTL = 7 * 24 * 3600
MOVERS_STOCK_TTL = 24 * 3600
MOVERS_STOCK_DAYS = 365
# Uncached backwards scans over daily files stop after this many (a missing day is rare; a market
# absent for longer is an outage, not something to search the whole year for on a request).
MOVERS_LOOKBACK_FILES = 10
MOVERS_SYMBOL_RE = re.compile(r"^[A-Z0-9][A-Z0-9.\-]{0,19}$")
MOVERS_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class _MoversBadRequest(Exception):
    pass


def _today():
    return datetime.now(ZoneInfo("America/Toronto")).date()


def _movers_clean(value, integer=False):
    if value is None or pd.isna(value):
        return None
    if hasattr(value, "item"):
        value = value.item()
    return int(value) if integer else value


def _movers_items(df, market):
    """The market's daily-file rows as plain JSON-safe dicts (NaN -> None), same keys as the live payload."""
    items = []
    for rec in df[df["market"] == market].to_dict("records"):
        item = {k: _movers_clean(rec.get(k), integer=k.startswith("rank_")) for k in MOVERS_ITEM_KEYS}
        if item["change_pct"] is not None:
            items.append(item)
    return items


def _movers_market(request):
    market = request.query_params.get("market", "us")
    if market not in MOVERS_MARKETS:
        raise _MoversBadRequest("market must be us or tsx.")
    return market


def _movers_has_rows(df, market):
    return df is not None and bool((df["market"] == market).any())


def _movers_latest(market, dates, live):
    """Latest of the live session date and the latest daily file with the market's rows.

    The file-derived part is cached for movers_store.LATEST_TTL (write_daily_market clears it)."""
    from .analyzer_utils.movers_store import LATEST_TTL, latest_key, read_daily
    cached = cache.get(latest_key(market))
    if cached is None:
        cached = ""
        for day in reversed(dates[-MOVERS_LOOKBACK_FILES:]):
            if _movers_has_rows(read_daily(day), market):
                cached = day.isoformat()
                break
        cache.set(latest_key(market), cached, timeout=LATEST_TTL)
    candidates = [date.fromisoformat(d) for d in (cached, live["session_date"] if live else None) if d]
    return max(candidates, default=None)


def _movers_top_home(lists):
    from .analyzer_utils.movers_core import TOP_HOME
    return {size: {k: v[:TOP_HOME] for k, v in sides.items()} for size, sides in lists.items()}


def _movers_error(exc, name):
    from .analyzer_utils.movers_store import MoversUnavailable
    if isinstance(exc, _MoversBadRequest):
        return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
    if isinstance(exc, MoversUnavailable):
        logger.warning("%s: storage unavailable: %s", name, type(exc.__cause__).__name__)
        return Response({"detail": MOVERS_UNAVAILABLE}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
    return server_error_response(logger, name, exc)


@api_view(['GET'])
def get_movers_today(request):
    from .analyzer_utils import movers_store as store
    from .analyzer_utils.movers_core import TOP_HOME, top_lists
    try:
        market = _movers_market(request)
        live = store.get_live(market)
        if live is not None:
            return Response(dict(live, lists=_movers_top_home(live["lists"])), status=status.HTTP_200_OK)
        for day in reversed(store.daily_dates()[-MOVERS_LOOKBACK_FILES:]):
            df = store.read_daily(day)
            if _movers_has_rows(df, market):
                payload = {"market": market, "session_date": day.isoformat(), "as_of": None,
                           "is_open": False, "lists": top_lists(_movers_items(df, market), TOP_HOME)}
                return Response(payload, status=status.HTTP_200_OK)
        return Response({"detail": MOVERS_UNAVAILABLE}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
    except Exception as e:
        return _movers_error(e, "movers_today")


@api_view(['GET'])
def get_movers_day(request):
    from .analyzer_utils import movers_store as store
    from .analyzer_utils.market_hours import next_trading_day, previous_trading_day
    from .analyzer_utils.movers_core import TOP_DAY, top_lists
    try:
        market = _movers_market(request)
        raw = request.query_params.get("date")
        day = None
        if raw is not None:
            try:
                if not MOVERS_DATE_RE.match(raw):
                    raise ValueError
                day = date.fromisoformat(raw)
            except ValueError:
                raise _MoversBadRequest("date must be a valid YYYY-MM-DD.")
            if day > _today():
                raise _MoversBadRequest("date cannot be in the future.")
        live = store.get_live(market)
        dates = store.daily_dates()
        latest = _movers_latest(market, dates, live)
        if day is None:
            day = latest
        if day is None:
            return Response({"detail": "No data for this day."}, status=status.HTTP_404_NOT_FOUND)

        def neighbours():
            try:
                prev = previous_trading_day(market, day)
                nxt = next_trading_day(market, day)
            except RuntimeError:
                return None, None
            return prev.isoformat(), (nxt.isoformat() if latest is not None and nxt <= latest else None)

        cache_key = f"movers:day:{market}:{day.isoformat()}"
        cached = cache.get(cache_key) if day < _today() else None
        if cached is not None:
            prev, nxt = neighbours()
            return Response(dict(cached, prev=prev, next=nxt), status=status.HTTP_200_OK)

        df = store.read_daily(day) if day in dates else None
        if _movers_has_rows(df, market):
            source = df.loc[df["market"] == market, "source"].iloc[0]
            body = {"market": market, "date": day.isoformat(),
                    "source": None if pd.isna(source) else str(source),
                    "is_open": False, "as_of": None,
                    "lists": top_lists(_movers_items(df, market), TOP_DAY)}
            if day < _today():
                cache.set(cache_key, body, timeout=MOVERS_DAY_TTL)
        elif live is not None and live["session_date"] == day.isoformat():
            # Intraday lists: is_open and as_of let the page say "Updated hh:mm ET", not "Close".
            body = {"market": market, "date": day.isoformat(), "source": "live",
                    "is_open": bool(live.get("is_open")), "as_of": live.get("as_of"), "lists": live["lists"]}
        else:
            return Response({"detail": "No data for this day."}, status=status.HTTP_404_NOT_FOUND)
        prev, nxt = neighbours()
        return Response(dict(body, prev=prev, next=nxt), status=status.HTTP_200_OK)
    except Exception as e:
        return _movers_error(e, "movers_day")


@api_view(['GET'])
def get_movers_stock(request, symbol):
    from .analyzer_utils import movers_store as store
    from .analyzer_utils.movers_core import TOP_STOCK, biggest_days
    from .analyzer_utils.movers_jobs import load_universe
    try:
        symbol = symbol.upper()
        if not MOVERS_SYMBOL_RE.match(symbol):
            raise _MoversBadRequest("Invalid symbol.")
        member = load_universe(_today()).get(symbol)
        if member is None:
            return Response({"detail": "No data for this stock."}, status=status.HTTP_404_NOT_FOUND)
        dates = store.daily_dates()
        cache_key = f"movers:stock:{symbol}:{dates[-1].isoformat() if dates else 'none'}"
        cached = cache.get(cache_key)
        if cached is not None:
            return Response(cached, status=status.HTTP_200_OK)

        cutoff = (_today() - timedelta(days=MOVERS_STOCK_DAYS)).isoformat()
        built = store.built_through()
        rows = []
        history = store.read_by_stock(symbol)
        for rec in history.to_dict("records"):
            rows.append({"date": str(rec["date"]), "change_pct": _movers_clean(rec["change_pct"]),
                         "close": _movers_clean(rec["close"])})
        # Daily files past the by-stock build; without a build marker only the last few, not a year of files.
        recent = dates[-MOVERS_LOOKBACK_FILES:] if built is None else [d for d in dates if d > built]
        for day in recent:
            if day.isoformat() < cutoff:
                continue
            df = store.read_daily(day)
            if df is None:
                continue
            for rec in df[df["symbol"] == symbol].to_dict("records"):
                rows.append({"date": day.isoformat(), "change_pct": _movers_clean(rec["change_pct"]),
                             "close": _movers_clean(rec["close"])})
        # One row per date: during a rebuild a day can be in the by-stock file and past built_through.
        rows = list({r["date"]: r for r in rows if r["change_pct"] is not None and r["date"] >= cutoff}.values())
        through = max([d for d in (built, dates[-1] if dates else None) if d is not None], default=None)
        body = dict(biggest_days(rows, TOP_STOCK), symbol=symbol, market=member["market"],
                    through=through.isoformat() if through else None)
        cache.set(cache_key, body, timeout=MOVERS_STOCK_TTL)
        return Response(body, status=status.HTTP_200_OK)
    except Exception as e:
        return _movers_error(e, "movers_stock")
