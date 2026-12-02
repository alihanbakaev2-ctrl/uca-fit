"""Numbers for the manager overview."""

from __future__ import annotations

from datetime import datetime, time, timedelta

from django.db.models import Count
from django.utils import timezone

from accounts.models import User
from gym.models import CheckIn
from gym.services import crowd_snapshot, hourly_checkin_chart
from tracking.models import SessionSet, WorkoutSession


def _start(day) -> datetime:
    return timezone.make_aware(datetime.combine(day, time.min))


def overview() -> dict:
    today = timezone.localdate()
    week_start = today - timedelta(days=today.weekday())
    today_start = _start(today)
    tomorrow = _start(today + timedelta(days=1))
    week = _start(week_start)
    next_week = _start(week_start + timedelta(days=7))
    checked_in = set(
        CheckIn.objects.filter(
            checked_in_at__gte=week,
            checked_in_at__lt=next_week,
        ).values_list("user_id", flat=True)
    )
    trained = set(
        WorkoutSession.objects.filter(
            started_at__gte=week,
            started_at__lt=next_week,
        ).values_list("user_id", flat=True)
    )
    active = checked_in | trained
    exercises = (
        SessionSet.objects.filter(completed_at__isnull=False)
        .values("exercise__name")
        .annotate(total=Count("id"))
        .order_by("-total", "exercise__name")[:5]
    )
    templates = (
        WorkoutSession.objects.filter(template__isnull=False)
        .values("template__name")
        .annotate(total=Count("id"))
        .order_by("-total", "template__name")[:5]
    )
    return {
        "checkins_today": CheckIn.objects.filter(
            checked_in_at__gte=today_start,
            checked_in_at__lt=tomorrow,
        ).count(),
        "occupancy": crowd_snapshot(),
        "active_members": len(active),
        "new_signups": User.objects.filter(
            date_joined__gte=week,
            date_joined__lt=next_week,
        ).count(),
        "exercises": list(exercises),
        "templates": list(templates),
        "peak_chart": hourly_checkin_chart(),
    }
