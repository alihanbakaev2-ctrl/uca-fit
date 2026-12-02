"""Official catalog writes are limited to gym managers."""

from __future__ import annotations

import pytest
from django.contrib.admin.sites import AdminSite
from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import PermissionDenied
from django.test import RequestFactory

from accounts.models import User
from accounts.permissions import can_write_official_content
from core.choices import ExperienceLevel
from exercises.admin import ExerciseAdmin
from exercises.models import Exercise, ExerciseCategory, Muscle
from workouts.admin import WorkoutTemplateAdmin
from workouts.models import WorkoutTemplate


@pytest.mark.django_db
def test_only_managers_and_superusers_can_write_official_content():
    member = User.objects.create_user("member@uca.edu", password="password123")
    manager = User.objects.create_user(
        "manager@uca.edu",
        password="password123",
        is_gym_manager=True,
    )
    superuser = User.objects.create_superuser("root@uca.edu", password="password123")

    assert can_write_official_content(member) is False
    assert can_write_official_content(AnonymousUser()) is False
    assert can_write_official_content(manager) is True
    assert can_write_official_content(superuser) is True


@pytest.mark.django_db
def test_admin_blocks_students_from_official_catalog_rows():
    student = User.objects.create_user(
        "student@uca.edu",
        password="password123",
        is_staff=True,
    )
    request = RequestFactory().post("/admin/")
    request.user = student
    exercise_admin = ExerciseAdmin(Exercise, AdminSite())
    template_admin = WorkoutTemplateAdmin(WorkoutTemplate, AdminSite())

    official = Exercise(
        name="Back Squat",
        primary_muscle=Muscle.QUADRICEPS,
        equipment_type="barbell",
        difficulty=ExperienceLevel.BEGINNER,
        category=ExerciseCategory.STRENGTH,
        is_custom=False,
    )
    with pytest.raises(PermissionDenied):
        exercise_admin.save_model(request, official, None, False)

    custom = Exercise(
        name="My Squat",
        primary_muscle=Muscle.QUADRICEPS,
        equipment_type="barbell",
        difficulty=ExperienceLevel.BEGINNER,
        category=ExerciseCategory.STRENGTH,
        is_custom=True,
        created_by=student,
    )
    exercise_admin.save_model(request, custom, None, False)
    assert Exercise.objects.filter(name="My Squat", is_custom=True).exists()

    with pytest.raises(PermissionDenied):
        template_admin.save_model(
            request,
            WorkoutTemplate(name="Official Push", owner=None),
            None,
            False,
        )
