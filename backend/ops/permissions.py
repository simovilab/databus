"""DRF permission classes for the ops app."""

from django.conf import settings
from rest_framework.permissions import BasePermission


class IsStaffOrDebug(BasePermission):
    """Allow Django staff sessions, or anyone at all when settings.DEBUG is True.

    Unauthenticated / non-staff requests are refused with DRF's standard
    403 JSON body ({"detail": "..."}).
    """

    message = "Staff access required."

    def has_permission(self, request, view) -> bool:
        """True for staff sessions, or any request when settings.DEBUG is True."""
        if settings.DEBUG:
            return True
        user = getattr(request, "user", None)
        return bool(user and user.is_authenticated and user.is_staff)
