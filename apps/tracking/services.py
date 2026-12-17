"""Personal records and session volume.

A completed working set is a personal record when its volume (weight × reps)
or its Epley 1RM is strictly higher than every earlier completed working set
of that exercise for the same user. Warm-up sets never count. Flags are
recomputed in chronological order so an edit stays consistent.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import transaction
from django.db.models import Count, DecimalField, F, Max, Sum, Value
from django.db.models.functions import Coalesce, TruncDate, TruncWeek
from django.utils import timezone

from exercises.models import Muscle

from .models import SessionSet, WorkoutSession


def sync_after_set_change(
    *,
    session_id: int,
    exercise_id: int,
    previous_session_id: int | None = None,
    previous_exercise_id: int | None = None,
) -> None:
    user_id = _user_id(session_id)
    if user_id is not None:
        refresh_personal_records(user_id=user_id, exercise_id=exercise_id)
    refresh_session_volume(session_id)

    if previous_exercise_id and previous_exercise_id != exercise_id:
        previous_user = _user_id(previous_session_id or session_id)
        if previous_user is not None:
            refresh_personal_records(
                user_id=previous_user,
                exercise_id=previous_exercise_id,
            )
    if previous_session_id and previous_session_id != session_id:
        refresh_session_volume(previous_session_id)


def refresh_personal_records(*, user_id: int, exercise_id: int) -> None:
    sets = list(
        SessionSet.objects.filter(
            session__user_id=user_id,
            exercise_id=exercise_id,
        )
        .select_related("exercise")
        .order_by(F("completed_at").asc(nulls_last=True), "id")
    )
    best_volume: Decimal | None = None
    best_epley: Decimal | None = None
    mark_pr: list[int] = []
    clear_pr: list[int] = []

    for item in sets:
        is_record = False
        if _counts_for_record(item):
            volume = item.weight_kg * item.reps
            epley = item.estimated_1rm
            volume_beats = best_volume is None or volume > best_volume
            epley_beats = epley is not None and (
                best_epley is None or epley > best_epley
            )
            is_record = volume_beats or epley_beats
            if volume_beats:
                best_volume = volume
            if epley is not None and (best_epley is None or epley > best_epley):
                best_epley = epley
        if item.is_pr != is_record:
            (mark_pr if is_record else clear_pr).append(item.pk)

    with transaction.atomic():
        if mark_pr:
            SessionSet.objects.filter(pk__in=mark_pr).update(is_pr=True)
        if clear_pr:
            SessionSet.objects.filter(pk__in=clear_pr).update(is_pr=False)


def refresh_session_volume(session_id: int) -> None:
    total = (
        SessionSet.objects.filter(
            session_id=session_id,
            is_warmup=False,
            completed_at__isnull=False,
            weight_kg__isnull=False,
        )
        .exclude(exercise__equipment_type="cardio")
        .exclude(exercise__category="cardio")
        .aggregate(
            total=Coalesce(
                Sum(
                    F("weight_kg") * F("reps"),
                    output_field=DecimalField(max_digits=12, decimal_places=2),
                ),
                Value(Decimal("0.00")),
            )
        )["total"]
    )
    WorkoutSession.objects.filter(pk=session_id).update(
        total_volume_kg=Decimal(total).quantize(Decimal("0.01"))
    )


def _counts_for_record(item: SessionSet) -> bool:
    exercise = item.exercise
    if exercise.equipment_type == "cardio" or exercise.category == "cardio":
        return False
    return bool(
        not item.is_warmup
        and item.completed_at is not None
        and item.weight_kg is not None
        and item.weight_kg > 0
        and item.reps
        and item.reps >= 1
    )


def _user_id(session_id: int | None) -> int | None:
    if session_id is None:
        return None
    return (
        WorkoutSession.objects.filter(pk=session_id)
        .values_list("user_id", flat=True)
        .first()
    )


RANGE_KEYS = ("4w", "3m", "6m", "1y", "all")
_VOLUME = DecimalField(max_digits=12, decimal_places=2)
_TICK = "#94a3b8"
_GRID = "rgba(148, 163, 184, 0.25)"
_BLUE = "#4CC9FF"
_VIOLET = "#A78BFA"
_MUSCLE_COLORS = (
    "#4CC9FF",
    "#A78BFA",
    "#34D399",
    "#F472B6",
    "#FBBF24",
    "#1E90FF",
    "#22D3EE",
    "#C084FC",
    "#FB7185",
    "#2DD4BF",
    "#818CF8",
    "#94A3B8",
)


def local_zone() -> ZoneInfo:
    return ZoneInfo(settings.TIME_ZONE)


def range_window(key: str, today: date | None = None) -> tuple[date | None, date]:
    """Inclusive start and end for a progress range. Start is None for all time."""

    today = today or timezone.localdate()
    if key == "4w":
        return today - timedelta(days=27), today
    if key == "3m":
        return today - timedelta(days=91), today
    if key == "6m":
        return today - timedelta(days=182), today
    if key == "1y":
        return today - timedelta(days=364), today
    return None, today


def streak_from_dates(dates: list[date], today: date) -> tuple[int, int]:
    """Return `(current, longest)` for unique workout days.

    The current streak stays alive through yesterday. A missed day ends it.
    """

    unique = sorted(set(dates))
    if not unique:
        return 0, 0
    longest = 1
    run = 1
    for previous, current in zip(unique, unique[1:], strict=False):
        if (current - previous).days == 1:
            run += 1
            longest = max(longest, run)
        else:
            run = 1
    latest = unique[-1]
    if latest != today and latest != today - timedelta(days=1):
        return 0, longest
    owned = set(unique)
    current_run = 0
    cursor = latest
    while cursor in owned:
        current_run += 1
        cursor -= timedelta(days=1)
    return current_run, longest


def workout_days(user) -> list[date]:
    zone = local_zone()
    rows = (
        WorkoutSession.objects.filter(user=user, ended_at__isnull=False)
        .annotate(day=TruncDate("ended_at", tzinfo=zone))
        .values_list("day", flat=True)
        .distinct()
        .order_by("day")
    )
    return [row for row in rows if row is not None]


def streaks(user, *, today: date | None = None) -> tuple[int, int]:
    today = today or timezone.localdate()
    return streak_from_dates(workout_days(user), today)


def overview(user, *, today: date | None = None) -> dict:
    today = today or timezone.localdate()
    zone = local_zone()
    finished = WorkoutSession.objects.filter(user=user, ended_at__isnull=False)
    annotated = finished.annotate(day=TruncDate("ended_at", tzinfo=zone))
    week_start = today - timedelta(days=today.weekday())
    volume = finished.aggregate(
        total=Coalesce(
            Sum("total_volume_kg"),
            Value(Decimal("0.00")),
            output_field=_VOLUME,
        )
    )["total"]
    current, longest = streaks(user, today=today)
    return {
        "week": annotated.filter(day__gte=week_start, day__lte=today).count(),
        "month": annotated.filter(day__year=today.year, day__month=today.month).count(),
        "volume": Decimal(volume).quantize(Decimal("0.01")),
        "current_streak": current,
        "longest_streak": longest,
    }


def weekly_frequency(user, *, start: date | None, end: date) -> dict:
    return _weekly_chart(user, start=start, end=end, metric="count")


def weekly_volume(user, *, start: date | None, end: date) -> dict:
    return _weekly_chart(user, start=start, end=end, metric="volume")


def muscle_distribution(user, *, today: date | None = None) -> dict:
    today = today or timezone.localdate()
    start = timezone.make_aware(
        datetime.combine(today - timedelta(days=29), datetime.min.time()),
        local_zone(),
    )
    rows = (
        SessionSet.objects.filter(
            session__user=user,
            is_warmup=False,
            completed_at__isnull=False,
            completed_at__gte=start,
        )
        .values("exercise__primary_muscle")
        .annotate(total=Count("id"))
        .order_by("-total")
    )
    labels = []
    values = []
    for row in rows:
        code = row["exercise__primary_muscle"]
        labels.append(str(Muscle(code).label) if code in Muscle.values else code)
        values.append(row["total"])
    colors = [
        _MUSCLE_COLORS[index % len(_MUSCLE_COLORS)] for index in range(len(labels))
    ]
    return _doughnut(labels, values, colors)


def exercise_trend(user, exercise_id: int, *, start: date | None, end: date) -> dict:
    zone = local_zone()
    sets = SessionSet.objects.filter(
        session__user=user,
        exercise_id=exercise_id,
        is_warmup=False,
        completed_at__isnull=False,
    )
    if start is not None:
        sets = sets.filter(
            completed_at__gte=_aware_start(start),
            completed_at__lt=_aware_start(end + timedelta(days=1)),
        )
    grouped = (
        sets.annotate(day=TruncDate("completed_at", tzinfo=zone))
        .values("day")
        .annotate(
            weight=Max("weight_kg"),
            volume=Coalesce(
                Sum(F("weight_kg") * F("reps"), output_field=_VOLUME),
                Value(Decimal("0.00")),
                output_field=_VOLUME,
            ),
        )
        .order_by("day")
    )
    best_epley: dict[date, Decimal] = defaultdict(lambda: Decimal("0"))
    for item in sets.only("completed_at", "weight_kg", "reps"):
        estimate = item.estimated_1rm
        if estimate is None or item.completed_at is None:
            continue
        day = timezone.localtime(item.completed_at, zone).date()
        if estimate > best_epley[day]:
            best_epley[day] = estimate
    labels = []
    weights = []
    epleys = []
    volumes = []
    for row in grouped:
        day = _as_date(row["day"])
        labels.append(day.isoformat())
        weights.append(float(row["weight"]))
        volumes.append(float(row["volume"]))
        epleys.append(float(best_epley.get(day, Decimal("0"))))
    return _line_chart(
        labels,
        [
            _series("Weight", weights, _BLUE),
            _series("1RM", epleys, _VIOLET),
            _series("Volume", volumes, "#1D9E75"),
        ],
    )


def body_trend(user) -> dict:
    rows = user.body_metrics.order_by("date")
    labels = [row.date.isoformat() for row in rows]
    return _line_chart(
        labels,
        [
            _series(
                "Weight",
                [
                    float(row.weight_kg) if row.weight_kg is not None else None
                    for row in rows
                ],
                _BLUE,
            ),
            _series(
                "Waist",
                [
                    float(row.waist_cm) if row.waist_cm is not None else None
                    for row in rows
                ],
                _VIOLET,
            ),
        ],
    )


def heatmap(user, *, start: date | None, end: date) -> list[dict]:
    zone = local_zone()
    counts_query = WorkoutSession.objects.filter(user=user, ended_at__isnull=False)
    if start is not None:
        counts_query = counts_query.filter(
            ended_at__gte=_aware_start(start),
            ended_at__lt=_aware_start(end + timedelta(days=1)),
        )
    rows = (
        counts_query.annotate(day=TruncDate("ended_at", tzinfo=zone))
        .values("day")
        .annotate(total=Count("id"))
    )
    counts = {
        _as_date(row["day"]): row["total"] for row in rows if row["day"] is not None
    }
    if start is None:
        start = min(counts) if counts else end
    cursor = start - timedelta(days=start.weekday())
    cells = []
    while cursor <= end:
        count = counts.get(cursor, 0) if cursor >= start else 0
        cells.append(
            {
                "date": cursor,
                "count": count,
                "level": _heat_level(count) if cursor >= start else 0,
                "in_range": cursor >= start,
            }
        )
        cursor += timedelta(days=1)
    return cells


def logged_exercises(user):
    from exercises.models import Exercise

    return (
        Exercise.objects.filter(
            session_sets__session__user=user,
            session_sets__completed_at__isnull=False,
        )
        .distinct()
        .order_by("name")
    )


def personal_records(user, query: str = ""):
    rows = (
        SessionSet.objects.filter(
            session__user=user,
            is_pr=True,
            is_warmup=False,
            completed_at__isnull=False,
        )
        .select_related("exercise")
        .order_by("exercise__name", "-completed_at")
    )
    cleaned = (query or "").strip()
    if cleaned:
        rows = rows.filter(exercise__name__icontains=cleaned)
    best: dict[int, SessionSet] = {}
    for row in rows:
        current = best.get(row.exercise_id)
        estimate = row.estimated_1rm or Decimal("0")
        current_estimate = current.estimated_1rm if current is not None else None
        if current is None or (current_estimate is None or estimate > current_estimate):
            best[row.exercise_id] = row
    return sorted(best.values(), key=lambda item: item.exercise.name.lower())


def _weekly_chart(user, *, start: date | None, end: date, metric: str) -> dict:
    zone = local_zone()
    finished = WorkoutSession.objects.filter(user=user, ended_at__isnull=False)
    if start is not None:
        finished = finished.filter(
            ended_at__gte=_aware_start(start),
            ended_at__lt=_aware_start(end + timedelta(days=1)),
        )
    if metric == "volume":
        rows = (
            finished.annotate(week=TruncWeek("ended_at", tzinfo=zone))
            .values("week")
            .annotate(
                value=Coalesce(
                    Sum("total_volume_kg"),
                    Value(Decimal("0.00")),
                    output_field=_VOLUME,
                )
            )
            .order_by("week")
        )
    else:
        rows = (
            finished.annotate(week=TruncWeek("ended_at", tzinfo=zone))
            .values("week")
            .annotate(value=Count("id"))
            .order_by("week")
        )
    by_week = {}
    for row in rows:
        week = row["week"]
        if week is None:
            continue
        key = _as_date(week)
        by_week[key] = row["value"]
    first = start
    if first is None:
        first = min(by_week) if by_week else end
    cursor = first - timedelta(days=first.weekday())
    last = end - timedelta(days=end.weekday())
    labels = []
    values = []
    while cursor <= last:
        labels.append(cursor.isoformat())
        value = by_week.get(cursor, 0)
        values.append(float(value) if metric == "volume" else int(value))
        cursor += timedelta(days=7)
    if metric == "volume":
        return _line_chart(labels, [_series("Volume", values, _VIOLET)])
    return _bar_chart(labels, values)


def _as_date(value):
    if isinstance(value, datetime):
        return value.date()
    return value


def _aware_start(day: date) -> datetime:
    return timezone.make_aware(datetime.combine(day, datetime.min.time()), local_zone())


def _heat_level(count: int) -> int:
    if count <= 0:
        return 0
    if count == 1:
        return 1
    if count == 2:
        return 2
    if count == 3:
        return 3
    return 4


def _series(label: str, data: list, color: str) -> dict:
    return {
        "label": label,
        "data": data,
        "borderColor": color,
        "backgroundColor": color,
        "tension": 0.3,
        "spanGaps": True,
    }


def _scales() -> dict:
    axis = {"ticks": {"color": _TICK, "maxTicksLimit": 8}, "grid": {"color": _GRID}}
    return {"x": axis, "y": {**axis, "beginAtZero": True}}


def _line_chart(labels: list[str], datasets: list[dict]) -> dict:
    return {
        "type": "line",
        "data": {"labels": labels, "datasets": datasets},
        "options": {
            "responsive": True,
            "maintainAspectRatio": False,
            "plugins": {"legend": {"labels": {"color": _TICK}}},
            "scales": _scales(),
        },
    }


def _bar_chart(labels: list[str], values: list[int]) -> dict:
    return {
        "type": "bar",
        "data": {
            "labels": labels,
            "datasets": [
                {"label": "Workouts", "data": values, "backgroundColor": _BLUE}
            ],
        },
        "options": {
            "responsive": True,
            "maintainAspectRatio": False,
            "plugins": {"legend": {"display": False}},
            "scales": _scales(),
        },
    }


def _doughnut(labels: list[str], values: list[int], colors: list[str]) -> dict:
    return {
        "type": "doughnut",
        "data": {
            "labels": labels,
            "datasets": [{"data": values, "backgroundColor": colors}],
        },
        "options": {
            "responsive": True,
            "maintainAspectRatio": False,
            "plugins": {"legend": {"labels": {"color": _TICK}}},
        },
    }
