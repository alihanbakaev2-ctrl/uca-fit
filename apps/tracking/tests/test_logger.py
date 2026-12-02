"""Volume, personal records, and the set-logging endpoint."""

from __future__ import annotations

from decimal import Decimal

import pytest
from django.urls import reverse

from accounts.models import User
from core.choices import ExperienceLevel
from exercises.models import Exercise, ExerciseCategory, Muscle
from tracking.models import SessionSet, WorkoutSession


def _sign_in(client, email: str = "logger@uca.edu") -> User:
    user = User.objects.create_user(email, password="password123")
    user.profile.onboarding_completed = True
    user.profile.save(update_fields=["onboarding_completed"])
    client.force_login(user)
    return user


def _exercise(name: str = "Bench Press") -> Exercise:
    return Exercise.objects.create(
        name=name,
        primary_muscle=Muscle.CHEST,
        equipment_type="barbell",
        difficulty=ExperienceLevel.BEGINNER,
        category=ExerciseCategory.STRENGTH,
    )


def _start(client) -> WorkoutSession:
    response = client.post(reverse("workouts:active"), {"mode": "empty"})
    assert response.status_code == 302
    return WorkoutSession.objects.get(ended_at__isnull=True)


@pytest.mark.django_db
def test_set_endpoint_creates_a_set_and_updates_volume(client):
    _sign_in(client)
    exercise = _exercise()
    session = _start(client)

    response = client.post(
        reverse("workouts:log_set"),
        {
            "exercise": exercise.pk,
            "set_number": 1,
            "weight": "100",
            "reps": "5",
            "done": "1",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["ok"] is True
    assert payload["is_pr"] is True
    row = SessionSet.objects.get(session=session, exercise=exercise)
    assert row.reps == 5
    assert row.weight_kg == Decimal("100.00")
    assert row.completed_at is not None
    session.refresh_from_db()
    assert session.total_volume_kg == Decimal("500.00")
    assert payload["volume"] == "500.00"


@pytest.mark.django_db
def test_pr_detection_flags_heavier_work_and_ignores_warmups(client):
    _sign_in(client)
    exercise = _exercise()
    session = _start(client)
    url = reverse("workouts:log_set")

    first = client.post(
        url,
        {
            "exercise": exercise.pk,
            "set_number": 1,
            "weight": "100",
            "reps": "1",
            "done": "1",
        },
    )
    warmup = client.post(
        url,
        {
            "exercise": exercise.pk,
            "set_number": 2,
            "weight": "200",
            "reps": "10",
            "warmup": "1",
            "done": "1",
        },
    )
    heavier = client.post(
        url,
        {
            "exercise": exercise.pk,
            "set_number": 3,
            "weight": "50",
            "reps": "10",
            "done": "1",
        },
    )
    tied = client.post(
        url,
        {
            "exercise": exercise.pk,
            "set_number": 4,
            "weight": "50",
            "reps": "10",
            "done": "1",
        },
    )

    assert first.json()["is_pr"] is True
    assert warmup.json()["is_pr"] is False
    assert heavier.json()["is_pr"] is True
    assert tied.json()["is_pr"] is False
    session.refresh_from_db()
    assert session.total_volume_kg == Decimal("1100.00")
    assert SessionSet.objects.filter(session=session, is_pr=True).count() == 2


@pytest.mark.django_db
def test_another_user_cannot_log_a_set(client):
    owner = _sign_in(client, "owner@uca.edu")
    exercise = _exercise()
    _start(client)
    other = User.objects.create_user("other@uca.edu", password="password123")
    other.profile.onboarding_completed = True
    other.profile.save(update_fields=["onboarding_completed"])
    client.force_login(other)

    response = client.post(
        reverse("workouts:log_set"),
        {
            "exercise": exercise.pk,
            "set_number": 1,
            "weight": "40",
            "reps": "8",
            "done": "1",
        },
    )

    assert response.status_code == 404
    assert SessionSet.objects.filter(session__user=owner).count() == 0


@pytest.mark.django_db
def test_finish_keeps_volume_and_history_lists_the_session(client):
    _sign_in(client)
    exercise = _exercise()
    session = _start(client)
    client.post(
        reverse("workouts:log_set"),
        {
            "exercise": exercise.pk,
            "set_number": 1,
            "weight": "20",
            "reps": "10",
            "done": "1",
        },
    )

    finished = client.post(
        reverse("workouts:finish"),
        {"notes": "Felt strong", "save_template": "1"},
    )
    assert finished.status_code == 302
    session.refresh_from_db()
    assert session.ended_at is not None
    assert session.total_volume_kg == Decimal("200.00")
    assert session.notes == "Felt strong"
    assert session.user.workout_templates.filter(name=session.name).exists()

    history = client.get(reverse("history:index"))
    assert history.status_code == 200
    assert session.name.encode() in history.content
    detail = client.get(reverse("history:detail", args=[session.pk]))
    assert detail.status_code == 200
    assert b"200" in detail.content

    stranger = User.objects.create_user("stranger@uca.edu", password="password123")
    stranger.profile.onboarding_completed = True
    stranger.profile.save(update_fields=["onboarding_completed"])
    client.force_login(stranger)
    hidden = client.get(reverse("history:detail", args=[session.pk]))
    assert hidden.status_code == 404


@pytest.mark.django_db
def test_active_alias_shows_the_start_gate(client):
    _sign_in(client)
    response = client.get(reverse("workout_active"))
    assert response.status_code == 200
    assert b"Offline ready" in response.content
    assert b"Start empty workout" in response.content
