"""Staff-only, read-only API over staged portfolio builds."""
import logging

from django.conf import settings
from django.core.cache import cache
from rest_framework import status
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import AuthenticationFailed, InvalidToken

from . import local_store, store, tiers
from .permissions import IsFintankStaff


logger = logging.getLogger(__name__)


@api_view(["GET"])
@permission_classes([IsFintankStaff])
def review_list(request):
    try:
        return Response({"builds": store.review_index()})
    except store.StoreUnavailable:
        return Response({"detail": "Unavailable."}, status=status.HTTP_503_SERVICE_UNAVAILABLE)


@api_view(["GET"])
@permission_classes([IsFintankStaff])
def review_build(request, pid, build_id):
    try:
        return Response(store.review_build(pid, build_id))
    except store.BuildNotFound:
        return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)
    except store.StoreUnavailable:
        return Response({"detail": "Unavailable."}, status=status.HTTP_503_SERVICE_UNAVAILABLE)


@api_view(["GET"])
@permission_classes([IsFintankStaff])
def diagnostics_list(request):
    return Response({"runs": local_store.diagnostics_index()})


@api_view(["GET"])
@permission_classes([IsFintankStaff])
def diagnostics_detail(request, run_id):
    try:
        return Response(local_store.diagnostics_view(run_id))
    except store.BuildNotFound:
        return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)


class OptionalJWTAuthentication(JWTAuthentication):
    """Honour a valid token, treat a bad one as anonymous (public pages never 401)."""

    def authenticate(self, request):
        try:
            return super().authenticate(request)
        except (InvalidToken, AuthenticationFailed):
            return None


LIST_CACHE_KEY = "portfolios:public:list:v1"
LIST_CACHE_TTL = 60
DETAIL_CACHE_TTL = 7 * 86400


def detail_cache_key(pid, version, tier):
    return f"portfolios:public:{pid}:{version}:{tier}:v1"


def _full_cagr(stats, ccy):
    try:
        return stats[ccy]["full"]["cagr"]
    except (KeyError, TypeError):
        return None


def _list_item(entry, files):
    summary = files.get("summary.json", {})
    performance = files.get("performance.json", {})
    bench_stats = (summary.get("benchmark") or {}).get("stats")
    return {
        "portfolio_id": entry.get("portfolio_id"),
        "name": entry.get("name"),
        "tagline": summary.get("tagline"),
        "as_of": entry.get("as_of"),
        "inception_date": entry.get("inception_date"),
        "headline": {
            ccy: {
                "cagr": _full_cagr(summary.get("stats"), ccy),
                "benchmark_cagr": _full_cagr(bench_stats, ccy),
                "one_year": tiers.one_year_return(performance, ccy),
            }
            for ccy in tiers.CURRENCIES
        },
    }


@api_view(["GET"])
@authentication_classes([OptionalJWTAuthentication])
@permission_classes([AllowAny])
def public_list(request):
    use_cache = not settings.DEBUG  # local builds change under us
    if use_cache:
        cached = cache.get(LIST_CACHE_KEY)
        if cached is not None:
            return Response({"tier": tier, "free_for_all": bool(settings.PORTFOLIOS_FREE_FOR_ALL), **cached})
    try:
        items = []
        for entry in store.live_index():
            try:
                items.append(_list_item(entry, store.live_build(entry["portfolio_id"])["files"]))
            except (store.BuildNotFound, store.StoreUnavailable, KeyError) as error:
                logger.warning("portfolios: skipping %r in public list: %r", entry, error)
    except store.StoreUnavailable:
        return Response({"detail": "Unavailable."}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
    body = {"portfolios": items}
    if use_cache:
        cache.set(LIST_CACHE_KEY, body, timeout=LIST_CACHE_TTL)
    return Response(body)


@api_view(["GET"])
@authentication_classes([OptionalJWTAuthentication])
@permission_classes([AllowAny])
def public_detail(request, pid):
    tier = tiers.viewer_tier(request.user)
    try:
        build = store.live_build(pid)
        entry = build["entry"]
        key = detail_cache_key(pid, entry.get("version"), tier)
        use_cache = not settings.DEBUG
        cached = cache.get(key) if use_cache else None
        if cached is None:
            cached = {"entry": entry, "files": tiers.cut(build["files"], tier)}
            if use_cache:
                cache.set(key, cached, timeout=DETAIL_CACHE_TTL)
    except store.BuildNotFound:
        return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)
    except store.StoreUnavailable:
        return Response({"detail": "Unavailable."}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
    return Response({"tier": tier, "free_for_all": bool(settings.PORTFOLIOS_FREE_FOR_ALL), **cached})
