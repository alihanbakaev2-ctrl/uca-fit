"""Home tab lists the member's own workouts and starts the logger."""

from __future__ import annotations

import pytest
from django.urls import reverse

from accounts.models import User
from core.choices import ExperienceLevel
from exercises.models import Exercise, ExerciseCategory, Muscle
from tracking.models import WorkoutSession
from workouts.models import TemplateExercise, WorkoutTemplate


def _member(email: str = "home@uca.edu") -> User:
    user = User.objects.create_user(email, password="password123")
    user.profile.onboarding_completed = True
    user.profile.save(update_fields=["onboarding_completed"])
    return user


def _owned_workout(user: User, name: str, *, minutes: int = 45) -> WorkoutTemplate:
    workout = WorkoutTemplate.objects.create(
        name=name,
        owner=user,
        est_duration_min=minutes,
    )
    exercise = Exercise.objects.create(
        name=f"{name} move",
        primary_muscle=Muscle.CHEST,
        equipment_type="dumbbell",
        difficulty=ExperienceLevel.BEGINNER,
        category=ExerciseCategory.STRENGTH,
    )
    TemplateExercise.objects.create(
        template=workout,
        exercise=exercise,
        position=1,
    )
    return workout


@pytest.mark.django_db
def test_home_lists_own_workouts_newest_first(client):
    user = _member()
    client.force_login(user)
    older = _owned_workout(user, "Older push")
    newer = _owned_workout(user, "Newer pull", minutes=30)
    other = User.objects.create_user("other@uca.edu", password="password123")
    WorkoutTemplate.objects.create(name="Not mine", owner=other)

    response = client.get(reverse("core:home"))
    assert response.status_code == 200
    body = response.content.decode()
    assert "My workouts" in body
    assert "New workout" in body
    assert newer.name in body
    assert older.name in body
    assert "Not mine" not in body
    assert "1 exercise" in body
    assert "30 min" in body
    assert body.index(newer.name) < body.index(older.name)
    assert reverse("workouts:create") in body
    assert reverse("workouts:start", args=[newer.pk]) in body


@pytest.mark.django_db
def test_home_empty_state_links_to_builder(client):
    client.force_login(_member("empty@uca.edu"))
    response = client.get(reverse("core:home"))
    assert response.status_code == 200
    assert b"Create your first workout" in response.content
    assert reverse("workouts:create").encode() in response.content
    assert b"Good morning" not in response.content
    assert b"Campus gym" not in response.content
    assert b"Resume workout" not in response.content


@pytest.mark.django_db
def test_home_htmx_returns_partial(client):
    client.force_login(_member("htmx@uca.edu"))
    response = client.get(reverse("core:home"), headers={"HX-Request": "true"})
    assert response.status_code == 200
    assert b'id="bottom-nav"' not in response.content
    assert b"My workouts" in response.content
    assert "HX-Request" in response.headers["Vary"]


@pytest.mark.django_db
def test_starting_own_workout_opens_logger(client):
    user = _member("start@uca.edu")
    client.force_login(user)
    workout = _owned_workout(user, "Home start")

    response = client.post(reverse("workouts:start", args=[workout.pk]))
    assert response.status_code == 302
    assert response["Location"].endswith(reverse("workouts:active"))
    assert (
        WorkoutSession.objects.filter(
            user=user,
            template=workout,
            ended_at__isnull=True,
        ).count()
        == 1
    )


@pytest.mark.django_db
def test_tapping_same_open_workout_continues_it(client):
    user = _member("continue@uca.edu")
    client.force_login(user)
    workout = _owned_workout(user, "Keep going")
    session = WorkoutSession.objects.create(
        user=user,
        template=workout,
        name=workout.name,
    )

    response = client.post(reverse("workouts:start", args=[workout.pk]))
    assert response.status_code == 302
    assert response["Location"].endswith(reverse("workouts:active"))
    assert WorkoutSession.objects.filter(user=user, ended_at__isnull=True).count() == 1
    assert WorkoutSession.objects.get(pk=session.pk).ended_at is None


@pytest.mark.django_db
def test_tapping_different_workout_while_open_shows_message(client):
    user = _member("busy@uca.edu")
    client.force_login(user)
    current = _owned_workout(user, "Current")
    other = _owned_workout(user, "Other")
    WorkoutSession.objects.create(user=user, template=current, name=current.name)

    response = client.post(
        reverse("workouts:start", args=[other.pk]),
        {"next": reverse("core:home")},
        follow=True,
    )
    assert response.status_code == 200
    assert b"Finish or discard your current workout first." in response.content
    assert WorkoutSession.objects.filter(user=user, ended_at__isnull=True).count() == 1
    assert not WorkoutSession.objects.filter(template=other).exists()
