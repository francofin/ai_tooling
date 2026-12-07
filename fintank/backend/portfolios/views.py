"""Staff-only, read-only API over staged portfolio builds."""
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from . import store
from .permissions import IsFintankStaff


@api_view(["GET"])
@permission_classes([IsFintankStaff])
def review_list(request):
    try:
        return Response({"builds": store.staging_index()})
    except store.StoreUnavailable:
        return Response({"detail": "Unavailable."}, status=status.HTTP_503_SERVICE_UNAVAILABLE)


@api_view(["GET"])
@permission_classes([IsFintankStaff])
def review_build(request, pid, build_id):
    try:
        return Response(store.staged_build(pid, build_id))
    except store.BuildNotFound:
        return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)
    except store.StoreUnavailable:
        return Response({"detail": "Unavailable."}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
