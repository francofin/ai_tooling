from django.http import Http404
from rest_framework.permissions import BasePermission


class IsFintankStaff(BasePermission):
    """Staff only. Everyone else gets a 404 so the route's existence isn't revealed."""

    def has_permission(self, request, view):
        user = request.user
        if (
            user
            and user.is_authenticated
            and user.is_active
            and (user.is_staff or user.is_superuser)
        ):
            return True
        raise Http404
