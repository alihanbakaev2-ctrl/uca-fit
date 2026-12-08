"""Catalog visibility, filters, and search."""

from __future__ import annotations

from django.db import Error as DatabaseError
from django.db import connection
from django.db.models import CharField, Count, Q, QuerySet, TextField
from django.db.models.lookups import PostgresOperatorLookup
from django.http import QueryDict
from django.utils.translation import gettext_lazy as _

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
}

_ALLOWED = {
    "muscle": set(Muscle.values) | {"cardio"},
    "equipment": set(EquipmentType.values),
}

# Landing tiles: value, English label, icon name.
LIBRARY_GROUPS = (
    ("chest", "Chest", "chest"),
    ("back", "Back", "back"),
    ("shoulders", "Shoulders", "shoulders"),
    ("biceps", "Biceps", "biceps"),
    ("triceps", "Triceps", "triceps"),
    ("quadriceps", "Quads", "quads"),
    ("hamstrings", "Hamstrings", "hamstrings"),
    ("glutes", "Glutes", "glutes"),
    ("calves", "Calves", "calves"),
    ("core", "Core", "core"),
    ("full_body", "Full body", "full_body"),
    ("cardio", "Cardio", "cardio"),
)

_GROUP_LABELS = {value: _(label) for value, label, _icon in LIBRARY_GROUPS}
_GROUP_ICONS = {value: icon for value, _label, icon in LIBRARY_GROUPS}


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
    muscles = [
        value
        for value in params.getlist("muscle")
        if value in _ALLOWED["muscle"]
    ]
    if "cardio" in muscles:
        queryset = queryset.filter(category=ExerciseCategory.CARDIO)
    else:
        real = [value for value in muscles if value in Muscle.values]
        if real:
            queryset = queryset.filter(primary_muscle__in=real)
    equipment = [
        value
        for value in params.getlist("equipment")
        if value in _ALLOWED["equipment"]
    ]
    if equipment:
        queryset = queryset.filter(equipment_type__in=equipment)
    return queryset


def has_active_filters(params: QueryDict) -> bool:
    if (params.get("q") or "").strip():
        return True
    return bool(params.getlist("equipment"))


def selected_group(params: QueryDict) -> dict | None:
    """Active muscle/cardio group from ?muscle=, if any."""

    muscle = params.get("muscle") or ""
    if muscle not in _GROUP_LABELS:
        return None
    return {
        "value": muscle,
        "label": _GROUP_LABELS[muscle],
        "icon": _GROUP_ICONS[muscle],
    }


def muscle_group_tiles(queryset: QuerySet[Exercise]) -> list[dict]:
    """Landing tiles for groups that have at least one exercise."""

    muscle_counts = dict(
        queryset.values("primary_muscle")
        .annotate(total=Count("id"))
        .values_list("primary_muscle", "total")
    )
    cardio_count = queryset.filter(category=ExerciseCategory.CARDIO).count()
    tiles = []
    for value, label, icon in LIBRARY_GROUPS:
        total = cardio_count if value == "cardio" else muscle_counts.get(value, 0)
        if total <= 0:
            continue
        tiles.append(
            {
                "value": value,
                "label": _(label),
                "count": total,
                "icon": icon,
            }
        )
    return tiles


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
