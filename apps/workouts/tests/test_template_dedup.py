"""Starting and finishing workouts never leaves duplicate or empty templates."""

from __future__ import annotations

from io import StringIO

import pytest
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.urls import reverse

from accounts.models import User
from core.choices import ExperienceLevel
from exercises.models import Exercise, ExerciseCategory, Muscle
from tracking.logger import finish_session, start_session
from tracking.models import WorkoutSession
from workouts.models import TemplateExercise, WorkoutTemplate
from workouts.services import (
    PlannedExercise,
    create_template,
    replace_template_exercises,
)


def _sign_in(client, email: str = "dedup@uca.edu") -> User:
    user = User.objects.create_user(email, password="password123")
    user.profile.onboarding_completed = True
    user.profile.save(update_fields=["onboarding_completed"])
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


def _template(user: User, name: str, exercises: list[Exercise]) -> WorkoutTemplate:
    template = WorkoutTemplate.objects.create(name=name, owner=user)
    for position, exercise in enumerate(exercises, start=1):
        TemplateExercise.objects.create(
            template=template,
            exercise=exercise,
            position=position,
            target_sets=3,
            target_reps=10,
            rest_seconds=120,
        )
    return template


def _log(client, exercise: Exercise, set_number: int, reps: int = 8) -> None:
    response = client.post(
        reverse("workouts:log_set"),
        {
            "exercise": exercise.pk,
            "set_number": set_number,
            "weight": "40",
            "reps": str(reps),
            "done": "1",
        },
    )
    assert response.status_code == 200


def _no_empty_templates() -> None:
    assert not WorkoutTemplate.objects.filter(template_exercises__isnull=True).exists()


@pytest.mark.django_db
def test_start_from_template_then_finish_updates_the_same_template(client):
    user = _sign_in(client)
    bench = _exercise("Bench Press")
    fly = _exercise("Cable Fly")
    dip = _exercise("Dip")
    template = _template(user, "Push day", [bench, fly])

    client.post(reverse("workouts:start", args=[template.pk]))
    session = WorkoutSession.objects.get(ended_at__isnull=True)
    assert session.template_id == template.pk
    assert WorkoutTemplate.objects.filter(owner=user).count() == 1

    # Done: bench x2 (reps 6), dip x1 added mid-session. Fly was skipped.
    _log(client, bench, 1, reps=8)
    _log(client, bench, 2, reps=6)
    client.post(reverse("workouts:add_session_exercise"), {"exercise": dip.pk})
    _log(client, dip, 1, reps=12)

    response = client.post(reverse("workouts:finish"), {"notes": ""})
    assert response.status_code == 302

    assert WorkoutTemplate.objects.filter(owner=user).count() == 1
    template.refresh_from_db()
    rows = list(template.template_exercises.order_by("position"))
    assert [row.exercise_id for row in rows] == [bench.pk, dip.pk]
    assert (rows[0].target_sets, rows[0].target_reps) == (2, 6)
    assert rows[0].rest_seconds == 120
    assert (rows[1].target_sets, rows[1].target_reps) == (1, 12)
    assert template.est_duration_min >= 5
    _no_empty_templates()


@pytest.mark.django_db
def test_save_as_template_on_a_template_session_does_not_duplicate(client):
    user = _sign_in(client)
    bench = _exercise("Bench Press")
    template = _template(user, "Push day", [bench])

    client.post(reverse("workouts:start", args=[template.pk]))
    _log(client, bench, 1)
    client.post(reverse("workouts:finish"), {"save_template": "1"})

    assert list(WorkoutTemplate.objects.filter(owner=user)) == [template]
    _no_empty_templates()


@pytest.mark.django_db
def test_start_empty_then_finish_with_save_as_template_creates_exactly_one(client):
    user = _sign_in(client)
    squat = _exercise("Back Squat")
    lunge = _exercise("Lunge")

    client.post(reverse("workouts:active"), {"mode": "empty"})
    session = WorkoutSession.objects.get(ended_at__isnull=True)
    assert session.template_id is None
    assert not WorkoutTemplate.objects.filter(owner=user).exists()

    client.post(reverse("workouts:add_session_exercise"), {"exercise": squat.pk})
    client.post(reverse("workouts:add_session_exercise"), {"exercise": lunge.pk})
    _log(client, squat, 1, reps=5)
    _log(client, squat, 2, reps=5)
    # Lunge was added but never done, so it is not saved.

    client.post(reverse("workouts:finish"), {"save_template": "1"})

    templates = list(WorkoutTemplate.objects.filter(owner=user))
    assert len(templates) == 1
    rows = list(templates[0].template_exercises.all())
    assert [(row.exercise_id, row.target_sets, row.target_reps) for row in rows] == [
        (squat.pk, 2, 5)
    ]
    _no_empty_templates()


@pytest.mark.django_db
def test_new_workout_form_starts_a_session_without_a_template(client):
    user = _sign_in(client)
    bench = _exercise("Bench Press")

    response = client.post(
        reverse("workouts:create"),
        {
            "name": "Chest",
            "level": "beginner",
            "goal": "general",
            "est_duration_min": 45,
        },
    )
    assert response.status_code == 302
    assert response.url == reverse("workouts:active")
    session = WorkoutSession.objects.get(ended_at__isnull=True)
    assert session.name == "Chest"
    assert session.template_id is None
    assert not WorkoutTemplate.objects.filter(owner=user).exists()

    client.post(reverse("workouts:add_session_exercise"), {"exercise": bench.pk})
    _log(client, bench, 1)
    client.post(reverse("workouts:finish"), {"save_template": "1"})

    assert list(
        WorkoutTemplate.objects.filter(owner=user).values_list("name", flat=True)
    ) == ["Chest"]
    _no_empty_templates()


@pytest.mark.django_db
def test_finish_with_no_sets_creates_and_changes_no_template(client):
    user = _sign_in(client)
    bench = _exercise("Bench Press")
    template = _template(user, "Push day", [bench])

    # Empty workout, nothing logged, "save as template" ticked.
    session, _created = start_session(user)
    assert finish_session(session, save_template=True) is None
    assert WorkoutTemplate.objects.filter(owner=user).count() == 1

    # From a template, planned sets never completed.
    session, _created = start_session(user, template=template)
    assert finish_session(session, save_template=True) is None
    template.refresh_from_db()
    rows = list(template.template_exercises.all())
    assert [(row.exercise_id, row.target_sets, row.target_reps) for row in rows] == [
        (bench.pk, 3, 10)
    ]
    assert WorkoutTemplate.objects.filter(owner=user).count() == 1
    _no_empty_templates()


@pytest.mark.django_db
def test_session_from_someone_elses_template_does_not_change_it(client):
    user = _sign_in(client)
    bench = _exercise("Bench Press")
    official = WorkoutTemplate.objects.create(name="Official Push", owner=None)
    TemplateExercise.objects.create(
        template=official, exercise=bench, position=1, target_sets=4
    )

    client.post(reverse("workouts:start", args=[official.pk]))
    _log(client, bench, 1)
    client.post(reverse("workouts:finish"), {})

    assert official.template_exercises.get().target_sets == 4
    assert not WorkoutTemplate.objects.filter(owner=user).exists()


@pytest.mark.django_db
def test_template_service_refuses_zero_exercises():
    user = User.objects.create_user("svc@uca.edu", password="password123")
    with pytest.raises(ValidationError):
        create_template(owner=user, name="Empty", rows=[])
    assert not WorkoutTemplate.objects.exists()

    bench = _exercise("Bench Press")
    template = create_template(
        owner=user, name="Push", rows=[PlannedExercise(exercise_id=bench.pk)]
    )
    with pytest.raises(ValidationError):
        replace_template_exercises(template, [])
    assert template.template_exercises.count() == 1


@pytest.mark.django_db
def test_last_exercise_of_a_template_cannot_be_deleted(client):
    user = _sign_in(client)
    bench = _exercise("Bench Press")
    fly = _exercise("Cable Fly")
    template = _template(user, "Push day", [bench, fly])
    first, last = template.template_exercises.order_by("position")

    client.post(reverse("workouts:row_delete", args=[first.pk]))
    assert list(template.template_exercises.all()) == [last]
    client.post(reverse("workouts:row_delete", args=[last.pk]))
    assert list(template.template_exercises.all()) == [last]


@pytest.mark.django_db
def test_home_hides_templates_with_no_exercises(client):
    user = _sign_in(client)
    bench = _exercise("Bench Press")
    WorkoutTemplate.objects.create(name="Ghost plan", owner=user)
    _template(user, "Real plan", [bench])

    body = client.get(reverse("core:home")).content.decode()
    assert "Real plan" in body
    assert "Ghost plan" not in body
    assert "0 exercises" not in body


@pytest.mark.django_db
def test_cleanup_empty_templates_dry_run_and_apply():
    user = User.objects.create_user("clean@uca.edu", password="password123")
    other = User.objects.create_user("other@uca.edu", password="password123")
    bench = _exercise("Bench Press")
    fly = _exercise("Cable Fly")

    empty_dup = WorkoutTemplate.objects.create(name="Push day", owner=user)
    full = _template(user, "Push day", [bench])
    session = WorkoutSession.objects.create(
        user=user, name="Push day", template=empty_dup
    )
    lonely = WorkoutTemplate.objects.create(name="Forgotten", owner=user)
    used_empty = WorkoutTemplate.objects.create(name="Used once", owner=user)
    WorkoutSession.objects.create(user=user, name="Used once", template=used_empty)
    differs = _template(user, "Legs", [bench])
    differs_too = _template(user, "Legs", [fly])
    someone_else = _template(other, "Push day", [bench])
    official_empty = WorkoutTemplate.objects.create(name="Draft", owner=None)

    out = StringIO()
    call_command("cleanup_empty_templates", "--dry-run", stdout=out)
    text = out.getvalue()
    assert f"merge #{empty_dup.pk}" in text
    assert f"delete empty #{lonely.pk}" in text
    assert "1 merged, 1 empty deleted, 1 duplicates skipped" in text
    assert WorkoutTemplate.objects.count() == 8

    call_command("cleanup_empty_templates", "--apply", stdout=StringIO())
    remaining = set(WorkoutTemplate.objects.values_list("pk", flat=True))
    assert remaining == {
        full.pk,
        used_empty.pk,
        differs.pk,
        differs_too.pk,
        someone_else.pk,
        official_empty.pk,
    }
    session.refresh_from_db()
    assert session.template_id == full.pk

    # Running again changes nothing.
    again = StringIO()
    call_command("cleanup_empty_templates", "--apply", stdout=again)
    assert "0 merged, 0 empty deleted" in again.getvalue()


@pytest.mark.django_db
def test_session_keeps_working_after_its_template_is_deleted():
    user = User.objects.create_user("setnull@uca.edu", password="password123")
    bench = _exercise("Bench Press")
    template = _template(user, "Push day", [bench])
    session, _created = start_session(user, template=template)
    template.delete()
    session.refresh_from_db()
    assert session.template_id is None
    assert finish_session(session) is None
