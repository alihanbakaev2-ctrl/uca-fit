"""Load the Naryn gym floor, official catalog, programs, and demo accounts."""

from __future__ import annotations

from datetime import time
from decimal import Decimal
from typing import Any

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.fixtures.demo_users import DEMO_USERS
from accounts.models import Profile, User
from achievements.fixtures.catalog import ACHIEVEMENTS
from achievements.models import Achievement
from core.choices import ExperienceLevel, Goal
from exercises.fixtures.catalog_source import CSV_PATH, build_rows, write_csv
from exercises.management.commands.import_exercises import import_exercise_csv
from exercises.models import Exercise, ExerciseStatus
from gym.fixtures.floor import EQUIPMENT, PLATES
from gym.fixtures.schedule import GYM_HOURS
from gym.models import GymEquipment, GymHours, GymSettings, PlateInventory
from tracking.models import SessionSet
from workouts.fixtures.programs import PROGRAMS
from workouts.fixtures.templates import TEMPLATES
from workouts.models import Program, ProgramDay, TemplateExercise, WorkoutTemplate


class Command(BaseCommand):
    help = (
        "Load the UCA gym floor, official exercises, templates, programs, "
        "achievements, and one member plus one manager. Safe to run again."
    )

    def handle(self, *args: Any, **options: Any) -> None:
        rows = build_rows()
        self._validate(rows)
        write_csv()
        with transaction.atomic():
            self._seed_users()
            self._seed_gym()
            import_exercise_csv(CSV_PATH)
            exercises = {
                exercise.slug: exercise
                for exercise in Exercise.objects.filter(is_custom=False)
            }
            templates = self._seed_templates(exercises)
            self._seed_programs(templates)
            self._retire_stale_official(set(rows_by_slug(rows)))
            self._seed_achievements()
        self._report()

    def _validate(self, rows: list[dict]) -> None:
        slugs = [row["slug"] for row in rows]
        if len(slugs) != len(set(slugs)):
            raise CommandError("Exercise slugs must be unique.")
        active = {row["slug"] for row in rows if row["is_active"]}
        if len(TEMPLATES) != 9:
            raise CommandError(f"Expected 9 templates, found {len(TEMPLATES)}.")
        if len(PROGRAMS) != 3:
            raise CommandError(f"Expected 3 programs, found {len(PROGRAMS)}.")
        if len(ACHIEVEMENTS) != 11:
            raise CommandError(f"Expected 11 achievements, found {len(ACHIEVEMENTS)}.")
        if len(GYM_HOURS) != 7:
            raise CommandError("Expected 7 gym-hour rows.")
        names = {template["name"] for template in TEMPLATES}
        for template in TEMPLATES:
            self._check_choice("level", template["level"], ExperienceLevel.values)
            self._check_choice("goal", template["goal"], Goal.values)
            for item in template["exercises"]:
                if item["slug"] not in active:
                    raise CommandError(
                        f"{template['name']} references inactive slug {item['slug']}."
                    )
        for program in PROGRAMS:
            self._check_choice("level", program["level"], ExperienceLevel.values)
            self._check_choice("goal", program["goal"], Goal.values)
            for label in ("week", "even_week"):
                schedule = program.get(label)
                if schedule is None:
                    continue
                if len(schedule) != 7:
                    raise CommandError(f"{program['name']} {label} must list 7 days.")
                training_days = sum(day is not None for day in schedule)
                if label == "week" and training_days != program["days_per_week"]:
                    raise CommandError(
                        f"{program['name']} training days do not match days_per_week."
                    )
                for day in schedule:
                    if day is not None and day not in names:
                        raise CommandError(
                            f"{program['name']} references unknown template {day}."
                        )

    def _seed_users(self) -> None:
        for row in DEMO_USERS:
            user, _created = User.objects.get_or_create(email=row["email"])
            user.is_gym_manager = row["is_gym_manager"]
            user.is_staff = row["is_staff"]
            user.is_superuser = row["is_superuser"]
            user.is_active = True
            user.set_password(row["password"])
            user.save()
            profile, _profile_created = Profile.objects.get_or_create(user=user)
            profile.full_name = row["full_name"]
            profile.onboarding_completed = True
            profile.save(update_fields=["full_name", "onboarding_completed"])

    def _seed_gym(self) -> None:
        settings_row = GymSettings.load()
        settings_row.name = "UCA Gym"
        settings_row.location = "UCA campus, Naryn"
        settings_row.timezone = "Asia/Bishkek"
        if not settings_row.welcome_message:
            settings_row.welcome_message = (
                "Welcome to the UCA gym in Naryn. Train with what is on the floor."
            )
        settings_row.save()
        for row in GYM_HOURS:
            GymHours.objects.update_or_create(
                day_of_week=row["day_of_week"],
                defaults={
                    "open_time": _parse_time(row["open_time"]),
                    "close_time": _parse_time(row["close_time"]),
                    "is_closed": row["is_closed"],
                },
            )
        for row in EQUIPMENT:
            GymEquipment.objects.update_or_create(
                name=row["name"],
                defaults={
                    "equipment_type": row["equipment_type"],
                    "quantity": row["quantity"],
                    "is_available": row.get("is_available", True),
                    "notes": row.get("notes", ""),
                    "config": row.get("config", {}),
                },
            )
        for row in PLATES:
            PlateInventory.objects.update_or_create(
                weight_kg=row["weight_kg"],
                defaults={"count": row["count"]},
            )

    def _seed_templates(
        self, exercises: dict[str, Exercise]
    ) -> dict[str, WorkoutTemplate]:
        found: dict[str, WorkoutTemplate] = {}
        for row in TEMPLATES:
            template, _created = WorkoutTemplate.objects.update_or_create(
                name=row["name"],
                owner=None,
                defaults={
                    "description": row["description"],
                    "level": row["level"],
                    "goal": row["goal"],
                    "est_duration_min": row["est_duration_min"],
                    "is_public": True,
                },
            )
            template.template_exercises.all().delete()
            TemplateExercise.objects.bulk_create(
                [
                    TemplateExercise(
                        template=template,
                        exercise=exercises[item["slug"]],
                        position=position,
                        target_sets=item["target_sets"],
                        target_reps=item["target_reps"],
                        rest_seconds=item["rest_seconds"],
                        superset_group=item["superset_group"],
                        notes=item["notes"],
                    )
                    for position, item in enumerate(row["exercises"], start=1)
                ]
            )
            found[template.name] = template
        return found

    def _seed_programs(self, templates: dict[str, WorkoutTemplate]) -> None:
        for row in PROGRAMS:
            program, _created = Program.objects.update_or_create(
                name=row["name"],
                is_official=True,
                defaults={
                    "description": row["description"],
                    "weeks": row["weeks"],
                    "days_per_week": row["days_per_week"],
                    "level": row["level"],
                    "goal": row["goal"],
                },
            )
            program.days.all().delete()
            days: list[ProgramDay] = []
            for week_number in range(1, row["weeks"] + 1):
                schedule = row["week"]
                if week_number % 2 == 0 and row.get("even_week"):
                    schedule = row["even_week"]
                for day_number, template_name in enumerate(schedule, start=1):
                    days.append(
                        ProgramDay(
                            program=program,
                            week_number=week_number,
                            day_number=day_number,
                            template=(
                                None
                                if template_name is None
                                else templates[template_name]
                            ),
                        )
                    )
            ProgramDay.objects.bulk_create(days)

    def _retire_stale_official(self, catalog_slugs: set[str]) -> None:
        stale = Exercise.objects.filter(is_custom=False).exclude(slug__in=catalog_slugs)
        for exercise in stale:
            logged = SessionSet.objects.filter(exercise=exercise).exists()
            referenced = TemplateExercise.objects.filter(exercise=exercise).exists()
            if logged or referenced:
                exercise.is_active = False
                exercise.status = ExerciseStatus.OFFICIAL
                exercise.save(update_fields=["is_active", "status"])
            else:
                exercise.delete()

    def _seed_achievements(self) -> None:
        for row in ACHIEVEMENTS:
            Achievement.objects.update_or_create(
                key=row["key"],
                defaults={
                    "name": row["name"],
                    "description": row["description"],
                    "icon": row["icon"],
                },
            )
        Achievement.objects.filter(key="class-regular").delete()

    def _report(self) -> None:
        plates = PlateInventory.objects.all()
        total = sum((row.weight_kg * row.count for row in plates), Decimal("0"))
        self.stdout.write(
            self.style.SUCCESS(
                "Seeded "
                f"{Exercise.objects.filter(is_custom=False, is_active=True).count()} "
                "active exercises, "
                f"{WorkoutTemplate.objects.filter(owner=None).count()} templates, "
                f"{Program.objects.filter(is_official=True).count()} programs, "
                f"{Achievement.objects.count()} achievements, "
                f"{GymEquipment.objects.count()} equipment rows, "
                f"{total} kg of plates."
            )
        )
        for row in DEMO_USERS:
            label = "manager" if row["is_gym_manager"] else "member"
            self.stdout.write(f"{label}: {row['email']} / {row['password']}")

    @staticmethod
    def _check_choice(label: str, value: str, allowed: list[str] | set[str]) -> None:
        if value not in allowed:
            raise CommandError(f"Unknown {label}: {value}.")


def rows_by_slug(rows: list[dict]) -> dict[str, dict]:
    return {row["slug"]: row for row in rows}


def _parse_time(value: str) -> time:
    hour, minute = value.split(":")
    return time(int(hour), int(minute))
