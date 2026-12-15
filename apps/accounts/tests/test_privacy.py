"""Privacy notice, signup acknowledgement, export, and account deletion."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from io import BytesIO
from pathlib import Path

import pytest
from django.contrib.auth.models import Permission
from django.core.files.base import ContentFile
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from accounts.models import User
from achievements.models import (
    Achievement,
    Challenge,
    ChallengeParticipant,
    UserAchievement,
)
from core.choices import ExperienceLevel
from exercises.models import (
    EquipmentType,
    Exercise,
    ExerciseCategory,
    FavoriteExercise,
    Muscle,
)
from tracking.models import BodyMetric, ProgressPhoto, SessionSet, WorkoutSession

PASSWORD = "Campus-fit-2026"


def _png() -> bytes:
    image = Image.new("RGB", (8, 8), (10, 20, 30))
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _ready(email: str, **extra) -> User:
    user = User.objects.create_user(email, password="password123", **extra)
    user.profile.onboarding_completed = True
    user.profile.save(update_fields=["onboarding_completed"])
    return user


def _exercise(name: str, *, owner: User | None = None) -> Exercise:
    return Exercise.objects.create(
        name=name,
        primary_muscle=Muscle.BICEPS,
        equipment_type=EquipmentType.DUMBBELL,
        difficulty=ExperienceLevel.BEGINNER,
        category=ExerciseCategory.STRENGTH,
        is_custom=owner is not None,
        created_by=owner,
    )


def _photo(user: User, name: str) -> ProgressPhoto:
    photo = ProgressPhoto(user=user, date=date(2026, 6, 1))
    photo.image.save(name, ContentFile(_png()), save=True)
    return photo


def _personal_rows(user: User, *, workout: str, weight: str, custom_name: str):
    shared = Exercise.objects.get(name="Shared Squat")
    session = WorkoutSession.objects.create(
        user=user,
        name=workout,
        started_at=timezone.now(),
    )
    SessionSet.objects.create(
        session=session,
        exercise=shared,
        set_number=1,
        reps=8,
        weight_kg=Decimal("40.00"),
    )
    BodyMetric.objects.create(
        user=user,
        date=date(2026, 6, 1),
        weight_kg=Decimal(weight),
    )
    photo = _photo(user, f"{user.pk}.png")
    custom = _exercise(custom_name, owner=user)
    FavoriteExercise.objects.create(user=user, exercise=custom)
    achievement = Achievement.objects.create(
        key=f"badge-{user.pk}", name=f"Badge {user.pk}"
    )
    UserAchievement.objects.create(user=user, achievement=achievement)
    challenge = Challenge.objects.create(
        title=f"Challenge {user.pk}",
        metric="workouts",
        target_value=Decimal("3"),
        start_date=date(2026, 6, 1),
        end_date=date(2026, 6, 30),
    )
    ChallengeParticipant.objects.create(
        challenge=challenge,
        user=user,
        progress=Decimal("1"),
    )
    return photo


@override_settings(PRIVACY_CONTACT_EMAIL="privacy-office@uca.edu")
@pytest.mark.django_db
def test_privacy_notice_is_public_and_linked(client):
    page = client.get(reverse("core:privacy"))
    text = page.content.decode()
    assert page.status_code == 200
    assert "reviewed by UCA before launch" in text
    assert "privacy-office@uca.edu" in text
    for phrase in (
        "name",
        "email",
        "faculty",
        "workouts",
        "body measurements",
        "progress photos",
        "track your training",
        "Only you",
        "Gym managers",
        "aggregate usage",
        "never see your private photos",
        "until you delete your account",
    ):
        assert phrase in text

    signup = client.get(reverse("account_signup"))
    login = client.get(reverse("account_login"))
    privacy = reverse("core:privacy").encode()
    assert privacy in signup.content
    assert privacy in login.content

    fresh = User.objects.create_user("fresh@uca.edu", password="password123")
    assert fresh.profile.onboarding_completed is False
    client.force_login(fresh)
    assert client.get(reverse("core:privacy")).status_code == 200

    member = _ready("reader@uca.edu")
    client.force_login(member)
    profile = client.get(reverse("accounts:profile"))
    assert privacy in profile.content
    assert b"Download my data" in profile.content
    assert b"Delete my account" in profile.content


@pytest.mark.django_db
def test_signup_checkbox_is_required_and_starts_unticked(client):
    page = client.get(reverse("account_signup"))
    content = page.content
    start = content.find(b'id="id_privacy_notice"')
    tag = content[content.rfind(b"<input", 0, start) : content.find(b">", start) + 1]
    assert b"checked" not in tag
    assert b"I have read the privacy notice" in content

    missing = client.post(
        reverse("account_signup"),
        {
            "email": "new@uca.edu",
            "password1": PASSWORD,
            "password2": PASSWORD,
        },
    )
    assert missing.status_code == 200
    assert not User.objects.filter(email="new@uca.edu").exists()

    created = client.post(
        reverse("account_signup"),
        {
            "email": "new@uca.edu",
            "password1": PASSWORD,
            "password2": PASSWORD,
            "privacy_notice": "on",
        },
    )
    assert created.status_code == 302
    user = User.objects.get(email="new@uca.edu")
    assert user.profile.privacy_accepted_at is not None


@pytest.mark.django_db
def test_export_includes_only_this_members_workouts_and_measurements(client):
    _exercise("Shared Squat")
    member = _ready("member@uca.edu")
    other = _ready("other@uca.edu")
    _personal_rows(
        member, workout="Member Push", weight="91.25", custom_name="Member Curl"
    )
    _personal_rows(
        other, workout="Other Pull", weight="62.50", custom_name="Other Curl"
    )

    client.force_login(member)
    response = client.get(reverse("accounts:export"))
    body = response.content.decode()
    assert response.status_code == 200
    assert response["Content-Type"].startswith("application/json")
    assert "attachment" in response["Content-Disposition"]
    assert "Member Push" in body
    assert "91.25" in body
    assert "Other Pull" not in body
    assert "62.50" not in body


@pytest.mark.django_db
def test_delete_account_removes_files_and_leaves_other_members(client):
    _exercise("Shared Squat")
    member = _ready("member@uca.edu")
    other = _ready("other@uca.edu")
    member_photo = _personal_rows(
        member,
        workout="Member Push",
        weight="91.25",
        custom_name="Member Curl",
    )
    other_photo = _personal_rows(
        other,
        workout="Other Pull",
        weight="62.50",
        custom_name="Other Curl",
    )
    member_file = Path(member_photo.image.path)
    other_file = Path(other_photo.image.path)
    assert member_file.is_file()
    assert other_file.is_file()

    client.force_login(member)
    page = client.get(reverse("accounts:delete"))
    assert b"progress photos" in page.content
    refused = client.post(reverse("accounts:delete"), {"password": "wrong-password"})
    assert refused.status_code == 200
    assert User.objects.filter(pk=member.pk).exists()

    deleted = client.post(reverse("accounts:delete"), {"password": "password123"})
    assert deleted.status_code == 302
    assert not User.objects.filter(pk=member.pk).exists()
    assert not member_file.exists()
    assert not Exercise.objects.filter(name="Member Curl").exists()
    assert not WorkoutSession.objects.filter(name="Member Push").exists()
    assert not SessionSet.objects.filter(session__user_id=member.pk).exists()
    assert not BodyMetric.objects.filter(user_id=member.pk).exists()
    assert not ProgressPhoto.objects.filter(user_id=member.pk).exists()
    assert not FavoriteExercise.objects.filter(user_id=member.pk).exists()
    assert not UserAchievement.objects.filter(user_id=member.pk).exists()
    assert not ChallengeParticipant.objects.filter(user_id=member.pk).exists()

    assert User.objects.filter(pk=other.pk).exists()
    assert other_file.is_file()
    assert Exercise.objects.filter(name="Other Curl", created_by=other).exists()
    assert Exercise.objects.filter(name="Shared Squat").exists()
    assert WorkoutSession.objects.filter(user=other, name="Other Pull").exists()
    assert SessionSet.objects.filter(session__user=other).exists()
    assert BodyMetric.objects.filter(user=other, weight_kg=Decimal("62.50")).exists()
    assert ProgressPhoto.objects.filter(pk=other_photo.pk).exists()
    assert FavoriteExercise.objects.filter(user=other).exists()
    assert UserAchievement.objects.filter(user=other).exists()
    assert ChallengeParticipant.objects.filter(user=other).exists()


@pytest.mark.django_db
def test_managers_cannot_view_member_photos_or_measurements(client):
    member = _ready("lifter@uca.edu")
    manager = _ready("manager@uca.edu", is_staff=True, is_gym_manager=True)
    manager.user_permissions.add(
        *Permission.objects.filter(
            codename__in=["view_bodymetric", "view_progressphoto"]
        )
    )
    photo = _photo(member, "private.png")
    BodyMetric.objects.create(
        user=member,
        date=date(2026, 6, 2),
        weight_kg=Decimal("91.25"),
    )

    client.force_login(manager)
    progress = client.get(reverse("tracking:progress"))
    chart = client.get(reverse("tracking:chart_body"))
    assert progress.status_code == 200
    assert b"91.25" not in progress.content
    assert b"91.25" not in chart.content
    assert client.get(reverse("tracking:photo", args=[photo.pk])).status_code == 404
    assert (
        client.get(reverse("admin:tracking_bodymetric_changelist")).status_code == 403
    )
    assert (
        client.get(reverse("admin:tracking_progressphoto_changelist")).status_code
        == 403
    )

    client.force_login(member)
    own = client.get(reverse("tracking:photo", args=[photo.pk]))
    assert own.status_code == 200
