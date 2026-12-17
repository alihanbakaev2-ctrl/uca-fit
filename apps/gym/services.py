"""Crowd, check-ins, and the home dashboard for the Naryn gym."""

from __future__ import annotations

import hmac
from datetime import date, datetime, timedelta
from decimal import Decimal

from django.conf import settings
from django.db import transaction
from django.db.models import Count
from django.db.models.functions import ExtractHour, TruncDate
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from achievements.services import active_challenge_cards
from tracking.logger import open_session
from tracking.models import WorkoutSession
from tracking.services import local_zone, streaks
from workouts.services import get_todays_workout

from .models import CheckIn, GymEquipment, GymSettings, PlateInventory

QUIET = "quiet"
MODERATE = "moderate"
BUSY = "busy"
QUIET_RATIO = Decimal("0.33")
MODERATE_RATIO = Decimal("0.66")
CROWD_WINDOW = timedelta(minutes=30)
CHART_HOURS = range(6, 23)
RULES_BANNER_DISMISSED = "gym_rules_banner_dismissed"
FLOOR_TYPE_ORDER = (
    ("dumbbell", _("Dumbbell")),
    ("kettlebell", _("Kettlebell")),
    ("bar", _("Bar")),
    ("plate", _("Plate")),
    ("machine", _("Machine")),
    ("leg_press", _("Leg press")),
    ("bench", _("Bench")),
    ("pullup", _("Pull-up bar")),
    ("cardio", _("Cardio")),
)
_BLUE = "#4CC9FF"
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
        "crowd": crowd_snapshot(),
        "goal": goal,
        "streak": goal["streak"],
    }


def gym_page(user, session=None) -> dict:
    gym_settings = GymSettings.load()
    return {
        "crowd": crowd_snapshot(),
        "settings": gym_settings,
        "equipment": list(GymEquipment.objects.all()),
        "plates": list(PlateInventory.objects.all()),
        "visit": current_visit(user),
        "can_print_entrance": user_can_post_entrance(user),
        "entrance_token": str(getattr(settings, "GYM_CHECKIN_TOKEN", "") or ""),
        "challenges": active_challenge_cards(user),
        "show_rules_banner": show_rules_banner(session, gym_settings),
    }


def show_rules_banner(session, gym_settings: GymSettings | None = None) -> bool:
    """True until the member dismisses the post-onboarding rules notice."""

    settings_row = gym_settings or GymSettings.load()
    if not str(settings_row.rules or "").strip():
        return False
    if session is None:
        return True
    return not bool(session.get(RULES_BANNER_DISMISSED))


def equipment_page() -> dict:
    """Group floor equipment by type for the member catalog."""

    items = list(GymEquipment.objects.all())
    by_type: dict[str, list[GymEquipment]] = {}
    for item in items:
        by_type.setdefault(item.equipment_type, []).append(item)

    groups = []
    seen: set[str] = set()
    for type_key, label in FLOOR_TYPE_ORDER:
        if type_key == "plate":
            continue
        typed = by_type.get(type_key)
        if not typed:
            continue
        groups.append({"type": type_key, "label": label, "items": typed})
        seen.add(type_key)
    for type_key, typed in by_type.items():
        if type_key in seen or type_key == "plate":
            continue
        groups.append(
            {
                "type": type_key,
                "label": type_key.replace("_", " ").title(),
                "items": typed,
            }
        )

    return {
        "groups": groups,
        "plates": list(PlateInventory.objects.all()),
        "plate_pool": next(
            (item for item in items if item.equipment_type == "plate"),
            None,
        ),
    }


def _aware(moment: datetime) -> datetime:
    if timezone.is_aware(moment):
        return moment
    return timezone.make_aware(moment, local_zone())
