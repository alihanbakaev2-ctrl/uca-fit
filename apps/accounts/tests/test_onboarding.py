"""Onboarding gate and the five-step wizard."""

from __future__ import annotations

import pytest
from django.urls import reverse

from accounts.models import User
from tracking.models import BodyMetric
from workouts.models import Program, UserProgram


def _official_programs() -> None:
    Program.objects.create(
        name="Beginner 4-Week Full Body",
        weeks=4,
        days_per_week=3,
        level="beginner",
        goal="general",
        is_official=True,
    )
    Program.objects.create(
        name="Push Pull Legs 8-Week",
        weeks=8,
        days_per_week=6,
        level="intermediate",
        goal="muscle",
        is_official=True,
    )
    Program.objects.create(
        name="Upper/Lower Strength 6-Week",
        weeks=6,
        days_per_week=4,
        level="intermediate",
        goal="strength",
        is_official=True,
        description="Four strength days.",
    )


@pytest.mark.django_db
def test_anonymous_app_pages_require_login(client):
    response = client.get(reverse("core:home"))
    assert response.status_code == 302
    assert reverse("account_login") in response["Location"]


@pytest.mark.django_db
def test_anonymous_onboarding_requires_login(client):
    response = client.get(reverse("accounts:onboarding"))
    assert response.status_code == 302
    assert reverse("account_login") in response["Location"]


@pytest.mark.django_db
def test_incomplete_profile_is_sent_to_onboarding(client):
    user = User.objects.create_user("new@uca.edu", password="password123")
    client.force_login(user)

    home = client.get(reverse("core:home"))
    assert home.status_code == 302
    assert home["Location"].endswith("/onboarding/")

    partial = client.get(reverse("core:home"), headers={"HX-Request": "true"})
    assert partial.status_code == 204
    assert partial["HX-Redirect"].endswith("/onboarding/")

    wizard = client.get(reverse("accounts:onboarding"))
    assert wizard.status_code == 200
    assert b"About you" in wizard.content
    assert b'id="bottom-nav"' not in wizard.content
    assert b'role="progressbar"' in wizard.content


@pytest.mark.django_db
def test_wizard_saves_answers_and_starts_the_program(client):
    _official_programs()
    user = User.objects.create_user("lifter@uca.edu", password="password123")
    client.force_login(user)

    first = client.post(
        reverse("accounts:onboarding_step", args=[1]),
        {"full_name": "Aida Kim", "faculty": "Computer Science"},
        headers={"HX-Request": "true"},
    )
    assert first.status_code == 200
    assert b"What is your goal?" in first.content
    assert b'id="bottom-nav"' not in first.content

    client.post(
        reverse("accounts:onboarding_step", args=[2]),
        {"goal": "strength"},
    )
    client.post(
        reverse("accounts:onboarding_step", args=[3]),
        {"experience": "intermediate"},
    )
    client.post(
        reverse("accounts:onboarding_step", args=[4]),
        {"days_per_week": 4, "session_length_min": 60},
    )
    body = client.post(
        reverse("accounts:onboarding_step", args=[5]),
        {"height_cm": 170, "weight_kg": "70.5"},
    )
    assert body.status_code == 302
    recommendation = client.get(body["Location"])
    assert b"Upper/Lower Strength 6-Week" in recommendation.content
    assert b"Start this program" in recommendation.content

    started = client.post(reverse("accounts:onboarding_start"))
    assert started.status_code == 302
    user.profile.refresh_from_db()
    assert user.profile.onboarding_completed is True
    assert user.profile.full_name == "Aida Kim"
    assert user.profile.height_cm == 170
    assert UserProgram.objects.filter(
        user=user,
        program__name="Upper/Lower Strength 6-Week",
        status="active",
    ).exists()
    assert BodyMetric.objects.filter(user=user, weight_kg="70.5").exists()

    home = client.get(reverse("core:home"))
    assert home.status_code == 200
