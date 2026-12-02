"""Session duration, Epley 1RM, and personal-record flags."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from accounts.models import User
from core.choices import ExperienceLevel
from exercises.models import Exercise, ExerciseCategory, Muscle
from tracking.models import SessionSet, WorkoutSession


def test_epley_estimate():
    logged = SessionSet(weight_kg=Decimal("100"), reps=5)

    assert logged.estimated_1rm == Decimal("116.67")
    assert SessionSet(weight_kg=Decimal("100"), reps=0).estimated_1rm is None


def test_open_session_has_no_duration():
    started = timezone.now()
    session = WorkoutSession(started_at=started, ended_at=None)

    assert session.duration is None
    assert WorkoutSession(
        started_at=started,
        ended_at=started + timedelta(minutes=45),
    ).duration == timedelta(minutes=45)


def test_session_lookup_is_indexed_by_user_and_start():
    indexed = {tuple(index.fields) for index in WorkoutSession._meta.indexes}
    assert ("user", "started_at") in indexed


@pytest.mark.django_db
def test_personal_record_uses_volume_or_epley_and_ignores_warmups():
    user = User.objects.create_user("lifter@uca.edu", password="password123")
    exercise = Exercise.objects.create(
        name="Bench Press",
        primary_muscle=Muscle.CHEST,
        equipment_type="barbell",
        difficulty=ExperienceLevel.BEGINNER,
        category=ExerciseCategory.STRENGTH,
    )
    started = timezone.now()
    session = WorkoutSession.objects.create(
        user=user,
        name="Push",
        started_at=started,
    )
    later = started + timedelta(minutes=10)

    first = SessionSet.objects.create(
        session=session,
        exercise=exercise,
        set_number=1,
        reps=1,
        weight_kg=Decimal("100"),
        completed_at=started,
    )
    warmup = SessionSet.objects.create(
        session=session,
        exercise=exercise,
        set_number=2,
        reps=10,
        weight_kg=Decimal("200"),
        is_warmup=True,
        completed_at=started + timedelta(minutes=1),
    )
    by_volume = SessionSet.objects.create(
        session=session,
        exercise=exercise,
        set_number=3,
        reps=10,
        weight_kg=Decimal("50"),
        completed_at=later,
    )
    tied = SessionSet.objects.create(
        session=session,
        exercise=exercise,
        set_number=4,
        reps=10,
        weight_kg=Decimal("50"),
        completed_at=later + timedelta(minutes=1),
    )

    for row in (first, warmup, by_volume, tied):
        row.refresh_from_db()

    assert first.is_pr is True
    assert warmup.is_pr is False
    assert by_volume.is_pr is True
    assert tied.is_pr is False

    session.refresh_from_db()
    assert session.total_volume_kg == Decimal("1100.00")

    first.weight_kg = Decimal("200")
    first.reps = 5
    first.save()
    by_volume.refresh_from_db()
    assert by_volume.is_pr is False
    session.refresh_from_db()
    assert session.total_volume_kg == Decimal("2000.00")
