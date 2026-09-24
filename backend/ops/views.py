"""API views for the ops app."""

from rest_framework.authentication import SessionAuthentication
from rest_framework.response import Response
from rest_framework.views import APIView

from ops.permissions import IsStaffOrDebug
from ops.snapshot import get_cached_snapshot


class SnapshotView(APIView):
    """GET /api/ops/snapshot — read-only live-monitoring snapshot.

    Staff-session only, except when settings.DEBUG is True (see
    ops.permissions.IsStaffOrDebug). Never writes anything.
    """

    authentication_classes = [SessionAuthentication]
    permission_classes = [IsStaffOrDebug]

    def get(self, request):
        """Return the cached ops snapshot (see ops.snapshot.get_cached_snapshot)."""
        return Response(get_cached_snapshot())
