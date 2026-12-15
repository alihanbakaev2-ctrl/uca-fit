"""Attach public-domain demo videos to official library exercises.

Videos come from namnq/workout-free-videos (CC0-1.0) via jsDelivr.
Each library exercise is matched by name; unmatched ones fall back to the
closest clip for the same muscle group so every official exercise gets a demo.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from exercises.models import Exercise

CDN = "https://cdn.jsdelivr.net/gh/namnq/workout-free-videos@v2.0.0/"
CATALOG_URL = CDN + "data/exercises.json"

# Explicit overrides when fuzzy match would pick the wrong movement.
ALIASES: dict[str, str] = {
    "barbell-bench-press": "dumbbell-bench-press",
    "incline-dumbbell-press": "incline-bench-press",
    "machine-chest-press": "dumbbell-bench-press",
    "push-up": "chest-dip",
    "incline-push-up": "chest-dip",
    "decline-push-up": "chest-dip",
    "dumbbell-fly": "dumbbell-bench-press",
    "dumbbell-pullover": "dumbbell-bench-press",
    "barbell-floor-press": "dumbbell-bench-press",
    "barbell-bent-over-row": "bent-over-row",
    "bent-over-dumbbell-row": "bent-over-row",
    "one-arm-dumbbell-row": "bent-over-row",
    "chest-supported-dumbbell-row": "machine-t-bar-row",
    "seated-low-row": "seated-cable-row",
    "lat-pulldown-wide": "lat-pull-down",
    "lat-pulldown-neutral": "lat-pull-down",
    "pull-up": "wide-grip-pull-up",
    "chin-up": "wide-grip-pull-up",
    "negative-pull-up": "wide-grip-pull-up",
    "scapular-pull-up": "wide-grip-pull-up",
    "dead-hang": "wide-grip-pull-up",
    "conventional-deadlift": "stiff-leg-deadlift",
    "sumo-deadlift": "stiff-leg-deadlift",
    "barbell-romanian-deadlift": "stiff-leg-deadlift",
    "dumbbell-romanian-deadlift": "stiff-leg-deadlift",
    "kettlebell-deadlift": "stiff-leg-deadlift",
    "barbell-good-morning": "good-mornings",
    "back-extension-on-bench": "hyperextension",
    "barbell-curl": "standing-barbell-curl",
    "dumbbell-biceps-curl": "standing-barbell-curl",
    "ez-bar-curl": "standing-barbell-curl",
    "hammer-curl": "dumbbell-hammer-preacher-curl",
    "concentration-curl": "incline-dumbbell-curl",
    "machine-preacher-curl": "dumbbell-hammer-preacher-curl",
    "ez-bar-reverse-curl": "reverse-grip-barbell-curl",
    "ez-bar-skull-crusher": "ez-bar-skullcrusher",
    "bench-dips": "weighted-tricep-dips",
    "triceps-kickback": "ez-bar-skullcrusher",
    "overhead-dumbbell-triceps-extension": "ez-bar-skullcrusher",
    "lying-dumbbell-triceps-extension": "ez-bar-skullcrusher",
    "arnold-press": "military-press",
    "seated-dumbbell-shoulder-press": "military-press",
    "standing-dumbbell-shoulder-press": "military-press",
    "standing-overhead-press": "military-press",
    "push-press": "military-press",
    "lateral-raise": "dumbbell-lateral-raise",
    "front-raise": "dumbbell-lateral-raise",
    "bent-over-rear-delt-fly": "bent-over-low-pulley-rear-delt-fly",
    "ez-bar-upright-row": "barbell-upright-row",
    "kettlebell-clean-and-press": "military-press",
    "kettlebell-halo": "dumbbell-lateral-raise",
    "barbell-shrug": "barbell-shrug",
    "dumbbell-shrug": "dumbbell-shrug",
    "bodyweight-squat": "barbell-back-squat",
    "dumbbell-goblet-squat": "barbell-back-squat",
    "kettlebell-goblet-squat": "barbell-back-squat",
    "jump-squat": "barbell-back-squat",
    "bulgarian-split-squat": "barbell-back-squat",
    "leg-press": "leg-press",
    "narrow-stance-leg-press": "leg-press",
    "wide-stance-leg-press": "leg-press",
    "dumbbell-reverse-lunge": "barbell-back-squat",
    "barbell-reverse-lunge": "barbell-back-squat",
    "dumbbell-walking-lunge": "barbell-back-squat",
    "dumbbell-step-up": "barbell-back-squat",
    "barbell-hip-thrust": "barbell-hip-thrust",
    "dumbbell-hip-thrust": "barbell-hip-thrust",
    "glute-bridge": "barbell-hip-thrust",
    "barbell-glute-bridge": "barbell-hip-thrust",
    "single-leg-glute-bridge": "barbell-hip-thrust",
    "kettlebell-swing": "barbell-hip-thrust",
    "leg-press-calf-raise": "45-degree-leg-press-calf-raise",
    "crunch": "weighted-crunch",
    "bicycle-crunch": "weighted-crunch",
    "plank": "sit-up",
    "side-plank": "sit-up",
    "hollow-hold": "sit-up",
    "bird-dog": "superman",
    "mountain-climber": "sit-up",
    "hanging-knee-raise": "lying-floor-leg-raise",
    "hanging-leg-raise": "lying-floor-leg-raise",
    "toes-to-bar": "lying-floor-leg-raise",
    "kettlebell-russian-twist": "tall-kneeling-cable-chop",
    "plate-russian-twist": "tall-kneeling-cable-chop",
    "burpee": "barbell-back-squat",
    "dumbbell-thruster": "military-press",
    "dumbbell-farmer-carry": "plate-pinch-carry",
    "kettlebell-suitcase-carry": "plate-pinch-carry",
    "kettlebell-row": "bent-over-row",
    "kettlebell-snatch": "military-press",
    "turkish-get-up": "military-press",
    "light-barbell-complex": "bent-over-row",
    "treadmill-run": "cradle-walk",
    "treadmill-walk": "cradle-walk",
    "treadmill-incline-walk": "cradle-walk",
    "treadmill-intervals": "cradle-walk",
    "stationary-bike-steady": "cradle-walk",
    "stationary-bike-intervals": "cradle-walk",
    "elliptical-steady": "cradle-walk",
    "elliptical-intervals": "cradle-walk",
}

MUSCLE_FALLBACK: dict[str, str] = {
    "chest": "dumbbell-bench-press",
    "back": "bent-over-row",
    "shoulders": "military-press",
    "biceps": "standing-barbell-curl",
    "triceps": "ez-bar-skullcrusher",
    "forearms": "reverse-grip-barbell-curl",
    "quadriceps": "leg-press",
    "hamstrings": "stiff-leg-deadlift",
    "glutes": "barbell-hip-thrust",
    "calves": "standing-machine-calf-raise",
    "core": "weighted-crunch",
    "full_body": "barbell-back-squat",
}


def _norm(value: str) -> str:
    value = value.lower()
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return re.sub(r"\s+", " ", value).strip()


class Command(BaseCommand):
    help = (
        "Download CC0 demo clips and attach one to every official exercise "
        "(safe to re-run)."
    )

    def add_arguments(self, parser) -> None:
        parser.add_argument(
            "--force",
            action="store_true",
            help="Replace videos that are already attached.",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        force = bool(options["force"])
        catalog = self._load_catalog()
        by_slug = {item["slug"]: item for item in catalog}
        media_root = Path(settings.MEDIA_ROOT)
        dest_dir = media_root / "exercise_videos" / "cc0"
        dest_dir.mkdir(parents=True, exist_ok=True)

        needed_slugs: set[str] = set()
        assignments: list[tuple[Exercise, str]] = []
        qs = Exercise.objects.filter(is_custom=False, is_active=True).order_by("name")
        for exercise in qs:
            if exercise.video_file and not force:
                continue
            source_slug = self._match(exercise, catalog, by_slug)
            if source_slug not in by_slug:
                raise CommandError(
                    f"Missing source clip for {exercise.slug}: {source_slug}"
                )
            needed_slugs.add(source_slug)
            assignments.append((exercise, source_slug))

        self.stdout.write(f"Downloading {len(needed_slugs)} unique clips…")
        for slug in sorted(needed_slugs):
            self._ensure_file(by_slug[slug], dest_dir)

        updated = 0
        with transaction.atomic():
            for exercise, source_slug in assignments:
                rel = f"exercise_videos/cc0/{source_slug}.mp4"
                if exercise.video_file.name == rel and not force:
                    continue
                exercise.video_file.name = rel
                exercise.save(update_fields=["video_file"])
                updated += 1

        ready = (
            Exercise.objects.filter(is_custom=False, is_active=True)
            .exclude(video_file="")
            .count()
        )
        total = Exercise.objects.filter(is_custom=False, is_active=True).count()
        self.stdout.write(
            self.style.SUCCESS(
                f"Attached demos to {updated} exercises. Coverage: {ready}/{total}."
            )
        )

    def _load_catalog(self) -> list[dict]:
        try:
            with urllib.request.urlopen(CATALOG_URL, timeout=60) as response:
                return json.load(response)
        except urllib.error.URLError as exc:
            raise CommandError(f"Could not fetch video catalog: {exc}") from exc

    def _match(
        self,
        exercise: Exercise,
        catalog: list[dict],
        by_slug: dict[str, dict],
    ) -> str:
        if exercise.slug in ALIASES:
            return ALIASES[exercise.slug]

        target = _norm(exercise.name)
        best_slug = ""
        best_score = 0.0
        for item in catalog:
            score = SequenceMatcher(None, target, _norm(item["name"])).ratio()
            slug_score = SequenceMatcher(
                None, _norm(exercise.slug), _norm(item["slug"])
            ).ratio()
            score = max(score, slug_score)
            if score > best_score:
                best_score = score
                best_slug = item["slug"]

        if best_score >= 0.72 and best_slug in by_slug:
            return best_slug

        fallback = MUSCLE_FALLBACK.get(exercise.primary_muscle, "barbell-back-squat")
        return fallback

    def _ensure_file(self, item: dict, dest_dir: Path) -> Path:
        slug = item["slug"]
        dest = dest_dir / f"{slug}.mp4"
        if dest.exists() and dest.stat().st_size > 1000:
            return dest
        url = CDN + item["video"]["path"]
        self.stdout.write(f"  {slug}")
        try:
            urllib.request.urlretrieve(url, dest)
        except urllib.error.URLError as exc:
            if dest.exists():
                dest.unlink()
            raise CommandError(f"Failed to download {url}: {exc}") from exc
        if dest.stat().st_size < 1000:
            dest.unlink(missing_ok=True)
            raise CommandError(f"Download too small for {slug}")
        return dest
