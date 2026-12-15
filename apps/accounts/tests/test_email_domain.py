"""University email domain restriction."""

from __future__ import annotations

import pytest
from django.core.exceptions import ValidationError
from django.test import override_settings
from django.urls import reverse

from accounts.adapter import AccountAdapter
from accounts.models import User

PASSWORD = "Campus-fit-2026"


def test_empty_domain_skips_the_check():
    with override_settings(ALLOWED_EMAIL_DOMAINS=""):
        assert AccountAdapter().clean_email("student@gmail.com") == "student@gmail.com"


def test_domain_must_match_exactly():
    adapter = AccountAdapter()
    with override_settings(ALLOWED_EMAIL_DOMAINS="@UCA.edu, alumni.uca.edu"):
        assert adapter.clean_email("Student@uca.edu") == "student@uca.edu"
        assert adapter.clean_email("grad@alumni.uca.edu") == "grad@alumni.uca.edu"
        with pytest.raises(ValidationError):
            adapter.clean_email("student@gmail.com")
        with pytest.raises(ValidationError):
            adapter.clean_email("student@notuca.edu")


@pytest.mark.django_db
def test_signup_rejects_other_domains(client):
    with override_settings(ALLOWED_EMAIL_DOMAINS="uca.edu"):
        response = client.post(
            reverse("account_signup"),
            {
                "email": "student@gmail.com",
                "password1": PASSWORD,
                "password2": PASSWORD,
            },
        )
    assert response.status_code == 200
    assert User.objects.filter(email="student@gmail.com").count() == 0
    assert b"university email" in response.content


@pytest.mark.django_db
def test_signup_accepts_the_configured_domain(client):
    with override_settings(ALLOWED_EMAIL_DOMAINS="uca.edu"):
        response = client.post(
            reverse("account_signup"),
            {
                "email": "student@uca.edu",
                "password1": PASSWORD,
                "password2": PASSWORD,
                "privacy_notice": "on",
            },
        )
    assert response.status_code == 302
    assert User.objects.filter(email="student@uca.edu").exists()
