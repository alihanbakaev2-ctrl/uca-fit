"""Generate exercise grid cover photos from attached demo videos."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
from typing import Any

import imageio.v3 as iio
from django.conf import settings
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from PIL import Image

from exercises.models import Exercise


class Command(BaseCommand):
    help = (
        "Extract a still frame from each exercise demo video and save it as "
        "the cover image used on library cards (safe to re-run)."
    )

    def add_arguments(self, parser) -> None:
        parser.add_argument(
            "--force",
            action="store_true",
            help="Replace covers that are already attached.",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        force = bool(options["force"])
        media_root = Path(settings.MEDIA_ROOT)
        qs = (
            Exercise.objects.filter(is_custom=False, is_active=True)
            .exclude(video_file="")
            .order_by("name")
        )
        updated = 0
        cache: dict[str, bytes] = {}

        for exercise in qs:
            if exercise.image and not force:
                continue
            video_path = media_root / exercise.video_file.name
            if not video_path.is_file():
                self.stderr.write(f"Missing video for {exercise.slug}: {video_path}")
                continue
            key = exercise.video_file.name
            if key not in cache:
                cache[key] = self._frame_jpeg(video_path)
            jpeg = cache[key]
            filename = f"{exercise.slug}.jpg"
            with transaction.atomic():
                if exercise.image:
                    exercise.image.delete(save=False)
                exercise.image.save(filename, ContentFile(jpeg), save=True)
            updated += 1
            self.stdout.write(f"  {exercise.slug}")

        ready = (
            Exercise.objects.filter(is_custom=False, is_active=True)
            .exclude(image="")
            .count()
        )
        total = Exercise.objects.filter(is_custom=False, is_active=True).count()
        self.stdout.write(
            self.style.SUCCESS(
                f"Saved covers for {updated} exercises. Coverage: {ready}/{total}."
            )
        )

    def _frame_jpeg(self, video_path: Path) -> bytes:
        # Prefer a mid-clip frame so the pose is visible.
        try:
            meta = iio.immeta(video_path, plugin="FFMPEG")
        except Exception:
            meta = {}
        raw_nframes = meta.get("nframes")
        try:
            nframes = int(raw_nframes) if raw_nframes not in (None, float("inf")) else 0
        except (TypeError, OverflowError, ValueError):
            nframes = 0
        fps = float(meta.get("fps") or 0) or 30.0
        duration = float(meta.get("duration") or 0)
        if duration > 0:
            index = max(0, int(duration * fps * 0.35))
        elif nframes > 1:
            index = max(0, min(nframes - 1, int(nframes * 0.35)))
        else:
            index = 8
        try:
            frame = iio.imread(video_path, index=index, plugin="FFMPEG")
        except Exception:
            try:
                frame = iio.imread(video_path, index=0, plugin="FFMPEG")
            except Exception as exc:
                raise CommandError(
                    f"Could not read frame from {video_path}: {exc}"
                ) from exc

        image = Image.fromarray(frame).convert("RGB")
        image.thumbnail((720, 720))
        buf = BytesIO()
        image.save(buf, format="JPEG", quality=85, optimize=True)
        return buf.getvalue()
