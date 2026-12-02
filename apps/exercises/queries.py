"""Catalog visibility, filters, and search."""

from __future__ import annotations

from django.db import Error as DatabaseError
from django.db import connection
from django.db.models import CharField, Q, QuerySet, TextField
from django.db.models.lookups import PostgresOperatorLookup
from django.http import QueryDict

from core.choices import ExperienceLevel
from exercises.models import (
    EquipmentType,
    Exercise,
    ExerciseCategory,
    ExerciseStatus,
    Muscle,
)


class TrigramSimilar(PostgresOperatorLookup):
    """PostgreSQL pg_trgm `%` operator. Used only when the extension exists."""

    lookup_name = "trigram_similar"
    postgres_operator = "%%"


CharField.register_lookup(TrigramSimilar)
TextField.register_lookup(TrigramSimilar)

FILTER_FIELDS = {
    "muscle": "primary_muscle",
    "equipment": "equipment_type",
    "difficulty": "difficulty",
    "category": "category",
}

_ALLOWED = {
    "muscle": set(Muscle.values),
    "equipment": set(EquipmentType.values),
    "difficulty": set(ExperienceLevel.values),
    "category": set(ExerciseCategory.values),
}


def library_exercises(user, tab: str) -> QuerySet[Exercise]:
    """Official active catalog, or the exercises this member created."""

    if tab == "mine":
        return Exercise.objects.filter(created_by=user)
    return Exercise.objects.filter(
        is_custom=False,
        status=ExerciseStatus.OFFICIAL,
        is_active=True,
    )


def visible_exercises(user) -> QuerySet[Exercise]:
    """Active official exercises, plus this member's own exercises."""

    official = Q(
        is_custom=False,
        status=ExerciseStatus.OFFICIAL,
        is_active=True,
    )
    own = Q(created_by=user)
    return Exercise.objects.filter(official | own)


def apply_filters(
    queryset: QuerySet[Exercise], params: QueryDict
) -> QuerySet[Exercise]:
    for key, field in FILTER_FIELDS.items():
        allowed = _ALLOWED[key]
        values = [value for value in params.getlist(key) if value in allowed]
        if values:
            queryset = queryset.filter(**{f"{field}__in": values})
    return queryset


def has_active_filters(params: QueryDict) -> bool:
    if (params.get("q") or "").strip():
        return True
    return any(params.getlist(key) for key in FILTER_FIELDS)


def trigram_available() -> bool:
    """True when this connection is PostgreSQL and pg_trgm is installed."""

    cached = getattr(connection, "_uca_trigram", None)
    if cached is not None:
        return cached
    available = False
    if connection.vendor == "postgresql":
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT 1 FROM pg_extension WHERE extname = %s",
                    ["pg_trgm"],
                )
                available = cursor.fetchone() is not None
        except DatabaseError:
            available = False
    connection._uca_trigram = available
    return available


def search_q(term: str) -> Q:
    clause = Q(name__icontains=term) | Q(description__icontains=term)
    if trigram_available():
        clause |= Q(name__trigram_similar=term)
    return clause


def apply_search(queryset: QuerySet[Exercise], term: str) -> QuerySet[Exercise]:
    cleaned = (term or "").strip()
    if not cleaned:
        return queryset
    return queryset.filter(search_q(cleaned))
