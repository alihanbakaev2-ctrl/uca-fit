"""Hours, crowd, and the home dashboard for the Naryn gym."""

from __future__ import annotations

import hmac
from datetime import date, datetime, timedelta
from decimal import Decimal

from django.conf import settings
from django.db import transaction
from django.db.models import Count
from django.db.models.functions import ExtractHour, TruncDate
from django.utils import timezone

from achievements.services import active_challenge_cards
from tracking.logger import open_session
from tracking.models import WorkoutSession
from tracking.services import local_zone, streaks
from workouts.services import get_todays_workout

from .models import (
    Announcement,
    CheckIn,
    GymEquipment,
    GymHours,
    GymSettings,
    PlateInventory,
    SpecialClosure,
)

QUIET = "quiet"
MODERATE = "moderate"
BUSY = "busy"
QUIET_RATIO = Decimal("0.33")
MODERATE_RATIO = Decimal("0.66")
CROWD_WINDOW = timedelta(minutes=30)
CHART_HOURS = range(6, 23)
_BLUE = "#0B3D91"
_TICK = "#94a3b8"


def token_matches(token: str) -> bool:
    expected = str(getattr(settings, "GYM_CHECKIN_TOKEN", "") or "")
    if not expected or not token:
        return False
    try:
        return hmac.compare_digest(token, expected)
    except TypeError:
        return False


def user_can_post_entrance(user) -> bool:
    return bool(user.is_superuser or getattr(user, "is_gym_manager", False))


def gym_status(at: datetime | None = None) -> dict:
    """Open or closed for the local clock, including a closing countdown."""

    moment = timezone.localtime(at or timezone.now(), local_zone())
    today = moment.date()
    special = SpecialClosure.objects.filter(date=today).first()
    hours = GymHours.objects.filter(day_of_week=today.weekday()).first()
    open_time = None if hours is None else hours.open_time
    close_time = None if hours is None else hours.close_time
    closed_all_day = bool(hours and hours.is_closed)
    note = ""
    if special is not None:
        note = special.reason
        if special.has_custom_hours:
            open_time = special.open_time
            close_time = special.close_time
            closed_all_day = False
        else:
            closed_all_day = True
    is_open = False
    opens_later = False
    closes_hours = None
    closes_minutes = None
    if not closed_all_day and open_time is not None and close_time is not None:
        start = _aware(datetime.combine(today, open_time))
        end = _aware(datetime.combine(today, close_time))
        if start <= moment < end:
            is_open = True
            remaining = int((end - moment).total_seconds())
            closes_hours, remainder = divmod(remaining, 3600)
            closes_minutes = f"{remainder // 60:02d}"
        elif moment < start:
            opens_later = True
    return {
        "is_open": is_open,
        "opens_later": opens_later,
        "open_time": open_time,
        "close_time": close_time,
        "closes_hours": closes_hours,
        "closes_minutes": closes_minutes,
        "closure": special if closed_all_day else None,
        "note": note,
        "hours": hours,
    }


def crowd_label(present: int, capacity: int) -> str:
    """Quiet through 33% of capacity, moderate through 66%, then busy."""

    if capacity <= 0:
        return BUSY if present else QUIET
    ratio = Decimal(present) / Decimal(capacity)
    if ratio <= QUIET_RATIO:
        return QUIET
    if ratio <= MODERATE_RATIO:
        return MODERATE
    return BUSY


def present_count(at: datetime | None = None) -> int:
    """Distinct members still inside who checked in during the last 30 minutes."""

    moment = at or timezone.now()
    if timezone.is_naive(moment):
        moment = _aware(moment)
    window_start = moment - CROWD_WINDOW
    return (
        CheckIn.objects.filter(
            checked_in_at__gte=window_start,
            checked_in_at__lte=moment,
            checked_out_at__isnull=True,
        )
        .values("user_id")
        .distinct()
        .count()
    )


def crowd_snapshot(at: datetime | None = None) -> dict:
    capacity = GymSettings.load().capacity
    present = present_count(at)
    if capacity is None:
        return {"present": present, "capacity": None, "level": "unset"}
    return {
        "present": present,
        "capacity": capacity,
        "level": crowd_label(present, capacity),
    }


def hourly_checkin_chart() -> dict:
    """Average check-ins by local hour, across days that have any visit."""

    zone = local_zone()
    rows = (
        CheckIn.objects.annotate(
            day=TruncDate("checked_in_at", tzinfo=zone),
            hour=ExtractHour("checked_in_at", tzinfo=zone),
        )
        .values("day", "hour")
        .annotate(visits=Count("id"))
    )
    totals = {hour: 0 for hour in CHART_HOURS}
    days: set[date] = set()
    for row in rows:
        if row["day"] is None or row["hour"] is None:
            continue
        days.add(row["day"])
        if row["hour"] in totals:
            totals[row["hour"]] += row["visits"]
    divisor = len(days) or 1
    labels = [f"{hour:02d}" for hour in CHART_HOURS]
    values = [round(totals[hour] / divisor, 2) for hour in CHART_HOURS]
    return {
        "type": "bar",
        "data": {
            "labels": labels,
            "datasets": [
                {
                    "label": "Check-ins",
                    "data": values,
                    "backgroundColor": _BLUE,
                }
            ],
        },
        "options": {
            "responsive": True,
            "maintainAspectRatio": False,
            "plugins": {"legend": {"display": False}},
            "scales": {
                "x": {
                    "ticks": {"color": _TICK},
                    "grid": {"color": "rgba(148,163,184,0.25)"},
                },
                "y": {
                    "beginAtZero": True,
                    "ticks": {"color": _TICK},
                    "grid": {"color": "rgba(148,163,184,0.25)"},
                },
            },
        },
    }


def current_visit(user) -> CheckIn | None:
    return (
        CheckIn.objects.filter(user=user, checked_out_at__isnull=True)
        .order_by("-checked_in_at", "-pk")
        .first()
    )


def check_in(user) -> CheckIn:
    with transaction.atomic():
        open_row = (
            CheckIn.objects.select_for_update()
            .filter(user=user, checked_out_at__isnull=True)
            .order_by("-checked_in_at", "-pk")
            .first()
        )
        if open_row is not None:
            return open_row
        return CheckIn.objects.create(user=user)


def check_out(user) -> CheckIn | None:
    with transaction.atomic():
        row = (
            CheckIn.objects.select_for_update()
            .filter(user=user, checked_out_at__isnull=True)
            .order_by("-checked_in_at", "-pk")
            .first()
        )
        if row is None:
            return None
        row.checked_out_at = timezone.now()
        row.save(update_fields=["checked_out_at"])
        return row


def weekly_goal(user, today: date | None = None) -> dict:
    today = today or timezone.localdate()
    start = today - timedelta(days=today.weekday())
    zone = local_zone()
    done = (
        WorkoutSession.objects.filter(user=user, ended_at__isnull=False)
        .annotate(day=TruncDate("ended_at", tzinfo=zone))
        .filter(day__gte=start, day__lte=today)
        .values("day")
        .distinct()
        .count()
    )
    goal = user.profile.days_per_week or 1
    percent = min(100, round(done * 100 / goal))
    current, _longest = streaks(user, today=today)
    return {"done": done, "goal": goal, "percent": percent, "streak": current}


def home_dashboard(user) -> dict:
    hour = timezone.localtime(timezone.now(), local_zone()).hour
    if hour < 12:
        greeting = "morning"
    elif hour < 17:
        greeting = "afternoon"
    else:
        greeting = "evening"
    name = user.profile.full_name.strip() or user.email.split("@", 1)[0]
    goal = weekly_goal(user)
    return {
        "greeting": greeting,
        "display_name": name,
        "today": get_todays_workout(user),
        "open_session": open_session(user),
        "status": gym_status(),
        "crowd": crowd_snapshot(),
        "goal": goal,
        "streak": goal["streak"],
        "announcements": list(
            Announcement.objects.filter(pinned=True).select_related("author")[:5]
        ),
    }


def gym_page(user) -> dict:
    today = timezone.localdate()
    return {
        "status": gym_status(),
        "crowd": crowd_snapshot(),
        "settings": GymSettings.load(),
        "hours": list(GymHours.objects.all()),
        "closures": list(
            SpecialClosure.objects.filter(date__gte=today).order_by("date")[:12]
        ),
        "equipment": list(GymEquipment.objects.all()),
        "plates": list(PlateInventory.objects.all()),
        "visit": current_visit(user),
        "can_print_entrance": user_can_post_entrance(user),
        "entrance_token": str(getattr(settings, "GYM_CHECKIN_TOKEN", "") or ""),
        "announcements": list(
            Announcement.objects.select_related("author").order_by(
                "-pinned",
                "-created_at",
            )[:20]
        ),
        "challenges": active_challenge_cards(user),
    }


def _aware(moment: datetime) -> datetime:
    if timezone.is_aware(moment):
        return moment
    return timezone.make_aware(moment, local_zone())
