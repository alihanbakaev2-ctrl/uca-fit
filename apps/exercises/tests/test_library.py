"""Exercise library groups, search, and custom-exercise visibility."""

from __future__ import annotations

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from core.choices import ExperienceLevel
from exercises.models import (
    Exercise,
    ExerciseCategory,
    FavoriteExercise,
    Muscle,
)
from exercises.queries import LIBRARY_GROUPS, search_q, trigram_available
from exercises.views import PAGE_SIZE
from tracking.models import SessionSet, WorkoutSession
from workouts.models import TemplateExercise, WorkoutTemplate


def _user(email: str) -> User:
    user = User.objects.create_user(email, password="password123")
    user.profile.onboarding_completed = True
    user.profile.save(update_fields=["onboarding_completed"])
    return user


def _exercise(**overrides) -> Exercise:
    values = {
        "name": "Barbell Bench Press",
        "description": "",
        "primary_muscle": Muscle.CHEST,
        "equipment_type": "barbell",
        "difficulty": ExperienceLevel.BEGINNER,
        "category": ExerciseCategory.STRENGTH,
        "is_custom": False,
    }
    values.update(overrides)
    return Exercise.objects.create(**values)


def _sign_in(client, email: str = "member@uca.edu") -> User:
    user = _user(email)
    client.force_login(user)
    return user


def test_library_groups_cover_every_muscle():
    group_values = {group.value for group in LIBRARY_GROUPS}
    assert set(Muscle.values) <= group_values


def test_library_groups_each_have_an_image_key():
    for group in LIBRARY_GROUPS:
        assert group.image == f"img/muscles/{group.value}.svg"
        assert group.icon
        assert group.label


@pytest.mark.django_db
def test_landing_tiles_use_anatomy_emblems(client):
    _sign_in(client)
    _exercise()

    landing = client.get(reverse("exercises:index"))
    assert landing.status_code == 200
    assert b"Chest" in landing.content
    assert b"muscle=chest" in landing.content
    assert b"img/muscles/chest.svg" in landing.content
    assert b'h-[112px]' in landing.content
    assert b"muscle-hero" not in landing.content
    assert b"muscle-emblem" not in landing.content



@pytest.mark.django_db
def test_forearms_tile_lists_forearm_exercises(client):
    _sign_in(client)
    curl = _exercise(
        name="EZ-Bar Reverse Curl",
        primary_muscle=Muscle.FOREARMS,
        equipment_type="barbell",
    )

    landing = client.get(reverse("exercises:index"))
    assert landing.status_code == 200
    assert b"Forearms" in landing.content
    assert b"muscle=forearms" in landing.content

    group = client.get(reverse("exercises:index"), {"muscle": "forearms"})
    assert group.status_code == 200
    assert curl.name.encode() in group.content


@pytest.mark.django_db
def test_landing_shows_muscle_tiles_with_counts(client):
    _sign_in(client)
    _exercise()
    _exercise(name="Incline Press", primary_muscle=Muscle.CHEST)
    _exercise(name="Cable Row", primary_muscle=Muscle.BACK, equipment_type="machine")
    _exercise(
        name="Treadmill",
        primary_muscle=Muscle.FULL_BODY,
        equipment_type="cardio",
        category=ExerciseCategory.CARDIO,
    )

    landing = client.get(reverse("exercises:index"))
    assert landing.status_code == 200
    body = landing.content
    assert b"Chest" in body
    assert b"2 exercises" in body
    assert b"Back" in body
    assert b"1 exercise" in body
    assert b"Cardio" in body
    assert b"Biceps" not in body
    assert b"Barbell Bench Press" not in body
    assert b'href="' in body
    assert b"muscle=chest" in body
    assert b'hx-push-url="true"' in body
    assert b'aria-label="Create custom exercise"' in body


@pytest.mark.django_db
def test_muscle_group_lists_only_that_group_with_equipment_chips(client):
    _sign_in(client)
    bench = _exercise()
    squat = _exercise(
        name="Back Squat",
        description="A unique-scapula-cue for the squat.",
        primary_muscle=Muscle.QUADRICEPS,
        equipment_type="barbell",
        difficulty=ExperienceLevel.INTERMEDIATE,
    )
    row = _exercise(
        name="Cable Row",
        primary_muscle=Muscle.BACK,
        equipment_type="machine",
    )

    muscle = client.get(reverse("exercises:index"), {"muscle": "quadriceps"})
    assert muscle.status_code == 200
    assert b"Quads" in muscle.content
    assert b"img/muscles/quadriceps.svg" in muscle.content
    assert b'h-[72px]' in muscle.content
    assert squat.name.encode() in muscle.content
    assert bench.name.encode() not in muscle.content
    assert row.name.encode() not in muscle.content
    assert b'value="barbell"' in muscle.content
    assert b'name="category"' not in muscle.content
    assert b'name="difficulty"' not in muscle.content
    assert b"aria-hidden" in muscle.content
    assert b"Exercises" in muscle.content

    combined = client.get(
        reverse("exercises:index"),
        {"muscle": "quadriceps", "equipment": "barbell", "q": "squat"},
    )
    assert squat.name.encode() in combined.content
    assert bench.name.encode() not in combined.content
    assert b'value="barbell"' in combined.content
    assert b"checked" in combined.content
    assert b'hx-trigger="keyup changed delay:300ms"' in combined.content
    assert b'hx-push-url="true"' in combined.content

    by_description = client.get(reverse("exercises:index"), {"q": "SCAPULA"})
    assert squat.name.encode() in by_description.content
    assert bench.name.encode() not in by_description.content
    assert b"2 exercises" not in by_description.content

    partial = client.get(
        reverse("exercises:index"),
        {"muscle": "back", "equipment": "machine"},
        headers={"HX-Request": "true", "HX-Target": "exercise-results"},
    )
    assert partial.status_code == 200
    assert row.name.encode() in partial.content
    assert bench.name.encode() not in partial.content
    assert b'id="bottom-nav"' not in partial.content
    assert b'id="results-skeleton"' in partial.content


@pytest.mark.django_db
def test_global_search_replaces_tiles(client):
    _sign_in(client)
    bench = _exercise()
    _exercise(name="Cable Row", primary_muscle=Muscle.BACK, equipment_type="machine")

    searched = client.get(reverse("exercises:index"), {"q": "bench"})
    assert searched.status_code == 200
    assert bench.name.encode() in searched.content
    assert b"2 exercises" not in searched.content
    assert b"Cable Row" not in searched.content


@pytest.mark.django_db
def test_custom_exercises_are_visible_only_to_their_creator(client):
    owner = _sign_in(client, "owner@uca.edu")
    created = client.post(
        reverse("exercises:create"),
        {
            "name": "Hidden Curl",
            "description": "A private curl.",
            "primary_muscle": "biceps",
            "equipment_type": "dumbbell",
            "difficulty": "beginner",
            "category": "strength",
            "instructions_text": "Curl the bar\nLower slowly",
            "tips_text": "Keep the elbows still",
            "secondary_muscles": ["forearms"],
            "video_url": "",
        },
    )
    exercise = Exercise.objects.get(name="Hidden Curl")
    assert created.status_code == 302
    assert created["Location"].endswith(f"/exercises/{exercise.slug}/")
    assert exercise.is_custom is True
    assert exercise.status == "private"
    assert exercise.created_by == owner
    assert exercise.instructions == ["Curl the bar", "Lower slowly"]

    own_list = client.get(reverse("exercises:index"), {"q": "hidden", "tab": "mine"})
    assert b"Hidden Curl" in own_list.content
    assert b"My exercises" in own_list.content
    gym_list = client.get(reverse("exercises:index"), {"q": "hidden", "tab": "gym"})
    assert b"Hidden Curl" not in gym_list.content
    own_detail = client.get(created["Location"])
    assert own_detail.status_code == 200
    assert b"Curl the bar" in own_detail.content
    assert b"Forearms" in own_detail.content
    assert b"Suggest to gym" in own_detail.content
    suggested = client.post(reverse("exercises:suggest", args=[exercise.slug]))
    assert suggested.status_code == 302
    exercise.refresh_from_db()
    assert exercise.status == "pending"

    _sign_in(client, "other@uca.edu")
    other_list = client.get(reverse("exercises:index"), {"q": "hidden", "tab": "mine"})
    assert b"Hidden Curl" not in other_list.content
    other_detail = client.get(reverse("exercises:detail", args=[exercise.slug]))
    assert other_detail.status_code == 404
    other_favorite = client.post(reverse("exercises:favorite", args=[exercise.slug]))
    assert other_favorite.status_code == 404


@pytest.mark.django_db
def test_load_more_returns_the_next_page(client):
    _sign_in(client)
    for number in range(1, PAGE_SIZE + 2):
        _exercise(name=f"Move {number:02d}")

    first = client.get(reverse("exercises:index"), {"muscle": "chest"})
    assert b"Move 01" in first.content
    assert b"Move 13" not in first.content
    assert b"Load more" in first.content

    more = client.get(
        reverse("exercises:index"),
        {"muscle": "chest", "page": 2},
        headers={"HX-Request": "true", "HX-Target": "exercise-more"},
    )
    assert more.status_code == 200
    assert b"Move 13" in more.content
    assert b'hx-swap-oob="beforeend:#exercise-grid"' in more.content
    assert b"Move 01" not in more.content


@pytest.mark.django_db
def test_favorite_toggle_and_favorites_page(client):
    user = _sign_in(client)
    exercise = _exercise()
    url = reverse("exercises:favorite", args=[exercise.slug])

    added = client.post(url, headers={"HX-Request": "true"})
    assert added.status_code == 200
    assert b'aria-pressed="true"' in added.content
    assert FavoriteExercise.objects.filter(user=user, exercise=exercise).count() == 1

    page = client.get(reverse("exercises:favorites"))
    assert page.status_code == 200
    assert exercise.name.encode() in page.content

    removed = client.post(url, headers={"HX-Request": "true"})
    assert b'aria-pressed="false"' in removed.content
    assert FavoriteExercise.objects.filter(user=user, exercise=exercise).count() == 0


@pytest.mark.django_db
def test_add_to_workout_uses_only_the_members_templates(client):
    user = _sign_in(client, "lifter@uca.edu")
    exercise = _exercise()
    own = WorkoutTemplate.objects.create(owner=user, name="My Push")
    official = WorkoutTemplate.objects.create(owner=None, name="Official Push")
    url = reverse("exercises:add", args=[exercise.slug])

    added = client.post(url, {"template": own.pk})
    assert added.status_code == 302
    assert TemplateExercise.objects.filter(template=own, exercise=exercise).exists()

    blocked = client.post(url, {"template": official.pk})
    assert blocked.status_code == 404
    assert not TemplateExercise.objects.filter(template=official).exists()

    _sign_in(client, "other@uca.edu")
    stolen = client.post(url, {"template": own.pk})
    assert stolen.status_code == 404


@pytest.mark.django_db
def test_detail_shows_personal_best_recent_sets_and_chart(client):
    user = _sign_in(client)
    exercise = _exercise()
    session = WorkoutSession.objects.create(user=user, name="Push")
    now = timezone.now()
    SessionSet.objects.create(
        session=session,
        exercise=exercise,
        set_number=1,
        reps=8,
        weight_kg="40.00",
        completed_at=now - timedelta(days=2),
    )
    SessionSet.objects.create(
        session=session,
        exercise=exercise,
        set_number=2,
        reps=5,
        weight_kg="50.00",
        completed_at=now,
    )
    SessionSet.objects.create(
        session=session,
        exercise=exercise,
        set_number=3,
        reps=3,
        weight_kg="200.00",
        is_warmup=True,
        completed_at=now,
    )

    response = client.get(reverse("exercises:detail", args=[exercise.slug]))
    assert response.status_code == 200
    assert b"Your personal best" in response.content
    assert b"50.00 kg" in response.content
    assert b"58.33" in response.content
    assert b"Last 5 sets" in response.content
    assert b"40.00 kg" in response.content
    assert b"200.00" not in response.content
    assert b"data-chart-payload" in response.content
    assert b"40.0" in response.content
    assert b"50.0" in response.content
    assert b"chart.umd.min.js" in response.content
    assert b"Add to workout" in response.content


def test_search_adds_trigram_only_when_the_extension_is_available(monkeypatch):
    monkeypatch.setattr("exercises.queries.trigram_available", lambda: False)
    assert "trigram_similar" not in str(search_q("press"))

    monkeypatch.setattr("exercises.queries.trigram_available", lambda: True)
    rendered = str(search_q("press"))
    assert "name__icontains" in rendered
    assert "description__icontains" in rendered
    assert "name__trigram_similar" in rendered
    assert trigram_available() is False
