"""Placeholder for demo campus data."""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Load demo gym data."

    def handle(self, *args: Any, **options: Any) -> None:
        self.stdout.write(self.style.WARNING("No seed data yet."))
