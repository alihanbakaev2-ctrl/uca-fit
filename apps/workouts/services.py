"""Choose, clone, and schedule programs and templates."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Max
from django.utils import timezone
from django.utils.translation import gettext as _

from core.choices import ExperienceLevel, Goal

from .models import (
    Program,
    ProgramDay,
    ProgramStatus,
    TemplateExercise,
    UserProgram,
    WorkoutTemplate,
)


def recommend_program(
    *,
    goal: str,
    experience: str,
    days_per_week: int,
    session_length_min: int,
) -> Program | None:
    """Pick the official program that best matches the member's answers.

    Goal is worth the most, then experience, then how close the program's
    weekly frequency is. Short sessions lean toward the 3-day plan, and
    hour-long sessions lean toward plans that meet 4 or more days a week.
    """
    programs = list(Program.objects.filter(is_official=True))
    if not programs:
        return None
    return max(
        programs,
        key=lambda program: _rank(
            program,
            goal=goal,
            experience=experience,
            days_per_week=days_per_week,
            session_length_min=session_length_min,
        ),
    )


def start_program(*, user, program: Program) -> UserProgram:
    """Enroll the user in the program without opening a second active copy."""
    enrollment, _created = UserProgram.objects.get_or_create(
        user=user,
        program=program,
        status=ProgramStatus.ACTIVE,
        defaults={"start_date": timezone.localdate()},
    )
    return enrollment


def _rank(
    program: Program,
    *,
    goal: str,
    experience: str,
    days_per_week: int,
    session_length_min: int,
) -> tuple[int, int, int]:
    score = 0
    if program.goal == goal:
        score += 5
    elif (
        goal in {Goal.FAT_LOSS, Goal.ENDURANCE, Goal.GENERAL}
        and program.goal == Goal.GENERAL
    ):
        score += 2
    if program.level == experience:
        score += 4
    elif (
        experience == ExperienceLevel.ADVANCED
        and program.level == ExperienceLevel.INTERMEDIATE
    ):
        score += 2
    elif (
        experience == ExperienceLevel.BEGINNER
        and program.level != ExperienceLevel.BEGINNER
    ):
        score -= 3
    day_gap = abs(program.days_per_week - days_per_week)
    score += max(0, 4 - day_gap)
    if session_length_min < 40 and program.days_per_week <= 3:
        score += 1
    if session_length_min >= 60 and program.days_per_week >= 4:
        score += 1
    return (score, -day_gap, -program.pk)


@dataclass(frozen=True)
class PlannedExercise:
    """One row to write into a template."""

    exercise_id: int
    target_sets: int = 3
    target_reps: int = 8
    rest_seconds: int = 90
    superset_group: int | None = None
    notes: str = ""


def _require_exercises(rows) -> None:
    """A member's template is never saved without exercises."""

    if not rows:
        raise ValidationError(
            _("A workout template needs at least one exercise."),
            code="empty_template",
        )


def _write_rows(template: WorkoutTemplate, rows: list[PlannedExercise]) -> None:
    TemplateExercise.objects.bulk_create(
        [
            TemplateExercise(
                template=template,
                exercise_id=row.exercise_id,
                position=position,
                target_sets=row.target_sets,
                target_reps=row.target_reps,
                rest_seconds=row.rest_seconds,
                superset_group=row.superset_group,
                notes=row.notes,
            )
            for position, row in enumerate(rows, start=1)
        ]
    )


def create_template(
    *,
    owner,
    name: str,
    rows: list[PlannedExercise],
    description: str = "",
    level: str = ExperienceLevel.BEGINNER,
    goal: str = Goal.GENERAL,
    est_duration_min: int = 45,
) -> WorkoutTemplate:
    """Create one template with its exercises. Refuse an empty one."""

    _require_exercises(rows)
    with transaction.atomic():
        template = WorkoutTemplate.objects.create(
            owner=owner,
            name=name[:160],
            description=description,
            level=level,
            goal=goal,
            est_duration_min=est_duration_min,
        )
        _write_rows(template, rows)
    return template


def replace_template_exercises(
    template: WorkoutTemplate,
    rows: list[PlannedExercise],
    *,
    est_duration_min: int | None = None,
) -> WorkoutTemplate:
    """Make the template's exercises match `rows`, in order. Refuse an empty list."""

    _require_exercises(rows)
    with transaction.atomic():
        template.template_exercises.all().delete()
        _write_rows(template, rows)
        if est_duration_min is not None:
            template.est_duration_min = est_duration_min
            template.save(update_fields=["est_duration_min"])
    return template


def remove_template_exercise(row: TemplateExercise) -> None:
    """Delete one row, but never the last row of a member's template."""

    template = row.template
    if template.owner_id is not None:
        remaining = template.template_exercises.exclude(pk=row.pk).exists()
        _require_exercises([True] if remaining else [])
    row.delete()
    set_exercise_order(
        template,
        list(template.template_exercises.values_list("pk", flat=True)),
    )


def clone_template(
    *,
    template: WorkoutTemplate,
    user,
    name: str | None = None,
) -> WorkoutTemplate:
    """Copy a template and its exercises into the member's library."""

    with transaction.atomic():
        copy = WorkoutTemplate.objects.create(
            owner=user,
            name=(name or template.name)[:160],
            description=template.description,
            level=template.level,
            goal=template.goal,
            est_duration_min=template.est_duration_min,
            is_public=False,
        )
        TemplateExercise.objects.bulk_create(
            [
                TemplateExercise(
                    template=copy,
                    exercise_id=row.exercise_id,
                    position=row.position,
                    target_sets=row.target_sets,
                    target_reps=row.target_reps,
                    rest_seconds=row.rest_seconds,
                    superset_group=row.superset_group,
                    notes=row.notes,
                )
                for row in template.template_exercises.all()
            ]
        )
    return copy


def copied_name(name: str) -> str:
    """Return a name that marks a duplicate and still fits the column."""

    suffix = " copy"
    return f"{name[: 160 - len(suffix)].rstrip()}{suffix}"


def set_exercise_order(template: WorkoutTemplate, ordered_ids: list[int]) -> bool:
    """Rewrite positions to match `ordered_ids`.

    Leave the rows unchanged when the ids are not the template's rows.
    """

    current = list(template.template_exercises.values_list("pk", flat=True))
    if len(ordered_ids) != len(set(ordered_ids)) or set(ordered_ids) != set(current):
        return False
    if not ordered_ids:
        return True
    highest = (
        template.template_exercises.aggregate(highest=Max("position"))["highest"] or 0
    )
    with transaction.atomic():
        for offset, pk in enumerate(ordered_ids, start=1):
            TemplateExercise.objects.filter(pk=pk, template=template).update(
                position=highest + offset
            )
        for position, pk in enumerate(ordered_ids, start=1):
            TemplateExercise.objects.filter(pk=pk, template=template).update(
                position=position
            )
    return True


@dataclass(frozen=True)
class TodayWorkout:
    """The session scheduled for one calendar day."""

    enrollment: UserProgram
    week_number: int
    day_number: int
    template: WorkoutTemplate | None

    @property
    def is_rest(self) -> bool:
        return self.template is None


def get_todays_workout(user, *, on: date | None = None) -> TodayWorkout | None:
    """Return today's template, or a rest day, for the member's latest active program.

    Program weeks are Monday through Sunday, matching the seeded schedules.
    Week 1 is the calendar week that contains `start_date`. Days before
    `start_date`, and days after the last week, are not part of the program.
    """

    today = on or timezone.localdate()
    enrollment = (
        UserProgram.objects.filter(user=user, status=ProgramStatus.ACTIVE)
        .select_related("program")
        .order_by("-start_date", "-pk")
        .first()
    )
    if enrollment is None or today < enrollment.start_date:
        return None
    start_monday = enrollment.start_date - timedelta(
        days=enrollment.start_date.weekday()
    )
    today_monday = today - timedelta(days=today.weekday())
    week_number = ((today_monday - start_monday).days // 7) + 1
    if week_number < 1 or week_number > enrollment.program.weeks:
        return None
    day_number = today.weekday() + 1
    day = (
        ProgramDay.objects.filter(
            program=enrollment.program,
            week_number=week_number,
            day_number=day_number,
        )
        .select_related("template")
        .first()
    )
    template = day.template if day is not None else None
    return TodayWorkout(
        enrollment=enrollment,
        week_number=week_number,
        day_number=day_number,
        template=template,
    )
