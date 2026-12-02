"""Exercise identity and catalog indexes."""

from __future__ import annotations

import pytest

from core.choices import ExperienceLevel
from exercises.models import Exercise, ExerciseCategory, Muscle


def _exercise(**overrides) -> Exercise:
    values = {
        "name": "Bench Press",
        "primary_muscle": Muscle.CHEST,
        "equipment_type": "barbell",
        "difficulty": ExperienceLevel.BEGINNER,
        "category": ExerciseCategory.STRENGTH,
    }
    values.update(overrides)
    return Exercise.objects.create(**values)


@pytest.mark.django_db
def test_slug_and_string_come_from_the_name():
    exercise = _exercise()
    duplicate = _exercise(name="Bench Press")

    assert str(exercise) == "Bench Press"
    assert exercise.slug == "bench-press"
    assert duplicate.slug == "bench-press-2"
    assert exercise._meta.get_field("slug").unique is True


def test_catalog_filters_are_indexed():
    indexed = {
        field.name
        for field in Exercise._meta.fields
        if getattr(field, "db_index", False) or field.unique
    }
    assert {
        "slug",
        "primary_muscle",
        "equipment_type",
        "difficulty",
        "category",
    } <= indexed
