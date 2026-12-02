"""Streak days follow the Asia/Bishkek calendar."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from django.utils import timezone

from accounts.models import User
from tracking.models import WorkoutSession
from tracking.services import streak_from_dates, workout_days

BISHKEK = ZoneInfo("Asia/Bishkek")


def test_current_streak_survives_until_yesterday_and_gaps_reset_it():
    today = date(2026, 11, 30)
    dates = [
        date(2026, 11, 1),
        date(2026, 11, 2),
        date(2026, 11, 3),
        date(2026, 11, 28),
        date(2026, 11, 29),
    ]

    current, longest = streak_from_dates(dates, today)

    assert current == 2
    assert longest == 3
    assert streak_from_dates([], today) == (0, 0)
    assert streak_from_dates([today], today) == (1, 1)
    assert streak_from_dates([today - timedelta(days=2)], today) == (0, 1)


@pytest.mark.django_db
def test_workout_days_use_bishkek_not_utc():
    user = User.objects.create_user("streak@uca.edu", password="password123")
    started = datetime(2026, 11, 2, 22, 0, tzinfo=ZoneInfo("UTC"))
    ended = datetime(2026, 11, 2, 23, 30, tzinfo=ZoneInfo("UTC"))
    WorkoutSession.objects.create(
        user=user,
        name="Late",
        started_at=started,
        ended_at=ended,
    )

    assert timezone.get_current_timezone_name() == "Asia/Bishkek"
    assert workout_days(user) == [date(2026, 11, 3)]
    assert BISHKEK.key == "Asia/Bishkek"
