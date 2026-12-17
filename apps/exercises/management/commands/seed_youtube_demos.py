"""Store the hand-picked YouTube demo on each official exercise."""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand

from exercises.demos.youtube import apply_mapping, load_mapping
from exercises.models import Exercise


class Command(BaseCommand):
    help = (
        "Set youtube_id from apps/exercises/demos/youtube_demos.json. "
        "Exercises that already have one are left alone unless --overwrite."
    )

    def add_arguments(self, parser) -> None:
        parser.add_argument("--overwrite", action="store_true")
        parser.add_argument("--only", metavar="SLUG")

    def handle(self, *args: Any, **options: Any) -> None:
        load_mapping.cache_clear()
        official = Exercise.objects.filter(is_custom=False)
        updated, skipped = apply_mapping(
            official, overwrite=options["overwrite"], only=options["only"]
        )
        mapped = set(load_mapping())
        unmapped = official.exclude(slug__in=mapped).values_list("slug", flat=True)
        self.stdout.write(
            self.style.SUCCESS(f"Updated {updated}, unchanged {skipped}.")
        )
        for slug in unmapped:
            self.stdout.write(f"No YouTube demo mapped: {slug}")
