from __future__ import annotations

from django.apps import AppConfig


class TrackingConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "tracking"
    verbose_name = "Tracking"

    def ready(self) -> None:
        from tracking import signals  # noqa: F401
