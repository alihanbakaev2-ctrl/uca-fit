"""Deprecated: use build_demo_library.

The old version filled gaps with a clip for the same muscle group, which put
wrong demos in the app. This name now runs the exact-match pipeline so old
scripts keep working.
"""

from __future__ import annotations

from typing import Any

from django.core.management import call_command
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Deprecated alias for `build_demo_library --apply`."

    def add_arguments(self, parser) -> None:
        parser.add_argument("--force", action="store_true", help="Ignored.")

    def handle(self, *args: Any, **options: Any) -> None:
        self.stderr.write(
            "seed_exercise_videos is deprecated; running build_demo_library --apply."
        )
        call_command(
            "build_demo_library", apply=True, stdout=self.stdout, stderr=self.stderr
        )
