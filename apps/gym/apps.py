from __future__ import annotations

from django.apps import AppConfig


class GymConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "gym"
    verbose_name = "Gyms"
