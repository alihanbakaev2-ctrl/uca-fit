"""Allauth hooks for campus accounts."""

from __future__ import annotations

from allauth.account.adapter import DefaultAccountAdapter
from django.conf import settings
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _


class AccountAdapter(DefaultAccountAdapter):
    """Restrict signup and email changes to ALLOWED_EMAIL_DOMAINS when it is set."""

    def clean_email(self, email: str) -> str:
        cleaned = super().clean_email(email).strip().lower()
        raw = str(getattr(settings, "ALLOWED_EMAIL_DOMAINS", "") or "")
        domains = {
            part.strip().lower().lstrip("@") for part in raw.split(",") if part.strip()
        }
        if not domains:
            return cleaned
        host = cleaned.rsplit("@", 1)[-1]
        if host not in domains:
            raise ValidationError(_("Use a university email."))
        return cleaned
