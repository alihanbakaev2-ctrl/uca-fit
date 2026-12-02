"""Custom user model checks."""

from __future__ import annotations

from django.contrib.auth import get_user_model


def test_project_user_logs_in_by_email():
    user = get_user_model()
    assert user._meta.label == "accounts.User"
    assert user.USERNAME_FIELD == "email"
    assert user._meta.get_field("email").unique is True
