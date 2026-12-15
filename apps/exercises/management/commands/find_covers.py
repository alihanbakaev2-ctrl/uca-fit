"""Find reference cover photos from Free Exercise DB and wger."""

from __future__ import annotations

import csv
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Any
from urllib.request import Request, urlopen

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from PIL import Image

from exercises.covers.matching import (
    AUTO_CHOOSE_THRESHOLD,
    MATCH_THRESHOLD,
    equipment_compatible,
    match_score,
)
from exercises.covers.wger import WgerClient
from exercises.models import Exercise, ExerciseStatus

FEDB_REPO = "https://github.com/yuhonas/free-exercise-db.git"
FEDB_SOURCE = "free-exercise-db"
WGER_SOURCE = "wger"
CANDIDATE_COLUMNS = [
    "exercise",
    "our_equipment",
    "source",
    "candidate_name",
    "candidate_equipment",
    "score",
    "image_url",
    "licence",
    "author",
    "source_page",
    "chosen",
    "notes",
]


@dataclass(frozen=True)
class Candidate:
    source: str
    candidate_name: str
    candidate_equipment: str
    score: float
    image_url: str
    licence: str
    author: str
    source_page: str
    notes: str = ""


class Command(BaseCommand):
    help = (
        "Match Free Exercise DB / wger images to official exercises. "
        "Default is --dry-run (reports only)."
    )

    def add_arguments(self, parser) -> None:
        parser.add_argument(
            "--dry-run",
            action="store_true",
            default=True,
            help="Write CSV reports only (default).",
        )
        parser.add_argument(
            "--apply",
            metavar="FILE.csv",
            default="",
            help="Download and attach covers for chosen=yes rows in FILE.csv.",
        )
        parser.add_argument(
            "--only",
            metavar="SLUG",
            default="",
            help="Limit dry-run matching to one exercise slug.",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        apply_path = (options.get("apply") or "").strip()
        if apply_path:
            self._apply(Path(apply_path))
            return
        self._dry_run(only_slug=(options.get("only") or "").strip())

    def _dry_run(self, *, only_slug: str) -> None:
        reports = Path(settings.BASE_DIR) / "reports"
        reports.mkdir(parents=True, exist_ok=True)
        candidates_path = reports / "cover_candidates.csv"
        unmatched_path = reports / "cover_unmatched.csv"

        exercises = list(
            Exercise.objects.filter(
                is_custom=False,
                is_active=True,
                status=ExerciseStatus.OFFICIAL,
                cover="",
            ).order_by("name")
        )
        if only_slug:
            exercises = [item for item in exercises if item.slug == only_slug]
            if not exercises:
                raise CommandError(f"No active official exercise with slug {only_slug}")

        fedb_tmp = Path(tempfile.mkdtemp(prefix="uca-fedb-"))
        wger_cache = Path(tempfile.gettempdir()) / "uca-wger-cache"
        try:
            fedb_rows = self._load_fedb(fedb_tmp)
            wger_rows = WgerClient(wger_cache).load_exercises()

            candidate_rows: list[dict[str, str]] = []
            unmatched_rows: list[dict[str, str]] = []
            counts = {FEDB_SOURCE: 0, WGER_SOURCE: 0}

            for exercise in exercises:
                matches = self._match_exercise(exercise, fedb_rows, prefer=FEDB_SOURCE)
                source_used = FEDB_SOURCE
                if not matches:
                    matches = self._match_exercise(
                        exercise, wger_rows, prefer=WGER_SOURCE
                    )
                    source_used = WGER_SOURCE

                if not matches:
                    unmatched_rows.append(
                        {
                            "exercise": exercise.slug,
                            "name": exercise.name,
                            "our_equipment": exercise.equipment_type,
                            "notes": "no match >= 0.85 with compatible equipment",
                        }
                    )
                    continue

                counts[source_used] = counts.get(source_used, 0) + 1
                for index, candidate in enumerate(matches[:3]):
                    chosen = ""
                    if (
                        index == 0
                        and candidate.score >= AUTO_CHOOSE_THRESHOLD
                        and equipment_compatible(
                            exercise.equipment_type,
                            candidate.candidate_equipment,
                            candidate_name=candidate.candidate_name,
                        )
                    ):
                        chosen = "yes"
                    candidate_rows.append(
                        {
                            "exercise": exercise.slug,
                            "our_equipment": exercise.equipment_type,
                            "source": candidate.source,
                            "candidate_name": candidate.candidate_name,
                            "candidate_equipment": candidate.candidate_equipment,
                            "score": f"{candidate.score:.4f}",
                            "image_url": candidate.image_url,
                            "licence": candidate.licence,
                            "author": candidate.author,
                            "source_page": candidate.source_page,
                            "chosen": chosen,
                            "notes": candidate.notes,
                        }
                    )

            self._write_csv(candidates_path, CANDIDATE_COLUMNS, candidate_rows)
            self._write_csv(
                unmatched_path,
                ["exercise", "name", "our_equipment", "notes"],
                unmatched_rows,
            )

            self.stdout.write(
                f"Source 1 ({FEDB_SOURCE}): {counts.get(FEDB_SOURCE, 0)} exercises"
            )
            self.stdout.write(
                f"Source 2 ({WGER_SOURCE}): {counts.get(WGER_SOURCE, 0)} exercises"
            )
            self.stdout.write(f"Unmatched: {len(unmatched_rows)}")
            self.stdout.write(f"Wrote {candidates_path}")
            self.stdout.write(f"Wrote {unmatched_path}")

            # Lowest-confidence top match per exercise.
            best_by_exercise: dict[str, dict[str, str]] = {}
            for row in candidate_rows:
                current = best_by_exercise.get(row["exercise"])
                if current is None or float(row["score"]) > float(current["score"]):
                    best_by_exercise[row["exercise"]] = row
            lowest = sorted(
                best_by_exercise.values(), key=lambda row: float(row["score"])
            )[:15]
            self.stdout.write("15 lowest-confidence top matches:")
            for row in lowest:
                self.stdout.write(
                    f"  {float(row['score']):.4f}  {row['exercise']}  "
                    f"<- {row['candidate_name']} ({row['source']})"
                )
        finally:
            shutil.rmtree(fedb_tmp, ignore_errors=True)

    def _apply(self, csv_path: Path) -> None:
        if not csv_path.is_file():
            raise CommandError(f"CSV not found: {csv_path}")
        rows = list(csv.DictReader(csv_path.open(encoding="utf-8")))
        chosen = [
            row for row in rows if (row.get("chosen") or "").strip().lower() == "yes"
        ]
        if not chosen:
            self.stdout.write("No chosen=yes rows.")
            return

        fedb_tmp = Path(tempfile.mkdtemp(prefix="uca-fedb-apply-"))
        try:
            self._clone_fedb(fedb_tmp)
            applied = 0
            for row in chosen:
                slug = (row.get("exercise") or "").strip()
                exercise = Exercise.objects.filter(slug=slug).first()
                if exercise is None:
                    self.stderr.write(f"Skip missing exercise {slug}")
                    continue
                if exercise.cover and not exercise.cover_is_reference:
                    self.stdout.write(f"Skip manager cover: {slug}")
                    continue
                if exercise.cover and exercise.cover_is_reference:
                    self.stdout.write(f"Skip existing reference cover: {slug}")
                    continue
                image_bytes = self._download_image(row, fedb_tmp)
                webp = self._to_cover_webp(image_bytes)
                with transaction.atomic():
                    exercise.cover.save(
                        f"{exercise.slug}.webp",
                        ContentFile(webp),
                        save=False,
                    )
                    exercise.cover_source = (row.get("source") or "").strip()
                    exercise.cover_license = (row.get("licence") or "").strip()
                    exercise.cover_author = (row.get("author") or "").strip()
                    exercise.cover_origin_url = (row.get("source_page") or "").strip()
                    exercise.cover_is_reference = True
                    exercise.save(
                        update_fields=[
                            "cover",
                            "cover_source",
                            "cover_license",
                            "cover_author",
                            "cover_origin_url",
                            "cover_is_reference",
                        ]
                    )
                applied += 1
                self.stdout.write(f"Applied {slug}")
            self.stdout.write(self.style.SUCCESS(f"Applied {applied} covers."))
        finally:
            shutil.rmtree(fedb_tmp, ignore_errors=True)

    def _match_exercise(
        self,
        exercise: Exercise,
        catalog: list[dict[str, Any]],
        *,
        prefer: str,
    ) -> list[Candidate]:
        scored: list[Candidate] = []
        for row in catalog:
            if row.get("source") != prefer:
                continue
            names = row.get("names") or [row.get("name")]
            best_name = ""
            best = 0.0
            for name in names:
                if not name:
                    continue
                score = match_score(exercise.name, name)
                if score > best:
                    best = score
                    best_name = name
            if best < MATCH_THRESHOLD:
                continue
            equipment = row.get("equipment") or ""
            if not equipment_compatible(
                exercise.equipment_type,
                equipment,
                candidate_name=best_name,
            ):
                continue
            scored.append(
                Candidate(
                    source=prefer,
                    candidate_name=best_name,
                    candidate_equipment=str(equipment),
                    score=best,
                    image_url=str(row.get("image_url") or ""),
                    licence=str(row.get("licence") or ""),
                    author=str(row.get("author") or ""),
                    source_page=str(row.get("source_page") or ""),
                    notes="",
                )
            )
        scored.sort(key=lambda item: item.score, reverse=True)
        return scored

    def _load_fedb(self, dest: Path) -> list[dict[str, Any]]:
        self._clone_fedb(dest)
        payload = dest / "dist" / "exercises.json"
        if not payload.is_file():
            raise CommandError("free-exercise-db dist/exercises.json missing")
        import json

        data = json.loads(payload.read_text(encoding="utf-8"))
        rows: list[dict[str, Any]] = []
        for item in data:
            images = item.get("images") or []
            if not images:
                continue
            image_rel = images[0]
            image_path = dest / "exercises" / image_rel
            rows.append(
                {
                    "source": FEDB_SOURCE,
                    "name": item.get("name") or "",
                    "names": [item.get("name") or ""],
                    "equipment": item.get("equipment") or "body only",
                    "image_url": str(image_path),
                    "licence": "Unlicense",
                    "licence_full": "Unlicense",
                    "author": "",
                    "source_page": (
                        "https://github.com/yuhonas/free-exercise-db/tree/main/exercises/"
                        f"{item.get('id')}"
                    ),
                    "id": item.get("id") or "",
                }
            )
        return rows

    def _clone_fedb(self, dest: Path) -> None:
        dest.mkdir(parents=True, exist_ok=True)
        if (dest / "dist" / "exercises.json").exists():
            return
        result = subprocess.run(
            ["git", "clone", "--depth", "1", FEDB_REPO, str(dest)],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            raise CommandError(f"git clone failed: {result.stderr or result.stdout}")

    def _download_image(self, row: dict[str, str], fedb_root: Path) -> bytes:
        source = (row.get("source") or "").strip()
        image_url = (row.get("image_url") or "").strip()
        if source == FEDB_SOURCE:
            path = Path(image_url)
            if not path.is_file():
                # Re-resolve relative to freshly cloned tree.
                marker = "exercises"
                parts = Path(image_url).parts
                if marker in parts:
                    idx = parts.index(marker)
                    path = fedb_root.joinpath(*parts[idx:])
            if not path.is_file():
                raise CommandError(f"FEDB image missing: {image_url}")
            return path.read_bytes()
        request = Request(
            image_url,
            headers={"User-Agent": "UCAFit/1.0 (cover apply)", "Accept": "*/*"},
        )
        with urlopen(request, timeout=60) as response:
            return response.read()

    def _to_cover_webp(self, raw: bytes) -> bytes:
        image = Image.open(BytesIO(raw)).convert("RGB")
        max_w = 800
        if image.width > max_w:
            ratio = max_w / float(image.width)
            image = image.resize(
                (max_w, max(1, int(image.height * ratio))),
                Image.Resampling.LANCZOS,
            )
        target_ratio = 4 / 3
        width, height = image.size
        current = width / height if height else target_ratio
        if current > target_ratio:
            new_w = int(height * target_ratio)
            left = (width - new_w) // 2
            image = image.crop((left, 0, left + new_w, height))
        elif current < target_ratio:
            new_h = int(width / target_ratio)
            top = (height - new_h) // 2
            image = image.crop((0, top, width, top + new_h))
        quality = 80
        while quality >= 40:
            buf = BytesIO()
            image.save(buf, format="WEBP", quality=quality, method=6)
            data = buf.getvalue()
            if len(data) <= 120 * 1024:
                return data
            quality -= 10
        return data

    def _write_csv(
        self, path: Path, fieldnames: list[str], rows: list[dict[str, str]]
    ) -> None:
        with path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fieldnames)
            writer.writeheader()
            for row in rows:
                writer.writerow({key: row.get(key, "") for key in fieldnames})
