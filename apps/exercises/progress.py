"""Per-user history shown on an exercise detail page."""

from __future__ import annotations

import json

from django.db.models import ExpressionWrapper, F, FloatField, Max, Value
from django.db.models.functions import TruncDate

from tracking.models import SessionSet


def text_items(value) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


def lines(value: str) -> list[str]:
    return [line.strip() for line in (value or "").splitlines() if line.strip()]


def _working_sets(user, exercise):
    return SessionSet.objects.filter(
        session__user=user,
        exercise=exercise,
        is_warmup=False,
        completed_at__isnull=False,
    )


def _epley():
    return ExpressionWrapper(
        F("weight_kg") * (Value(1.0) + F("reps") / Value(30.0)),
        output_field=FloatField(),
    )


def personal_best(user, exercise) -> SessionSet | None:
    if exercise.equipment_type == "cardio" or exercise.category == "cardio":
        return None
    return (
        _working_sets(user, exercise)
        .annotate(epley=_epley())
        .order_by("-epley", "-completed_at", "-id")
        .first()
    )


def recent_sets(user, exercise, *, limit: int = 5) -> list[SessionSet]:
    return list(_working_sets(user, exercise).order_by("-completed_at", "-id")[:limit])


def chart_json(user, exercise) -> str:
    rows = [
        row
        for row in (
            _working_sets(user, exercise)
            .annotate(day=TruncDate("completed_at"))
            .values("day")
            .annotate(weight=Max("weight_kg"))
            .order_by("day")
        )
        if row["day"] is not None
    ]
    if not rows:
        return ""
    payload = {
        "type": "line",
        "data": {
            "labels": [row["day"].isoformat() for row in rows],
            "datasets": [
                {
                    "label": "kg",
                    "data": [float(row["weight"]) for row in rows],
                    "borderColor": "#ff7a1a",
                    "backgroundColor": "rgba(255, 122, 26, 0.15)",
                    "fill": True,
                    "tension": 0.25,
                    "pointRadius": 3,
                }
            ],
        },
        "options": {
            "responsive": True,
            "maintainAspectRatio": False,
            "plugins": {"legend": {"display": False}},
            "scales": {"x": {"ticks": {"maxTicksLimit": 6}}},
        },
    }
    return json.dumps(payload)
