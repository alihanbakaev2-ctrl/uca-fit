"""Give every official exercise the best correct demo, never a wrong one.

    python manage.py build_demo_library            # dry run: reports only
    python manage.py build_demo_library --apply    # download and save

Reports go to reports/demo_library_plan.csv (one row per exercise) and
reports/demo_library_review.csv (near misses a person should check).
Approve a near miss by adding its "approve_with" line to
apps/exercises/demos/overrides.json and running again.
"""

from __future__ import annotations

import csv
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from exercises.covers.wger import WgerClient
from exercises.demos import sources
from exercises.demos.pipeline import (
    ACTION_ATTACH,
    DEFAULT_OVERRIDES,
    STEP_FEDB,
    STEP_NAMNQ,
    STEP_WGER_IMAGES,
    STEP_WGER_VIDEO,
    apply_decision,
    is_current,
    load_overrides,
    plan,
)
from exercises.models import Exercise, ExerciseStatus

PLAN_COLUMNS = [
    "exercise",
    "name",
    "action",
    "step",
    "candidate_id",
    "candidate_name",
    "score",
    "override",
    "license",
    "author",
    "origin_url",
    "current_source",
    "changes",
]
REVIEW_COLUMNS = [
    "exercise",
    "name",
    "primary_muscle",
    "equipment",
    "step",
    "candidate_id",
    "candidate_name",
    "candidate_muscles",
    "candidate_equipment",
    "score",
    "reasons",
    "origin_url",
    "approve_with",
]


class Command(BaseCommand):
    help = (
        "Match official exercises to exact-match open demos (CC0 clips, wger, "
        "Free Exercise DB). Dry run by default; --apply saves."
    )

    def add_arguments(self, parser) -> None:
        parser.add_argument("--apply", action="store_true", help="Download and save.")
        parser.add_argument("--only", default="", metavar="SLUG")
        parser.add_argument(
            "--skip",
            action="append",
            default=[],
            choices=[STEP_NAMNQ, STEP_WGER_VIDEO, STEP_FEDB, STEP_WGER_IMAGES],
            help="Leave a source out (repeatable).",
        )
        parser.add_argument(
            "--wger-stream",
            action="store_true",
            help="Link wger videos (video_external) instead of downloading them.",
        )
        parser.add_argument("--overrides", default=str(DEFAULT_OVERRIDES))
        parser.add_argument(
            "--reports", default=str(Path(settings.BASE_DIR) / "reports")
        )

    def handle(self, *args: Any, **options: Any) -> None:
        do_apply = bool(options["apply"])
        skip = set(options["skip"])
        exercises = list(
            Exercise.objects.filter(
                is_custom=False, is_active=True, status=ExerciseStatus.OFFICIAL
            ).order_by("name")
        )
        if options["only"]:
            exercises = [e for e in exercises if e.slug == options["only"]]
            if not exercises:
                raise CommandError(f"No active official exercise {options['only']}")

        catalogs = self._load_catalogs(skip, strict=do_apply)
        overrides = load_overrides(Path(options["overrides"]))
        decisions = plan(exercises, catalogs, overrides)

        reports = Path(options["reports"])
        reports.mkdir(parents=True, exist_ok=True)
        plan_rows, review_rows = [], []
        for decision in decisions:
            review_rows += decision.review
            plan_rows.append(self._plan_row(decision))
        self._write(reports / "demo_library_plan.csv", PLAN_COLUMNS, plan_rows)
        self._write(reports / "demo_library_review.csv", REVIEW_COLUMNS, review_rows)

        by_step = Counter(
            d.step if d.action == ACTION_ATTACH else d.action for d in decisions
        )
        self.stdout.write("Plan:")
        for key in (
            "keep_own",
            *[STEP_NAMNQ, STEP_WGER_VIDEO, STEP_FEDB, STEP_WGER_IMAGES],
            "none",
        ):
            self.stdout.write(f"  {key:12} {by_step.get(key, 0)}")
        reviewed = len({row["exercise"] for row in review_rows})
        self.stdout.write(
            f"  review list: {len(review_rows)} rows for {reviewed} exercises"
        )
        self.stdout.write(f"Wrote {reports / 'demo_library_plan.csv'}")
        self.stdout.write(f"Wrote {reports / 'demo_library_review.csv'}")

        if not do_apply:
            self.stdout.write("Dry run. Re-run with --apply to save.")
            return

        results: Counter[str] = Counter()
        for decision in decisions:
            try:
                outcome = apply_decision(decision, wger_stream=options["wger_stream"])
            except Exception as exc:  # one bad download must not stop the run
                outcome = "failed"
                self.stderr.write(f"  {decision.exercise.slug}: {exc}")
            results[outcome] += 1
            if outcome in {"updated", "cleared"}:
                self.stdout.write(f"  {outcome:8} {decision.exercise.slug}")
        summary = ", ".join(f"{k} {v}" for k, v in sorted(results.items()))
        style = self.style.WARNING if results.get("failed") else self.style.SUCCESS
        self.stdout.write(style(f"Applied: {summary}"))

    def _load_catalogs(self, skip: set[str], *, strict: bool) -> dict[str, list]:
        catalogs: dict[str, list] = {}

        def attempt(label: str, loader):
            try:
                return loader()
            except Exception as exc:
                if strict:
                    raise CommandError(
                        f"Could not load {label}: {exc}. Fix the network or pass "
                        f"--skip for it; applying without it could pick a "
                        f"lower-priority demo."
                    ) from exc
                self.stderr.write(f"Warning: could not load {label}: {exc}")
                return None

        if STEP_NAMNQ not in skip:
            catalogs[STEP_NAMNQ] = attempt("namnq catalog", sources.load_namnq) or []
        if not {STEP_WGER_VIDEO, STEP_WGER_IMAGES} <= skip:
            cache = Path(tempfile.gettempdir()) / "uca-wger-cache"
            loaded = attempt("wger", lambda: sources.load_wger(WgerClient(cache)))
            videos, images = loaded or ([], [])
            if STEP_WGER_VIDEO not in skip:
                catalogs[STEP_WGER_VIDEO] = videos
            if STEP_WGER_IMAGES not in skip:
                catalogs[STEP_WGER_IMAGES] = images
        if STEP_FEDB not in skip:
            catalogs[STEP_FEDB] = attempt("Free Exercise DB", sources.load_fedb) or []
        for step, items in catalogs.items():
            self.stdout.write(f"Loaded {len(items):4} candidates for {step}")
        return catalogs

    def _plan_row(self, decision) -> dict[str, str]:
        candidate = decision.candidate
        evaluation = decision.evaluation
        exercise = decision.exercise
        return {
            "exercise": exercise.slug,
            "name": exercise.name,
            "action": decision.action,
            "step": decision.step,
            "candidate_id": candidate.source_id if candidate else "",
            "candidate_name": (
                evaluation.matched_name
                if evaluation
                else (candidate.label if candidate else "")
            ),
            "score": f"{evaluation.score:.3f}" if evaluation else "",
            "override": "yes" if decision.override else "",
            "license": candidate.license if candidate else "",
            "author": candidate.author if candidate else "",
            "origin_url": candidate.origin_url if candidate else "",
            "current_source": exercise.demo_source
            or (exercise.video_file.name if exercise.video_file else ""),
            "changes": "" if is_current(exercise, decision) else "yes",
        }

    def _write(self, path: Path, columns: list[str], rows: list[dict]) -> None:
        with path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=columns)
            writer.writeheader()
            for row in rows:
                writer.writerow({key: row.get(key, "") for key in columns})
