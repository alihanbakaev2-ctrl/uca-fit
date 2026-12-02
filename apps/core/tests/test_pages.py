"""Smoke tests for the shell, tabs, and PWA endpoints."""

from __future__ import annotations

import pytest
from django.conf import settings
from django.core.management import call_command
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils.translation import activate, gettext

from accounts.models import User


def _sign_in(client, *, onboarded: bool = True) -> User:
    user = User.objects.create_user("member@uca.edu", password="password123")
    if onboarded:
        user.profile.onboarding_completed = True
        user.profile.save(update_fields=["onboarding_completed"])
    client.force_login(user)
    return user


@pytest.mark.django_db
def test_tabs_render_shell(client):
    _sign_in(client)
    pages = [
        ("core:home", "UCA Fit"),
        ("exercises:index", "Filters"),
        ("workouts:index", "No workouts yet"),
        ("workouts:active", "Offline ready"),
        ("tracking:progress", "Training progress"),
        ("accounts:profile", "Language"),
        ("gym:index", "Campus gyms"),
        ("achievements:index", "Badges and streaks"),
    ]
    for name, snippet in pages:
        response = client.get(reverse(name))
        assert response.status_code == 200
        assert b'id="bottom-nav"' in response.content
        assert b'class="dark"' in response.content
        assert b"x-data" in response.content
        assert snippet.encode() in response.content


@pytest.mark.django_db
def test_home_htmx_returns_partial(client):
    _sign_in(client)
    response = client.get(reverse("core:home"), headers={"HX-Request": "true"})
    assert response.status_code == 200
    assert b'id="bottom-nav"' not in response.content
    assert b"Open workouts" in response.content
    assert "HX-Request" in response.headers["Vary"]


@pytest.mark.django_db
def test_manifest_and_service_worker(client):
    manifest = client.get(reverse("core:manifest"))
    assert manifest.status_code == 200
    assert manifest["Content-Type"].startswith("application/manifest+json")
    payload = manifest.json()
    assert payload["name"] == "UCA Fit"
    assert payload["theme_color"] == "#0B3D91"
    assert payload["display"] == "standalone"

    worker = client.get(reverse("core:service_worker"))
    assert worker.status_code == 200
    assert worker["Content-Type"].startswith("application/javascript")
    assert worker["Service-Worker-Allowed"] == "/"
    assert b"/workouts/active/" in worker.content
    assert b"/workout/active/" in worker.content
    assert b"uca-fit-shell-v8" in worker.content
    assert b"exercise_videos" in worker.content
    assert b".mp4" in worker.content
    assert b".webm" in worker.content


@pytest.mark.django_db
def test_login_page_uses_app_shell(client):
    response = client.get(reverse("account_login"))
    assert response.status_code == 200
    assert b'id="bottom-nav"' in response.content
    assert b"auth-form" in response.content


@pytest.mark.django_db
def test_unknown_page_uses_shell(client):
    response = client.get("/not-a-real-page/")
    assert response.status_code == 404
    assert b"Go home" in response.content


@pytest.mark.django_db
def test_russian_navigation(client):
    _sign_in(client)
    switched = client.post(reverse("set_language"), {"language": "ru", "next": "/"})
    assert switched.status_code == 302
    response = client.get(reverse("core:home"))
    assert "Главная".encode() in response.content
    assert "Упражнения".encode() in response.content


def test_kyrgyz_is_ready_to_translate():
    codes = {code for code, _name in settings.LANGUAGES}
    assert {"en", "ru", "ky"} <= codes
    activate("ky")
    try:
        assert gettext("Offline ready") == "Offline ready"
    finally:
        activate("en")


def test_seed_command_is_a_placeholder(capsys):
    call_command("seed_demo")
    captured = capsys.readouterr()
    assert "No seed data yet" in captured.out


def test_skeleton_component_renders():
    html = render_to_string("components/skeleton.html")
    assert "animate-pulse" in html
