"""Django app config for the read-only ops dashboard backend."""

from django.apps import AppConfig


class OpsConfig(AppConfig):
    """App config for `ops`: GET /api/ops/snapshot and its collectors."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "ops"
