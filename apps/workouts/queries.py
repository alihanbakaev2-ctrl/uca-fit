"""Lists for My Workouts and Discover."""

from __future__ import annotations

from django.db.models import Count, Q, QuerySet
from django.http import QueryDict
from django.utils.translation import gettext_lazy as _

from core.choices import ExperienceLevel, Goal

from .models import WorkoutTemplate

DURATION_CHOICES = (
    ("short", _("Up to 40 min")),
    ("medium", _("41-59 min")),
    ("long", _("60 min or more")),
)

_DURATION = {
    "short": (None, 40),
    "medium": (41, 59),
    "long": (60, None),
}


def mine_templates(user) -> QuerySet[WorkoutTemplate]:
    """The member's own templates. One with no exercises is never listed."""

    return (
        WorkoutTemplate.objects.filter(owner=user)
        .annotate(exercise_count=Count("template_exercises"))
        .filter(exercise_count__gt=0)
    )


def discover_templates(user, params: QueryDict) -> QuerySet[WorkoutTemplate]:
    """Official templates, plus public templates owned by other members."""

    queryset = WorkoutTemplate.objects.filter(
        Q(owner__isnull=True) | (Q(is_public=True) & ~Q(owner=user))
    )
    levels = [
        value for value in params.getlist("level") if value in ExperienceLevel.values
    ]
    if levels:
        queryset = queryset.filter(level__in=levels)
    goals = [value for value in params.getlist("goal") if value in Goal.values]
    if goals:
        queryset = queryset.filter(goal__in=goals)
    duration_keys = [
        value for value in params.getlist("duration") if value in _DURATION
    ]
    if duration_keys:
        combined = Q()
        for key in duration_keys:
            low, high = _DURATION[key]
            clause = Q()
            if low is not None:
                clause &= Q(est_duration_min__gte=low)
            if high is not None:
                clause &= Q(est_duration_min__lte=high)
            combined |= clause
        queryset = queryset.filter(combined)
    return queryset.annotate(exercise_count=Count("template_exercises"))


def has_discover_filters(params: QueryDict) -> bool:
    return any(params.getlist(key) for key in ("level", "goal", "duration"))
