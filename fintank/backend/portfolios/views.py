"""Staff-only, read-only API over staged portfolio builds."""
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from . import local_store, store
from .permissions import IsFintankStaff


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
