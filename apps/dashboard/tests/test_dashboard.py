"""Manager dashboard access, suggestions, and demo videos."""

from __future__ import annotations

from decimal import Decimal

import pytest
from django.contrib import admin
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from accounts.models import User
from core.choices import ExperienceLevel
from exercises.models import (
    VIDEO_MAX_BYTES,
    Exercise,
    ExerciseCategory,
    ExerciseStatus,
    Muscle,
    validate_demo_video,
)
from gym.loading import profile_for
from gym.models import GymEquipment
from tracking.models import SessionSet, WorkoutSession
from workouts.models import WorkoutTemplate


def _person(client, email: str, *, manager: bool = False) -> User:
    user = User.objects.create_user(
        email,
        password="password123",
        is_gym_manager=manager,
    )
    user.profile.onboarding_completed = True
    user.profile.save(update_fields=["onboarding_completed"])
    client.force_login(user)
    return user


def _exercise(**overrides) -> Exercise:
    values = {
        "name": "Desk Press",
        "primary_muscle": Muscle.CHEST,
        "equipment_type": "dumbbell",
        "difficulty": ExperienceLevel.BEGINNER,
        "category": ExerciseCategory.STRENGTH,
        "status": ExerciseStatus.OFFICIAL,
        "is_custom": False,
        "is_active": True,
    }
    values.update(overrides)
    return Exercise.objects.create(**values)


@pytest.mark.django_db
def test_members_cannot_open_the_dashboard(client):
    _person(client, "member@uca.edu")
    response = client.get(reverse("manage:overview"))
    assert response.status_code == 403
    blocked = client.post(reverse("manage:checkins"))
    assert blocked.status_code == 403


@pytest.mark.django_db
def test_manager_overview_and_admin_branding(client):
    _person(client, "manager@uca.edu", manager=True)
    page = client.get(reverse("manage:overview"))
    assert page.status_code == 200
    assert b"Today's check-ins" in page.content
    assert b"Peak hours" in page.content
    assert admin.site.site_header == "UCA Fit Admin"
    login = client.get("/admin/login/")
    assert b"UCA Fit Admin" in login.content


@pytest.mark.django_db
def test_approve_and_reject_member_suggestions(client):
    _person(client, "manager@uca.edu", manager=True)
    pending = _exercise(
        name="Hidden Curl",
        status=ExerciseStatus.PENDING,
        is_custom=True,
    )
    other = _exercise(
        name="Floor Dip",
        status=ExerciseStatus.PENDING,
        is_custom=True,
    )
    approved = client.post(
        reverse("manage:exercise_moderate", args=[pending.pk]),
        {"action": "approve"},
    )
    assert approved.status_code == 302
    pending.refresh_from_db()
    assert pending.status == ExerciseStatus.OFFICIAL
    assert pending.is_custom is False
    assert pending.is_active is True

    rejected = client.post(
        reverse("manage:exercise_moderate", args=[other.pk]),
        {"action": "reject"},
    )
    assert rejected.status_code == 302
    other.refresh_from_db()
    assert other.status == ExerciseStatus.REJECTED


@pytest.mark.django_db
def test_video_upload_validation_and_coverage(client):
    _person(client, "manager@uca.edu", manager=True)
    ready = _exercise(name="Bench")
    missing = _exercise(name="Row")

    class BigUpload:
        name = "long.mp4"
        size = VIDEO_MAX_BYTES + 1

    with pytest.raises(ValidationError):
        validate_demo_video(BigUpload())
    with pytest.raises(ValidationError):
        validate_demo_video(SimpleUploadedFile("notes.txt", b"hello"))

    bad = client.post(
        reverse("manage:video", args=[ready.pk]),
        {"action": "upload", "video_file": SimpleUploadedFile("notes.txt", b"hello")},
    )
    assert bad.status_code == 302
    ready.refresh_from_db()
    assert ready.has_video is False

    good = client.post(
        reverse("manage:video", args=[ready.pk]),
        {
            "action": "upload",
            "video_file": SimpleUploadedFile("demo.mp4", b"video-bytes"),
        },
    )
    assert good.status_code == 302
    ready.refresh_from_db()
    assert ready.has_video is True

    page = client.get(reverse("manage:videos"))
    assert b"1 of 2 have videos" in page.content
    assert b"portrait" in page.content.lower()
    assert missing.name.encode() in page.content


@pytest.mark.django_db
def test_delete_is_blocked_when_sets_exist_and_equipment_feeds_the_logger(client):
    member = _person(client, "member@uca.edu")
    client.logout()
    _person(client, "manager@uca.edu", manager=True)
    exercise = _exercise(name="Dumbbell Press")
    session = WorkoutSession.objects.create(user=member, name="Push")
    SessionSet.objects.create(
        session=session,
        exercise=exercise,
        set_number=1,
        reps=8,
        weight_kg=Decimal("12.00"),
    )
    blocked = client.post(reverse("manage:exercise_delete", args=[exercise.pk]))
    assert blocked.status_code == 302
    assert Exercise.objects.filter(pk=exercise.pk).exists()

    created = client.post(
        reverse("manage:equipment_new"),
        {
            "name": "Dumbbell 12 kg",
            "equipment_type": "dumbbell",
            "quantity": 2,
            "is_available": "on",
            "notes": "",
            "config_text": '{"weight_kg": 12}',
        },
    )
    assert created.status_code == 302
    assert GymEquipment.objects.filter(name="Dumbbell 12 kg").exists()
    labels = [row["label"] for row in profile_for(exercise)["options"]]
    assert "12 kg per dumbbell" in labels

    workout = WorkoutTemplate.objects.create(owner=None, name="Upper", is_public=True)
    inactive = _exercise(name="Old Curl", is_active=False)
    refused = client.post(
        reverse("workouts:add_exercise", args=[workout.pk]),
        {"exercise": inactive.pk},
    )
    assert refused.status_code == 404
    assert workout.template_exercises.count() == 0
