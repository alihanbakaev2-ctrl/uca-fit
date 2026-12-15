"""Custom user model checks."""

from __future__ import annotations

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse


def test_project_user_logs_in_by_email():
    user = get_user_model()
    assert user._meta.label == "accounts.User"
    assert user.USERNAME_FIELD == "email"
    assert user._meta.get_field("email").unique is True


@pytest.mark.django_db
def test_failed_sign_in_shows_the_error(client):
    get_user_model().objects.create_user("member@uca.edu", password="Campus-fit-2026")
    response = client.post(
        reverse("account_login"),
        {"login": "member@uca.edu", "password": "wrong-password"},
    )
    assert response.status_code == 200
    assert b"not correct" in response.content
