"""Crowd estimate and the entrance QR."""

from __future__ import annotations

from datetime import datetime, time, timedelta
from decimal import Decimal

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from achievements.models import Challenge, ChallengeMetric, ChallengeParticipant
from gym.models import CheckIn, GymSettings
from gym.services import BUSY, MODERATE, QUIET, crowd_label, crowd_snapshot
from tracking.models import WorkoutSession


def _member(email: str) -> User:
    user = User.objects.create_user(email, password="password123")
    user.profile.onboarding_completed = True
    user.profile.save(update_fields=["onboarding_completed"])
    return user


@pytest.mark.parametrize(
    ("present", "capacity", "level"),
    [
        (0, 10, QUIET),
        (3, 10, QUIET),
        (33, 100, QUIET),
        (34, 100, MODERATE),
        (4, 10, MODERATE),
        (66, 100, MODERATE),
        (67, 100, BUSY),
        (7, 10, BUSY),
        (10, 10, BUSY),
    ],
)
def test_crowd_thresholds(present, capacity, level):
    assert crowd_label(present, capacity) == level


@pytest.mark.django_db
def test_crowd_counts_open_checkins_from_the_last_30_minutes():
    gym = GymSettings.load()
    gym.capacity = 10
    gym.save()
    moment = timezone.now()
    for index in range(4):
        member = _member(f"inside{index}@uca.edu")
        CheckIn.objects.create(
            user=member,
            checked_in_at=moment - timedelta(minutes=5),
        )
    left = _member("left-campus@uca.edu")
    CheckIn.objects.create(
        user=left,
        checked_in_at=moment - timedelta(minutes=5),
        checked_out_at=moment - timedelta(minutes=1),
    )
    earlier = _member("earlier-campus@uca.edu")
    CheckIn.objects.create(
        user=earlier,
        checked_in_at=moment - timedelta(minutes=31),
    )
    snapshot = crowd_snapshot(moment)
    assert snapshot["present"] == 4
    assert snapshot["capacity"] == 10
    assert snapshot["level"] == MODERATE


@pytest.mark.django_db
def test_crowd_says_capacity_is_unset_when_the_gym_has_no_number():
    gym = GymSettings.load()
    gym.capacity = None
    gym.save()
    snapshot = crowd_snapshot()
    assert snapshot["capacity"] is None
    assert snapshot["level"] == "unset"


@pytest.mark.django_db
def test_entrance_checkin_is_idempotent(client, settings):
    settings.GYM_CHECKIN_TOKEN = "front-door"
    member = _member("door@uca.edu")
    client.force_login(member)
    missing = client.get(reverse("gym:entrance", args=["nope"]))
    assert missing.status_code == 404
    page = client.get(reverse("gym:entrance", args=["front-door"]))
    assert page.status_code == 200
    assert b"Check in" in page.content
    first = client.post(reverse("gym:entrance", args=["front-door"]))
    second = client.post(reverse("gym:entrance", args=["front-door"]))
    assert first.status_code == 302
    assert second.status_code == 302
    assert CheckIn.objects.filter(user=member, checked_out_at__isnull=True).count() == 1


@pytest.mark.django_db
def test_finished_session_updates_challenge_progress():
    member = _member("challenger@uca.edu")
    today = timezone.localdate()
    challenge = Challenge.objects.create(
        title="Show up",
        metric=ChallengeMetric.WORKOUTS,
        target_value=Decimal("4"),
        start_date=today - timedelta(days=1),
        end_date=today + timedelta(days=7),
    )
    entry = ChallengeParticipant.objects.create(
        challenge=challenge,
        user=member,
        progress=Decimal("0"),
    )
    moment = timezone.make_aware(datetime.combine(today, time(15, 0)))
    WorkoutSession.objects.create(
        user=member,
        name="Noon lift",
        started_at=moment,
        ended_at=moment + timedelta(minutes=40),
    )
    entry.refresh_from_db()
    assert entry.progress == Decimal("1")
