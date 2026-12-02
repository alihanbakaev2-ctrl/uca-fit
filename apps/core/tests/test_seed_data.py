"""seed_data loads the Naryn catalog and can be run twice."""

from __future__ import annotations

from decimal import Decimal

import pytest
from django.core.management import call_command

from accounts.fixtures.demo_users import DEMO_PASSWORD
from accounts.models import User
from achievements.models import Achievement
from exercises.fixtures.catalog_source import build_rows
from exercises.models import Exercise
from gym.models import GymEquipment, GymHours, GymSettings, PlateInventory
from workouts.models import Program, ProgramDay, TemplateExercise, WorkoutTemplate


@pytest.mark.django_db
def test_seed_data_is_idempotent(capsys):
    User.objects.create_user("student@uca.edu", password="password123")
    expected = build_rows()

    call_command("seed_data")
    call_command("seed_data")

    assert User.objects.filter(email="student@uca.edu").count() == 1
    assert Exercise.objects.filter(is_custom=False).count() == len(expected)
    assert Exercise.objects.filter(is_custom=False, is_active=True).count() == sum(
        row["is_active"] for row in expected
    )
    assert (
        WorkoutTemplate.objects.filter(owner__isnull=True, is_public=True).count() == 9
    )
    assert Program.objects.filter(is_official=True).count() == 3
    assert Achievement.objects.count() == 11
    assert Achievement.objects.filter(key="class-regular").count() == 0
    assert GymHours.objects.count() == 7
    assert GymEquipment.objects.count() > 0
    assert GymSettings.objects.get(pk=1).name == "UCA Gym"
    assert GymSettings.objects.get(pk=1).capacity is None

    plates = PlateInventory.objects.all()
    total = sum((row.weight_kg * row.count for row in plates), Decimal("0"))
    assert total == Decimal("137.5")

    inactive = Exercise.objects.get(slug="barbell-back-squat")
    assert inactive.is_active is False
    assert "squat rack" in inactive.manager_note
    assert (
        TemplateExercise.objects.filter(
            template__owner__isnull=True,
            exercise__is_active=False,
        ).count()
        == 0
    )

    for exercise in Exercise.objects.filter(is_custom=False, is_active=True):
        assert exercise.description
        assert 4 <= len(exercise.instructions) <= 5
        assert len(exercise.tips) == 2

    beginner = Program.objects.get(name="Beginner 4-Week Full Body")
    assert beginner.days.count() == 28
    assert beginner.days.filter(template__isnull=True).count() == 16
    assert set(
        beginner.days.exclude(template=None).values_list("template__name", flat=True)
    ) == {"Full Body A", "Full Body B"}

    ppl = Program.objects.get(name="Push Pull Legs 8-Week")
    assert ppl.days.count() == 56
    assert ppl.days.filter(template__isnull=True).count() == 8

    upper_lower = Program.objects.get(name="Upper/Lower Strength 6-Week")
    assert upper_lower.days.count() == 42
    assert upper_lower.days.filter(template__name="Upper").count() == 12
    assert upper_lower.days.filter(template__name="Lower").count() == 12

    dorm = WorkoutTemplate.objects.get(name="20-minute Bodyweight Dorm Workout")
    assert dorm.est_duration_min == 20
    assert dorm.template_exercises.filter(superset_group=1).count() == 2
    assert ProgramDay.objects.filter(template=dorm).count() == 0

    member = User.objects.get(email="member@uca.edu")
    manager = User.objects.get(email="manager@uca.edu")
    assert member.is_gym_manager is False
    assert member.check_password(DEMO_PASSWORD)
    assert manager.is_gym_manager is True
    assert manager.is_staff is True
    assert manager.is_superuser is False
    assert manager.check_password(DEMO_PASSWORD)

    output = capsys.readouterr().out
    assert "member@uca.edu" in output
    assert "manager@uca.edu" in output
    assert DEMO_PASSWORD in output
