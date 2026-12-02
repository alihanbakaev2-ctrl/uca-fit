"""Plate math and the weight lists driven by the gym floor."""

from __future__ import annotations

from decimal import Decimal

import pytest

from core.choices import ExperienceLevel
from exercises.models import Exercise, ExerciseCategory, Muscle
from gym.loading import plates_for_total, profile_for, resolve_load
from gym.models import GymEquipment, PlateInventory


def _exercise(name: str, equipment_type: str, **extra) -> Exercise:
    fields = {
        "name": name,
        "primary_muscle": Muscle.CHEST,
        "equipment_type": equipment_type,
        "difficulty": ExperienceLevel.BEGINNER,
        "category": ExerciseCategory.STRENGTH,
    }
    fields.update(extra)
    return Exercise.objects.create(**fields)


def _full_pool() -> None:
    for weight, count in (("20", 4), ("10", 4), ("5", 2), ("2.5", 2), ("1.25", 2)):
        PlateInventory.objects.create(weight_kg=Decimal(weight), count=count)


def _bells(kind: str, weights: tuple[int, ...]) -> None:
    for weight in weights:
        GymEquipment.objects.create(
            name=f"{kind} {weight}",
            equipment_type=kind,
            quantity=1,
            config={"weight_kg": weight},
        )


@pytest.mark.django_db
def test_plate_calculator_accepts_a_pair_load_and_snaps_impossible_targets():
    _full_pool()
    inventory = list(PlateInventory.objects.all())

    exact = plates_for_total(Decimal("60"), Decimal("20"), inventory)
    assert exact["snapped"] is False
    assert exact["total"] == Decimal("60.00")
    assert exact["plates"] == [{"weight": "20", "count": 1}]

    odd = plates_for_total(Decimal("61"), Decimal("20"), inventory)
    assert odd["snapped"] is True
    assert odd["total"] == Decimal("60.00")
    assert odd["notice"]

    heavy = plates_for_total(Decimal("200"), Decimal("20"), inventory)
    assert heavy["snapped"] is True
    assert heavy["total"] == Decimal("157.50")


@pytest.mark.django_db
def test_plate_calculator_respects_a_smaller_inventory():
    PlateInventory.objects.create(weight_kg=Decimal("20"), count=2)
    inventory = list(PlateInventory.objects.all())
    snapped = plates_for_total(Decimal("100"), Decimal("20"), inventory)
    assert snapped["snapped"] is True
    assert snapped["total"] == Decimal("60.00")
    assert snapped["plates"] == [{"weight": "20", "count": 1}]


@pytest.mark.django_db
def test_dumbbell_and_kettlebell_options_come_from_the_floor():
    _bells("dumbbell", (12, 14, 16, 18, 20, 22))
    _bells("kettlebell", (8, 12, 16, 24))
    press = _exercise("Dumbbell Bench Press", "dumbbell")
    for item in GymEquipment.objects.filter(equipment_type="dumbbell"):
        press.equipment.add(item)
    options = [row["value"] for row in profile_for(press)["options"]]
    assert options == ["12", "14", "16", "18", "20", "22"]

    raise_ = _exercise("Lateral Raise", "dumbbell")
    raise_.equipment.add(GymEquipment.objects.get(name="kettlebell 8"))
    light = profile_for(raise_)["options"]
    labels = [row["label"] for row in light]
    assert "8 kg kettlebell" in labels
    assert any(row["kind"] == "plate" for row in light) is False
    PlateInventory.objects.create(weight_kg=Decimal("2.5"), count=2)
    labels = [row["label"] for row in profile_for(raise_)["options"]]
    assert "2.5 kg plate" in labels

    catalogued = _exercise("Front Raise", "plate")
    catalogued.equipment.add(GymEquipment.objects.get(name="kettlebell 8"))
    catalogued_labels = [row["label"] for row in profile_for(catalogued)["options"]]
    assert catalogued_labels[:6] == [
        "12 kg per dumbbell",
        "14 kg per dumbbell",
        "16 kg per dumbbell",
        "18 kg per dumbbell",
        "20 kg per dumbbell",
        "22 kg per dumbbell",
    ]
    assert "8 kg kettlebell" in catalogued_labels
    assert "2.5 kg plate" in catalogued_labels

    swing = _exercise("Kettlebell Swing", "kettlebell")
    assert [row["value"] for row in profile_for(swing)["options"]] == [
        "8",
        "12",
        "16",
        "24",
    ]


@pytest.mark.django_db
def test_machine_stack_uses_the_equipment_config():
    GymEquipment.objects.create(
        name="Technogym multi-station",
        equipment_type="machine",
        config={"stack_min_kg": 5, "stack_max_kg": 90, "step_kg": 5},
    )
    row = _exercise("Lat Pulldown", "machine")
    values = [row["value"] for row in profile_for(row)["options"]]
    assert values[0] == "5"
    assert values[-1] == "90"
    assert values[1] == "10"
    assert len(values) == 18

    machine = GymEquipment.objects.get(name="Technogym multi-station")
    machine.config = {"stack_min_kg": 5, "stack_max_kg": 20, "step_kg": 5}
    machine.save()
    assert [item["value"] for item in profile_for(row)["options"]] == [
        "5",
        "10",
        "15",
        "20",
    ]


@pytest.mark.django_db
def test_cardio_is_excluded_from_volume_and_records():
    from django.utils import timezone

    from accounts.models import User
    from tracking.models import SessionSet, WorkoutSession
    from tracking.services import refresh_personal_records, refresh_session_volume

    user = User.objects.create_user("cardio@uca.edu", password="password123")
    exercise = _exercise(
        "Treadmill Walk",
        "cardio",
        category=ExerciseCategory.CARDIO,
        primary_muscle=Muscle.FULL_BODY,
    )
    session = WorkoutSession.objects.create(user=user, name="Cardio")
    loaded = resolve_load(
        exercise,
        {
            "weight": "40",
            "reps": "10",
            "duration": "12",
            "distance": "1.5",
            "incline": "4",
        },
    )
    row = SessionSet.objects.create(
        session=session,
        exercise=exercise,
        set_number=1,
        reps=loaded.reps,
        weight_kg=loaded.weight,
        duration_seconds=loaded.duration_seconds,
        distance_km=loaded.distance_km,
        incline=loaded.incline,
        completed_at=timezone.now(),
    )
    refresh_session_volume(session.pk)
    refresh_personal_records(user_id=user.pk, exercise_id=exercise.pk)
    session.refresh_from_db()
    row.refresh_from_db()
    assert loaded.weight == Decimal("0.00")
    assert loaded.duration_seconds == 720
    assert session.total_volume_kg == Decimal("0.00")
    assert row.is_pr is False
    assert row.estimated_1rm is None
