"""Upsert official exercises from a CSV file. Matched by slug."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from exercises.demos.youtube import apply_mapping
from exercises.models import Exercise, ExerciseStatus
from gym.models import GymEquipment


class Command(BaseCommand):
    help = "Upsert official exercises from a CSV, matched by slug."

    def add_arguments(self, parser) -> None:
        parser.add_argument("csv_path", type=str)

    def handle(self, *args: Any, **options: Any) -> None:
        path = Path(options["csv_path"])
        if not path.is_file():
            raise CommandError(f"CSV not found: {path}")
        count = import_exercise_csv(path)
        self.stdout.write(
            self.style.SUCCESS(f"Upserted {count} exercises from {path}.")
        )


def import_exercise_csv(path: Path) -> int:
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        raise CommandError(f"{path} has no exercise rows.")
    equipment = {item.name: item for item in GymEquipment.objects.all()}
    new_slugs: list[str] = []
    with transaction.atomic():
        for row in rows:
            slug = (row.get("slug") or "").strip()
            if not slug:
                raise CommandError("Every exercise row needs a slug.")
            exercise, created = Exercise.objects.update_or_create(
                slug=slug,
                defaults={
                    "name": row["name"].strip(),
                    "description": row.get("description") or "",
                    "instructions": _json_list(row.get("instructions") or "[]"),
                    "tips": _json_list(row.get("tips") or "[]"),
                    "primary_muscle": row["primary_muscle"].strip(),
                    "secondary_muscles": _json_list(
                        row.get("secondary_muscles") or "[]"
                    ),
                    "equipment_type": row["equipment_type"].strip(),
                    "difficulty": row["difficulty"].strip(),
                    "category": row["category"].strip(),
                    "is_active": (row.get("is_active") or "1").strip()
                    in {"1", "true", "True"},
                    "manager_note": row.get("manager_note") or "",
                    "status": ExerciseStatus.OFFICIAL,
                    "is_custom": False,
                    "created_by": None,
                },
            )
            names = [
                name.strip()
                for name in (row.get("equipment_names") or "").split("|")
                if name.strip()
            ]
            missing = [name for name in names if name not in equipment]
            if missing:
                joined = ", ".join(missing)
                raise CommandError(
                    f"{slug} names equipment that is not on the floor: {joined}."
                )
            exercise.equipment.set([equipment[name] for name in names])
            if created:
                new_slugs.append(slug)
        # New rows get their YouTube demo; existing ones keep any manager edit.
        apply_mapping(Exercise.objects.filter(slug__in=new_slugs))
    return len(rows)


def _json_list(raw: str) -> list:
    value = json.loads(raw)
    if not isinstance(value, list):
        raise CommandError("Expected a JSON list.")
    return value
