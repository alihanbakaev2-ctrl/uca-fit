"""Remove empty member templates and merge same-name duplicates.

Dry run by default. Only member-owned templates are touched; official
templates (no owner) are curated by staff and left alone.
"""

from __future__ import annotations

from collections import defaultdict

from django.core.management.base import BaseCommand
from django.db import transaction
from django.db.models import Count

from tracking.models import WorkoutSession
from workouts.models import WorkoutTemplate


class Command(BaseCommand):
    help = (
        "Delete member templates with 0 exercises and no sessions, and merge "
        "exact duplicates (same owner and name), keeping the one with exercises."
    )

    def add_arguments(self, parser) -> None:
        mode = parser.add_mutually_exclusive_group()
        mode.add_argument(
            "--dry-run",
            action="store_true",
            help="Print what would change without writing (default).",
        )
        mode.add_argument(
            "--apply",
            action="store_true",
            help="Make the changes.",
        )

    def handle(self, *args, **options) -> None:
        apply = options["apply"]
        prefix = "" if apply else "[dry-run] "
        merged = deleted = skipped = 0
        with transaction.atomic():
            templates = list(
                WorkoutTemplate.objects.filter(owner__isnull=False)
                .annotate(
                    exercise_count=Count("template_exercises", distinct=True),
                    session_count=Count("sessions", distinct=True),
                    program_day_count=Count("program_days", distinct=True),
                )
                .order_by("owner_id", "name", "pk")
            )
            groups: dict[tuple[int, str], list[WorkoutTemplate]] = defaultdict(list)
            for template in templates:
                groups[(template.owner_id, template.name)].append(template)

            gone: set[int] = set()
            for (owner_id, name), group in groups.items():
                if len(group) < 2:
                    continue
                keep = max(group, key=lambda item: (item.exercise_count, item.pk))
                keep_plan = _plan(keep)
                for extra in group:
                    if extra.pk == keep.pk:
                        continue
                    same = extra.exercise_count == 0 or _plan(extra) == keep_plan
                    if not same or extra.program_day_count:
                        skipped += 1
                        self.stdout.write(
                            f"{prefix}skip duplicate #{extra.pk} {name!r} "
                            f"(owner {owner_id}): differs from #{keep.pk} "
                            "or is used by a program"
                        )
                        continue
                    self.stdout.write(
                        f"{prefix}merge #{extra.pk} {name!r} "
                        f"({extra.exercise_count} exercises, "
                        f"{extra.session_count} sessions) into #{keep.pk} "
                        f"({keep.exercise_count} exercises), owner {owner_id}"
                    )
                    if apply:
                        WorkoutSession.objects.filter(template=extra).update(
                            template=keep
                        )
                        extra.delete()
                    gone.add(extra.pk)
                    merged += 1

            for template in templates:
                if template.pk in gone or template.exercise_count:
                    continue
                if template.session_count or template.program_day_count:
                    continue
                self.stdout.write(
                    f"{prefix}delete empty #{template.pk} {template.name!r} "
                    f"(owner {template.owner_id})"
                )
                if apply:
                    template.delete()
                deleted += 1

        verb = "Done" if apply else "Would change"
        self.stdout.write(
            self.style.SUCCESS(
                f"{verb}: {merged} merged, {deleted} empty deleted, "
                f"{skipped} duplicates skipped."
            )
        )
        if not apply:
            self.stdout.write("Run again with --apply to make these changes.")


def _plan(template: WorkoutTemplate) -> list[int]:
    return list(
        template.template_exercises.order_by("position").values_list(
            "exercise_id", flat=True
        )
    )
