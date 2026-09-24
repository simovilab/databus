"""URL routes for the ops app."""

from django.urls import path

from ops.views import SnapshotView

urlpatterns = [
    path("snapshot", SnapshotView.as_view(), name="ops-snapshot"),
]
