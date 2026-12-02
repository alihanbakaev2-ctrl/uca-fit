from __future__ import annotations

from django.apps import AppConfig


class CoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "core"
    verbose_name = "Core"

    def ready(self) -> None:
        from django.contrib import admin

        admin.site.site_header = "UCA Fit Admin"
        admin.site.site_title = "UCA Fit Admin"
        admin.site.index_title = "UCA Fit Admin"
