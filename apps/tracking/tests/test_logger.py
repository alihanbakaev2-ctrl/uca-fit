"""Volume, personal records, and the set-logging endpoint."""

from __future__ import annotations

from decimal import Decimal

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from core.choices import ExperienceLevel
from exercises.models import Exercise, ExerciseCategory, Muscle
from tracking.logger import add_exercise, add_set, remove_set, start_session
from tracking.models import SessionSet, WorkoutSession
from workouts.models import TemplateExercise, WorkoutTemplate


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


def _template(user: User, exercise: Exercise, *, sets: int = 3, reps: int = 10):
    template = WorkoutTemplate.objects.create(
        name="Push day",
        owner=user,
        est_duration_min=40,
    )
    TemplateExercise.objects.create(
        template=template,
        exercise=exercise,
        position=1,
        target_sets=sets,
        target_reps=reps,
    )
    return template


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
    assert b">Edit<" not in detail.content
    assert b"/edit/" not in detail.content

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


@pytest.mark.django_db
def test_starting_from_template_creates_one_empty_set_ignoring_target_sets(client):
    user = _sign_in(client)
    exercise = _exercise()
    template = _template(user, exercise, sets=3, reps=12)

    session, created = start_session(user, template=template)
    assert created is True
    rows = list(SessionSet.objects.filter(session=session, exercise=exercise))
    assert len(rows) == 1
    assert rows[0].set_number == 1
    assert rows[0].reps == 12
    assert rows[0].weight_kg == Decimal("0")
    assert rows[0].completed_at is None


@pytest.mark.django_db
def test_starting_prefills_set_from_previous_session(client):
    user = _sign_in(client)
    exercise = _exercise("Squat")
    template = _template(user, exercise, sets=4, reps=8)
    prior = WorkoutSession.objects.create(
        user=user,
        template=template,
        name="Yesterday",
        ended_at=timezone.now(),
    )
    SessionSet.objects.create(
        session=prior,
        exercise=exercise,
        set_number=1,
        reps=5,
        weight_kg=Decimal("100"),
        completed_at=timezone.now(),
    )

    session, _created = start_session(user, template=template)
    row = SessionSet.objects.get(session=session, exercise=exercise)
    assert SessionSet.objects.filter(session=session).count() == 1
    assert row.reps == 5
    assert row.weight_kg == Decimal("100")
    assert row.completed_at is None


@pytest.mark.django_db
def test_repeat_last_session_creates_one_set_per_exercise(client):
    user = _sign_in(client)
    press = _exercise("Press")
    row = _exercise("Row")
    prior = WorkoutSession.objects.create(
        user=user,
        name="Last lift",
        ended_at=timezone.now(),
        exercise_order=[press.pk, row.pk],
    )
    SessionSet.objects.create(
        session=prior,
        exercise=press,
        set_number=1,
        reps=8,
        weight_kg=Decimal("40"),
        completed_at=timezone.now(),
    )
    SessionSet.objects.create(
        session=prior,
        exercise=press,
        set_number=2,
        reps=8,
        weight_kg=Decimal("42.5"),
        completed_at=timezone.now(),
    )
    SessionSet.objects.create(
        session=prior,
        exercise=row,
        set_number=1,
        reps=10,
        weight_kg=Decimal("30"),
        completed_at=timezone.now(),
    )

    session, created = start_session(user, repeat=True)
    assert created is True
    assert SessionSet.objects.filter(session=session).count() == 2
    press_set = SessionSet.objects.get(session=session, exercise=press)
    row_set = SessionSet.objects.get(session=session, exercise=row)
    assert press_set.set_number == 1
    assert press_set.reps == 8
    assert press_set.weight_kg == Decimal("42.5")
    assert press_set.completed_at is None
    assert row_set.reps == 10
    assert row_set.weight_kg == Decimal("30")
    assert row_set.completed_at is None


@pytest.mark.django_db
def test_add_exercise_creates_one_empty_set(client):
    _sign_in(client)
    session = _start(client)
    exercise = _exercise("Curl")

    row = add_exercise(session, exercise)
    assert SessionSet.objects.filter(session=session, exercise=exercise).count() == 1
    assert row.set_number == 1
    assert row.reps == 8
    assert row.weight_kg == Decimal("0")
    assert row.completed_at is None


@pytest.mark.django_db
def test_add_set_copies_values_from_the_set_above(client):
    _sign_in(client)
    session = _start(client)
    exercise = _exercise("Deadlift")
    first = SessionSet.objects.create(
        session=session,
        exercise=exercise,
        set_number=1,
        reps=5,
        weight_kg=Decimal("120"),
    )

    second = add_set(session, exercise.pk)
    assert second.set_number == 2
    assert second.reps == first.reps
    assert second.weight_kg == first.weight_kg
    assert second.completed_at is None


@pytest.mark.django_db
def test_remove_set_blocks_completed_and_last_set(client):
    _sign_in(client)
    session = _start(client)
    exercise = _exercise("Fly")
    only = SessionSet.objects.create(
        session=session,
        exercise=exercise,
        set_number=1,
        reps=12,
        weight_kg=Decimal("10"),
    )
    with pytest.raises(ValueError, match="last"):
        remove_set(only)

    second = add_set(session, exercise.pk)
    only.completed_at = timezone.now()
    only.save(update_fields=["completed_at"])
    with pytest.raises(ValueError, match="completed"):
        remove_set(only)

    remove_set(second)
    assert SessionSet.objects.filter(session=session, exercise=exercise).count() == 1

    blocked = client.post(reverse("workouts:delete_set", args=[only.pk]))
    assert blocked.status_code == 400
