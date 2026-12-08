"""Finished sessions are read-only history entries."""

from __future__ import annotations

from decimal import Decimal

import pytest
from django.urls import NoReverseMatch, reverse
from django.utils import timezone

from accounts.models import User
from core.choices import ExperienceLevel
from exercises.models import Exercise, ExerciseCategory, Muscle
from tracking.logger import open_session, start_session
from tracking.models import SessionSet, WorkoutSession


def _member(email: str = "history@uca.edu") -> User:
    user = User.objects.create_user(email, password="password123")
    user.profile.onboarding_completed = True
    user.profile.save(update_fields=["onboarding_completed"])
    return user


def _finished_session(user: User) -> WorkoutSession:
    exercise = Exercise.objects.create(
        name="History Press",
        primary_muscle=Muscle.CHEST,
        equipment_type="barbell",
        difficulty=ExperienceLevel.BEGINNER,
        category=ExerciseCategory.STRENGTH,
    )
    session = WorkoutSession.objects.create(
        user=user,
        name="Done lift",
        ended_at=timezone.now(),
    )
    SessionSet.objects.create(
        session=session,
        exercise=exercise,
        set_number=1,
        reps=5,
        weight_kg=Decimal("100"),

        completed_at=timezone.now(),
    )
    return session


@pytest.mark.django_db
def test_history_edit_route_is_gone():
    with pytest.raises(NoReverseMatch):
        reverse("history:edit", args=[1])


@pytest.mark.django_db
def test_history_detail_has_delete_but_no_edit(client):
    user = _member()
    client.force_login(user)
    session = _finished_session(user)

    detail = client.get(reverse("history:detail", args=[session.pk]))
    assert detail.status_code == 200
    assert b"Done lift" in detail.content
    assert reverse("history:delete", args=[session.pk]).encode() in detail.content
    assert b">Edit<" not in detail.content
    assert b"/edit/" not in detail.content


@pytest.mark.django_db
def test_open_session_ignores_finished_workouts(client):
    user = _member("open@uca.edu")
    finished = _finished_session(user)
    assert open_session(user) is None

    client.force_login(user)
    active = client.get(reverse("workouts:active"))
    assert active.status_code == 200
    assert b"Start empty workout" in active.content
    assert b"Resume" not in active.content

    session, created = start_session(user)
    assert created is True
    assert session.pk != finished.pk
    assert open_session(user) == session
    finished.refresh_from_db()
    assert finished.ended_at is not None


@pytest.mark.django_db
def test_history_delete_removes_finished_session(client):
    user = _member("delete@uca.edu")
    client.force_login(user)
    session = _finished_session(user)

    deleted = client.post(reverse("history:delete", args=[session.pk]))
    assert deleted.status_code == 302
    assert deleted["Location"].endswith(reverse("history:index"))
    assert not WorkoutSession.objects.filter(pk=session.pk).exists()
