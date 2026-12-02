"""Template cloning, discover, and the program schedule."""

from __future__ import annotations

from datetime import date

import pytest
from django.urls import reverse

from accounts.models import User
from core.choices import ExperienceLevel
from exercises.models import Exercise, ExerciseCategory, Muscle
from workouts.models import (
    Program,
    ProgramDay,
    ProgramStatus,
    TemplateExercise,
    UserProgram,
    WorkoutTemplate,
)
from workouts.services import get_todays_workout


def _user(email: str) -> User:
    user = User.objects.create_user(email, password="password123")
    user.profile.onboarding_completed = True
    user.profile.save(update_fields=["onboarding_completed"])
    return user


def _sign_in(client, email: str = "member@uca.edu") -> User:
    user = _user(email)
    client.force_login(user)
    return user


def _exercise(name: str) -> Exercise:
    return Exercise.objects.create(
        name=name,
        primary_muscle=Muscle.CHEST,
        equipment_type="barbell",
        difficulty=ExperienceLevel.BEGINNER,
        category=ExerciseCategory.STRENGTH,
    )


def _row(
    template: WorkoutTemplate, exercise: Exercise, **overrides
) -> TemplateExercise:
    values = {
        "template": template,
        "exercise": exercise,
        "position": 1,
        "target_sets": 4,
        "target_reps": 6,
        "rest_seconds": 45,
        "superset_group": 2,
        "notes": "Pause at the bottom.",
    }
    values.update(overrides)
    return TemplateExercise.objects.create(**values)


@pytest.mark.django_db
def test_clone_template_copies_exercises_for_the_member(client):
    user = _sign_in(client)
    friend = _user("friend@uca.edu")
    bench = _exercise("Barbell Bench Press")
    official = WorkoutTemplate.objects.create(
        name="Full Body A",
        owner=None,
        is_public=True,
        est_duration_min=45,
    )
    _row(official, bench)
    shared = WorkoutTemplate.objects.create(
        name="Shared Push",
        owner=friend,
        is_public=True,
        est_duration_min=30,
    )
    _row(shared, bench, position=1, target_sets=3, notes="Smooth")
    secret = WorkoutTemplate.objects.create(
        name="Secret Session",
        owner=friend,
        is_public=False,
    )

    saved = client.post(reverse("workouts:save", args=[official.pk]))
    copy = WorkoutTemplate.objects.get(owner=user, name="Full Body A")
    assert saved.status_code == 302
    assert saved.url == reverse("workouts:edit", args=[copy.pk])
    assert copy.is_public is False
    assert copy.pk != official.pk
    copied = copy.template_exercises.get()
    assert copied.exercise == bench
    assert copied.position == 1
    assert copied.target_sets == 4
    assert copied.target_reps == 6
    assert copied.rest_seconds == 45
    assert copied.superset_group == 2
    assert copied.notes == "Pause at the bottom."
    official.refresh_from_db()
    assert official.owner_id is None
    assert official.is_public is True
    assert official.template_exercises.count() == 1

    shared_save = client.post(reverse("workouts:save", args=[shared.pk]))
    shared_copy = WorkoutTemplate.objects.get(owner=user, name="Shared Push")
    assert shared_save.status_code == 302
    assert shared_copy.is_public is False
    assert shared_copy.template_exercises.get().notes == "Smooth"
    assert shared.template_exercises.count() == 1

    denied = client.post(reverse("workouts:save", args=[secret.pk]))
    assert denied.status_code == 404
    assert not WorkoutTemplate.objects.filter(
        owner=user, name="Secret Session"
    ).exists()

    duplicated = client.post(reverse("workouts:duplicate", args=[copy.pk]))
    assert duplicated.status_code == 302
    assert WorkoutTemplate.objects.filter(owner=user, name="Full Body A copy").exists()


@pytest.mark.django_db
def test_discover_lists_official_templates_and_filters(client):
    _sign_in(client)
    WorkoutTemplate.objects.create(
        name="Full Body A",
        owner=None,
        is_public=True,
        level="beginner",
        goal="general",
        est_duration_min=45,
    )
    WorkoutTemplate.objects.create(
        name="Push Day",
        owner=None,
        is_public=True,
        level="intermediate",
        goal="muscle",
        est_duration_min=60,
    )
    friend = _user("friend@uca.edu")
    WorkoutTemplate.objects.create(name="Secret Session", owner=friend, is_public=False)

    page = client.get(reverse("workouts:index"), {"tab": "discover"})
    assert page.status_code == 200
    assert b"Full Body A" in page.content
    assert b"Push Day" in page.content
    assert b"Secret Session" not in page.content

    filtered = client.get(
        reverse("workouts:index"),
        {"tab": "discover", "level": "beginner"},
    )
    assert b"Full Body A" in filtered.content
    assert b"Push Day" not in filtered.content


@pytest.mark.django_db
def test_reorder_and_inline_edit(client):
    user = _sign_in(client)
    workout = WorkoutTemplate.objects.create(name="Dorm Push", owner=user)
    bench = _exercise("Barbell Bench Press")
    row = _exercise("Dumbbell Row")
    first = _row(workout, bench, position=1)
    second = _row(workout, row, position=2, superset_group=None, notes="")

    reordered = client.post(
        reverse("workouts:reorder", args=[workout.pk]),
        {"order": f"{second.pk},{first.pk}"},
    )
    assert reordered.status_code == 200
    first.refresh_from_db()
    second.refresh_from_db()
    assert second.position == 1
    assert first.position == 2
    body = reordered.content
    assert body.find(b"Dumbbell Row") < body.find(b"Barbell Bench Press")

    ignored = client.post(
        reverse("workouts:reorder", args=[workout.pk]),
        {"order": "999"},
    )
    assert ignored.status_code == 200
    first.refresh_from_db()
    assert first.position == 2

    other = _user("other@uca.edu")
    theirs = WorkoutTemplate.objects.create(name="Theirs", owner=other)
    assert (
        client.post(
            reverse("workouts:reorder", args=[theirs.pk]), {"order": ""}
        ).status_code
        == 404
    )

    edited = client.post(
        reverse("workouts:row", args=[first.pk]),
        {
            f"{first.pk}-target_sets": "5",
            f"{first.pk}-target_reps": "8",
            f"{first.pk}-rest_seconds": "30",
            f"{first.pk}-superset_group": "2",
            f"{first.pk}-notes": "Slow",
        },
    )
    assert edited.status_code == 200
    first.refresh_from_db()
    assert first.target_sets == 5
    assert first.target_reps == 8
    assert first.rest_seconds == 30
    assert first.superset_group == 2
    assert first.notes == "Slow"


@pytest.mark.django_db
def test_get_todays_workout_uses_the_weekly_schedule():
    user = _user("member@uca.edu")
    program = Program.objects.create(
        name="Beginner 4-Week Full Body",
        weeks=2,
        days_per_week=3,
        level="beginner",
        goal="general",
        is_official=True,
    )
    push = WorkoutTemplate.objects.create(name="Push", owner=None, is_public=True)
    pull = WorkoutTemplate.objects.create(name="Pull", owner=None, is_public=True)
    schedules = {
        1: [push, None, pull, None, None, None, None],
        2: [pull, None, push, None, None, None, None],
    }
    for week_number, schedule in schedules.items():
        for day_number, template in enumerate(schedule, start=1):
            if day_number == 4:
                continue
            ProgramDay.objects.create(
                program=program,
                week_number=week_number,
                day_number=day_number,
                template=template,
            )
    start = date(2026, 11, 2)
    assert start.weekday() == 0
    UserProgram.objects.create(user=user, program=program, start_date=start)

    monday = get_todays_workout(user, on=start)
    assert monday is not None
    assert monday.template == push
    assert monday.week_number == 1
    assert monday.day_number == 1
    assert monday.is_rest is False

    tuesday = get_todays_workout(user, on=date(2026, 11, 3))
    assert tuesday is not None
    assert tuesday.is_rest is True
    assert tuesday.template is None

    wednesday = date(2026, 11, 4)
    assert wednesday.weekday() == 2
    assert get_todays_workout(user, on=wednesday).template == pull

    thursday = get_todays_workout(user, on=date(2026, 11, 5))
    assert thursday is not None
    assert thursday.is_rest is True

    second_monday = get_todays_workout(user, on=date(2026, 11, 9))
    assert second_monday is not None
    assert second_monday.week_number == 2
    assert second_monday.template == pull

    assert get_todays_workout(user, on=date(2026, 11, 1)) is None
    assert get_todays_workout(user, on=date(2026, 11, 16)) is None

    other = Program.objects.create(
        name="Upper/Lower Strength 6-Week",
        weeks=1,
        days_per_week=1,
        is_official=True,
    )
    upper = WorkoutTemplate.objects.create(name="Upper", owner=None, is_public=True)
    ProgramDay.objects.create(
        program=other, week_number=1, day_number=1, template=upper
    )
    UserProgram.objects.create(
        user=user,
        program=other,
        start_date=start,
        status=ProgramStatus.ACTIVE,
    )
    assert get_todays_workout(user, on=start).template == upper

    UserProgram.objects.filter(user=user).update(status=ProgramStatus.PAUSED)
    assert get_todays_workout(user, on=start) is None
