from __future__ import annotations

from django.apps import AppConfig


class ManageConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "dashboard"
    verbose_name = "Manage"
