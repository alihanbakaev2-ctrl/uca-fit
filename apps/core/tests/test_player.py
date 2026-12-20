"""Player status: level, rank, and quests derived from finished sessions."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from core.choices import ExperienceLevel
from core.player import MIN_SET_TARGET, player_status, rank_for_level
from exercises.models import Exercise, ExerciseCategory, Muscle
from tracking.models import SessionSet, WorkoutSession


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


def _exercise(name):
    return Exercise.objects.create(
        name=name,
        primary_muscle=Muscle.CHEST,
        equipment_type="barbell",
        difficulty=ExperienceLevel.BEGINNER,
        category=ExerciseCategory.STRENGTH,
    )


def _session(user, ended, exercises, sets_each, *, warmups=0):
    session = WorkoutSession.objects.create(
        user=user, name="Lift", started_at=ended - timedelta(hours=1)
    )
    number = 0
    for exercise in exercises:
        for index in range(sets_each + warmups):
            number += 1
            SessionSet.objects.create(
                session=session,
                exercise=exercise,
                set_number=number,
                reps=8,
                weight_kg=Decimal("40"),
                is_warmup=index < warmups,
                completed_at=ended,
            )
    session.ended_at = ended
    session.save(update_fields=["ended_at"])
    return session


def _quests(status):
    return {quest.name: quest for quest in status["daily_quests"]}


@pytest.mark.django_db
def test_one_normal_workout_completes_every_daily_goal():
    user = User.objects.create_user("daily@uca.edu", password="password123")
    lifts = [_exercise(name) for name in ("Bench", "Row", "Squat")]
    _session(user, timezone.now(), lifts, 4, warmups=1)

    status = player_status(user)

    assert status["daily_done"]
    assert _quests(status)["Log working sets"].progress == 12
    assert _quests(status)["Train different exercises"].progress == 3


@pytest.mark.django_db
def test_set_goal_follows_recent_sessions_within_bounds():
    user = User.objects.create_user("target@uca.edu", password="password123")
    bench = _exercise("Bench")
    now = timezone.now()
    for days in (1, 2):
        _session(user, now - timedelta(days=days), [bench], 8)

    assert _quests(player_status(user))["Log working sets"].target == 8

    light = User.objects.create_user("light@uca.edu", password="password123")
    _session(light, now - timedelta(days=1), [bench], 2)
    assert _quests(player_status(light))["Log working sets"].target == MIN_SET_TARGET

    fresh = User.objects.create_user("fresh@uca.edu", password="password123")
    assert _quests(player_status(fresh))["Log working sets"].target == 12


@pytest.mark.django_db
def test_weekly_goal_counts_days_not_sessions():
    user = User.objects.create_user("weekly@uca.edu", password="password123")
    bench = _exercise("Bench")
    now = timezone.now()
    for minutes in (0, 2, 4):
        _session(user, now - timedelta(minutes=minutes), [bench], 3)

    status = player_status(user)

    assert status["weekly_quest"].progress == 1
    assert not status["weekly_quest"].done
