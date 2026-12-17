"""Player status: level, rank, and quests derived from finished sessions."""

from __future__ import annotations

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from core.player import player_status, rank_for_level
from tracking.models import WorkoutSession


@pytest.mark.parametrize(
    ("level", "rank"),
    [(1, "E"), (4, "E"), (5, "D"), (10, "C"), (20, "B"), (35, "A"), (60, "S")],
)
def test_rank_for_level(level, rank):
    assert rank_for_level(level) == rank


@pytest.mark.django_db
def test_player_status_counts_finished_sessions_only():
    user = User.objects.create_user("player@uca.edu", password="password123")
    now = timezone.now()
    for days in (0, 1, 2, 3):
        WorkoutSession.objects.create(
            user=user,
            name="Push",
            started_at=now - timedelta(days=days, hours=1),
            ended_at=now - timedelta(days=days),
        )
    WorkoutSession.objects.create(user=user, name="Open", started_at=now)

    status = player_status(user)

    assert status["total_workouts"] == 4
    assert status["level"] == 2
    assert status["xp"] == 100
    assert status["rank"] == "E"
    assert status["daily_quests"][0].done


@pytest.mark.django_db
def test_home_shows_status_and_daily_quest(client):
    user = User.objects.create_user("home-status@uca.edu", password="password123")
    user.profile.onboarding_completed = True
    user.profile.save(update_fields=["onboarding_completed"])
    client.force_login(user)

    response = client.get(reverse("core:home"))

    assert response.status_code == 200
    assert b"Daily quest" in response.content
    assert response.context["player"]["level"] == 1
