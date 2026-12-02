"""Finishing a workout awards each badge once."""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from django.core.cache import cache
from django.utils import timezone

from accounts.models import User
from achievements.fixtures.catalog import ACHIEVEMENTS
from achievements.models import Achievement, UserAchievement
from achievements.services import award_cache_key
from core.choices import ExperienceLevel
from exercises.models import Exercise, ExerciseCategory, Muscle
from tracking.models import SessionSet, WorkoutSession

BISHKEK = ZoneInfo("Asia/Bishkek")


def _user() -> User:
    return User.objects.create_user("awards@uca.edu", password="password123")


def _catalog() -> None:
    for row in ACHIEVEMENTS:
        Achievement.objects.update_or_create(key=row["key"], defaults=row)


def _finish(user, *, started: datetime, name: str = "Session") -> WorkoutSession:
    session = WorkoutSession.objects.create(
        user=user,
        name=name,
        started_at=started,
        ended_at=None,
    )
    session.ended_at = started + timedelta(minutes=40)
    session.save(update_fields=["ended_at"])
    return session


@pytest.mark.django_db
def test_finishing_a_workout_awards_first_workout_once():
    cache.clear()
    user = _user()
    _catalog()
    started = datetime(2026, 11, 30, 7, 30, tzinfo=BISHKEK)

    _finish(user, started=started)
    keys = set(
        UserAchievement.objects.filter(user=user).values_list(
            "achievement__key", flat=True
        )
    )
    assert "first-workout" in keys
    assert "early-bird" in keys
    pending = cache.get(award_cache_key(user.pk))
    assert {item["name"] for item in pending} == {"First Workout", "Early Bird"}

    _finish(user, started=started + timedelta(days=1), name="Next")
    assert (
        UserAchievement.objects.filter(
            user=user, achievement__key="first-workout"
        ).count()
        == 1
    )


@pytest.mark.django_db
def test_a_personal_record_awards_the_pr_badge():
    user = _user()
    _catalog()
    exercise = Exercise.objects.create(
        name="Squat",
        primary_muscle=Muscle.QUADRICEPS,
        equipment_type="barbell",
        difficulty=ExperienceLevel.BEGINNER,
        category=ExerciseCategory.STRENGTH,
    )
    started = timezone.now()
    session = WorkoutSession.objects.create(user=user, name="Legs", started_at=started)
    SessionSet.objects.create(
        session=session,
        exercise=exercise,
        set_number=1,
        reps=5,
        weight_kg=Decimal("80"),
        completed_at=started,
    )
    session.ended_at = started + timedelta(minutes=30)
    session.save(update_fields=["ended_at"])

    keys = set(
        UserAchievement.objects.filter(user=user).values_list(
            "achievement__key", flat=True
        )
    )
    assert "first-workout" in keys
    assert "first-pr" in keys


@pytest.mark.django_db
def test_night_start_uses_bishkek_clock():
    user = _user()
    _catalog()
    # 15:30 UTC is 21:30 in Bishkek, which counts as a night session.
    started = datetime(2026, 11, 30, 15, 30, tzinfo=ZoneInfo("UTC"))
    _finish(user, started=started)

    keys = set(
        UserAchievement.objects.filter(user=user).values_list(
            "achievement__key", flat=True
        )
    )
    assert "night-owl" in keys
    assert "early-bird" not in keys
