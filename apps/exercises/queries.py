"""Catalog visibility, filters, and search."""

from __future__ import annotations

from dataclasses import dataclass

from django.contrib.staticfiles import finders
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


@dataclass(frozen=True, slots=True)
class LibraryGroup:
    """One muscle/cardio tile on the exercise library landing page."""

    value: str
    label: str
    icon: str
    image: str


LIBRARY_GROUPS = (
    LibraryGroup("chest", "Chest", "chest", "img/muscles/chest.png"),
    LibraryGroup("back", "Back", "back", "img/muscles/back.png"),
    LibraryGroup("shoulders", "Shoulders", "shoulders", "img/muscles/shoulders.png"),
    LibraryGroup("biceps", "Biceps", "biceps", "img/muscles/biceps.png"),
    LibraryGroup("triceps", "Triceps", "triceps", "img/muscles/triceps.png"),
    LibraryGroup("forearms", "Forearms", "forearms", "img/muscles/forearms.png"),
    LibraryGroup("quadriceps", "Quads", "quads", "img/muscles/quadriceps.png"),
    LibraryGroup(
        "hamstrings", "Hamstrings", "hamstrings", "img/muscles/hamstrings.png"
    ),
    LibraryGroup("glutes", "Glutes", "glutes", "img/muscles/glutes.png"),
    LibraryGroup("calves", "Calves", "calves", "img/muscles/calves.png"),
    LibraryGroup("core", "Core", "core", "img/muscles/core.png"),
    LibraryGroup("full_body", "Full body", "full_body", "img/muscles/full_body.png"),
    LibraryGroup("cardio", "Cardio", "cardio", "img/muscles/cardio.png"),
)

_GROUPS_BY_VALUE = {group.value: group for group in LIBRARY_GROUPS}


def muscle_image_exists(image: str) -> bool:
    """True when the muscle emblem PNG is present under the project static tree."""

    return finders.find(image) is not None


def group_media(value: str) -> dict:
    """Icon + optional static emblem path for a library group."""

    group = _GROUPS_BY_VALUE.get(value)
    if group is None:
        return {"icon": "dumbbell", "image": "", "has_image": False}
    return {
        "icon": group.icon,
        "image": group.image,
        "has_image": bool(group.image) and muscle_image_exists(group.image),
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
    muscles = [
        value for value in params.getlist("muscle") if value in _ALLOWED["muscle"]
    ]
    if "cardio" in muscles:
        queryset = queryset.filter(category=ExerciseCategory.CARDIO)
    else:
        real = [value for value in muscles if value in Muscle.values]
        if real:
            queryset = queryset.filter(primary_muscle__in=real)
    equipment = [
        value for value in params.getlist("equipment") if value in _ALLOWED["equipment"]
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
    group = _GROUPS_BY_VALUE.get(muscle)
    if group is None:
        return None
    media = group_media(muscle)
    return {
        "value": group.value,
        "label": _(group.label),
        "icon": media["icon"],
        "image": media["image"],
        "has_image": media["has_image"],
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
    for group in LIBRARY_GROUPS:
        total = (
            cardio_count
            if group.value == "cardio"
            else muscle_counts.get(group.value, 0)
        )
        if total <= 0:
            continue
        tiles.append(
            {
                "value": group.value,
                "label": _(group.label),
                "count": total,
                "icon": group.icon,
                "image": group.image,
                "has_image": muscle_image_exists(group.image),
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
