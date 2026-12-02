"""Local development settings."""

from __future__ import annotations

from .base import *  # noqa: F403

DEBUG = env.bool("DEBUG", default=True)
EMAIL_BACKEND = env(
    "EMAIL_BACKEND",
    default="django.core.mail.backends.console.EmailBackend",
)
