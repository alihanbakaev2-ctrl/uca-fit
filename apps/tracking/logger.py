"""Start a session, log sets, and finish or discard it."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from core.choices import ExperienceLevel, Goal
from exercises.models import Exercise
from gym.loading import gym_catalog, profile_for, resolve_load
from workouts.models import WorkoutTemplate
from workouts.services import (
    PlannedExercise,
    create_template,
    replace_template_exercises,
)

from .models import SessionSet, WorkoutSession
from .services import sync_after_set_change

_WEIGHT = Decimal("0.01")

# An open session with nothing logged after this long was abandoned.
ABANDONED_AFTER = timedelta(hours=12)


def open_session(user) -> WorkoutSession | None:
    """Return the in-progress session only. Finished workouts are never resumed."""

    return (
        WorkoutSession.objects.filter(user=user, ended_at__isnull=True)
        .select_related("template")
        .order_by("-started_at", "-pk")
        .first()
    )


def clear_abandoned_session(user) -> bool:
    """Delete an old open session that never had a set completed.

    Planned sets are created up front, so a workout started by mistake and
    never touched would otherwise block every new start indefinitely.
    """

    current = open_session(user)
    if current is None:
        return False
    if timezone.now() - current.started_at < ABANDONED_AFTER:
        return False
    if current.sets.filter(completed_at__isnull=False).exists():
        return False
    current.delete()
    return True


def start_session(
    user,
    *,
    template: WorkoutTemplate | None = None,
    repeat: bool = False,
    name: str = "",
):
    """Return `(session, created)`. An open session is reused.

    Starting never creates a WorkoutTemplate: a session from a template links
    to it, and a quick workout has no template.
    """

    clear_abandoned_session(user)
    current = open_session(user)
    if current is not None:
        return current, False
    if repeat:
        session = _start_repeat(user)
    elif template is not None:
        session = _start_from_template(user, template)
    else:
        session = WorkoutSession.objects.create(
            user=user, name=(name.strip() or _("Workout"))[:160]
        )
    return session, True


def session_plan(session: WorkoutSession) -> dict:
    """JSON-ready logger state for one session."""

    rows = list(
        session.sets.select_related("exercise")
        .prefetch_related("exercise__equipment")
        .order_by("set_number", "id")
    )
    catalog = None
    by_exercise: dict[int, list[SessionSet]] = {}
    for row in rows:
        by_exercise.setdefault(row.exercise_id, []).append(row)
    order = [
        int(item) for item in (session.exercise_order or []) if int(item) in by_exercise
    ]
    for exercise_id in by_exercise:
        if exercise_id not in order:
            order.append(exercise_id)
    exercises = []
    for exercise_id in order:
        group = by_exercise[exercise_id]
        exercise = group[0].exercise
        previous_map = _previous_map(session, exercise_id)
        latest = previous_map[max(previous_map)] if previous_map else None
        rest = _rest_seconds(session, exercise_id)
        sets = []
        for row in group:
            payload = _set_payload(row)
            payload["previous"] = previous_map.get(row.set_number) or latest
            sets.append(payload)
        if catalog is None:
            catalog = gym_catalog()
        exercises.append(
            {
                "id": exercise_id,
                "name": exercise.name,
                "muscle": exercise.get_primary_muscle_display(),
                "rest_seconds": rest,
                "loading": profile_for(exercise, catalog),
                "previous": latest,
                "sets": sets,
            }
        )
    return {
        "session": {
            "id": session.pk,
            "name": session.name,
            "started_at": session.started_at.isoformat(),
            "template_id": session.template_id,
        },
        "exercises": exercises,
    }


def upsert_set(
    session: WorkoutSession, exercise: Exercise, payload: dict
) -> SessionSet:
    try:
        set_number = int(payload.get("set_number") or 1)
        int(payload.get("reps") or 0)
    except (TypeError, ValueError) as exc:
        raise ValueError("reps") from exc
    if set_number < 1 or set_number > 50:
        raise ValueError("set")
    loaded = resolve_load(exercise, payload)
    rpe = _rpe(payload.get("rpe"))
    warmup = _flag(payload.get("warmup"))
    done = _flag(payload.get("done", "1"))
    completed_at = timezone.now() if done else None
    fields = {
        "weight_kg": loaded.weight,
        "reps": loaded.reps,
        "rpe": rpe,
        "is_warmup": warmup,
        "completed_at": completed_at,
        "bar_weight_kg": loaded.bar_weight_kg,
        "plates": loaded.plates,
        "load_kind": loaded.load_kind,
        "load_notice": loaded.load_notice,
        "duration_seconds": loaded.duration_seconds,
        "distance_km": loaded.distance_km,
        "incline": loaded.incline,
    }
    set_id = payload.get("id") or payload.get("set_id")
    if set_id:
        row = SessionSet.objects.get(pk=int(set_id), session=session)
        row.exercise = exercise
        row.set_number = set_number
        for name, value in fields.items():
            setattr(row, name, value)
        row.save()
    else:
        row, _created = SessionSet.objects.get_or_create(
            session=session,
            exercise=exercise,
            set_number=set_number,
            defaults=fields,
        )
        if not _created:
            for name, value in fields.items():
                setattr(row, name, value)
            row.save()
    _remember_exercise(session, exercise.pk)
    row.refresh_from_db()
    return row


def add_exercise(session: WorkoutSession, exercise: Exercise) -> SessionSet:
    _remember_exercise(session, exercise.pk)
    existing = (
        SessionSet.objects.filter(session=session, exercise=exercise)
        .order_by("-set_number")
        .first()
    )
    if existing is not None:
        return existing
    return _empty_set(session, exercise.pk)


def add_set(session: WorkoutSession, exercise_id: int) -> SessionSet:
    latest = (
        SessionSet.objects.filter(session=session, exercise_id=exercise_id)
        .order_by("-set_number")
        .first()
    )
    number = (latest.set_number if latest else 0) + 1
    return SessionSet.objects.create(
        session=session,
        exercise_id=exercise_id,
        set_number=number,
        reps=latest.reps if latest else 8,
        weight_kg=latest.weight_kg if latest else Decimal("0"),
        bar_weight_kg=latest.bar_weight_kg if latest else None,
        plates=list(latest.plates) if latest else [],
        load_kind=latest.load_kind if latest else "",
        rpe=latest.rpe if latest else None,
        is_warmup=False,
        completed_at=None,
    )


def remove_set(row: SessionSet, *, force: bool = False) -> None:
    if not force:
        if row.completed_at is not None:
            raise ValueError("completed")
        siblings = SessionSet.objects.filter(
            session_id=row.session_id,
            exercise_id=row.exercise_id,
        ).count()
        if siblings <= 1:
            raise ValueError("last")
    session_id = row.session_id
    exercise_id = row.exercise_id
    row.delete()
    remaining = list(
        SessionSet.objects.filter(
            session_id=session_id, exercise_id=exercise_id
        ).order_by("set_number", "id")
    )
    with transaction.atomic():
        for item in remaining:
            SessionSet.objects.filter(pk=item.pk).update(
                set_number=item.set_number + 1000
            )
        for position, item in enumerate(remaining, start=1):
            SessionSet.objects.filter(pk=item.pk).update(set_number=position)


def replace_exercise(session: WorkoutSession, source_id: int, target: Exercise) -> None:
    rows = list(
        SessionSet.objects.filter(session=session, exercise_id=source_id).order_by(
            "set_number", "id"
        )
    )
    if not rows or source_id == target.pk:
        return
    taken = set(
        SessionSet.objects.filter(session=session, exercise=target).values_list(
            "set_number", flat=True
        )
    )
    next_number = (max(taken) if taken else 0) + 1
    with transaction.atomic():
        for offset, row in enumerate(rows, start=1):
            SessionSet.objects.filter(pk=row.pk).update(set_number=1000 + offset)
        for offset, row in enumerate(rows):
            SessionSet.objects.filter(pk=row.pk).update(
                exercise_id=target.pk,
                set_number=next_number + offset,
            )
    order = []
    for item in session.exercise_order or []:
        item = int(item)
        if item == source_id:
            item = target.pk
        if item not in order:
            order.append(item)
    if target.pk not in order:
        order.append(target.pk)
    session.exercise_order = order
    session.save(update_fields=["exercise_order"])
    sync_after_set_change(session_id=session.pk, exercise_id=target.pk)
    sync_after_set_change(session_id=session.pk, exercise_id=source_id)


def save_order(session: WorkoutSession, exercise_ids: list[int]) -> None:
    current = set(session.sets.values_list("exercise_id", flat=True))
    ordered = [item for item in exercise_ids if item in current]
    for item in current:
        if item not in ordered:
            ordered.append(item)
    session.exercise_order = ordered
    session.save(update_fields=["exercise_order"])


def finish_session(
    session: WorkoutSession,
    *,
    notes: str = "",
    save_template: bool = False,
) -> WorkoutTemplate | None:
    """Close the session and keep its template in step with what was done.

    - Nothing logged: no template is created or changed.
    - Started from the member's own template: that template is updated to
      match the session. No second template is created.
    - No template (or someone else's) and "save as template": one new template.

    Returns the saved template when the member asked to save one, else None.
    """

    with transaction.atomic():
        session.notes = notes
        session.ended_at = timezone.now()
        session.save(update_fields=["notes", "ended_at"])
        rows = _done_rows(session)
        if not rows:
            return None
        template = session.template if session.template_id else None
        if template is not None and template.owner_id == session.user_id:
            replace_template_exercises(
                template, rows, est_duration_min=_session_minutes(session)
            )
            return template if save_template else None
        if not save_template:
            return None
        return _template_from_session(session, rows)


def summary(session: WorkoutSession) -> dict:
    session.refresh_from_db()
    completed = list(
        session.sets.filter(completed_at__isnull=False).select_related("exercise")
    )
    working = [row for row in completed if not row.is_warmup]
    muscles = []
    for row in working:
        label = row.exercise.get_primary_muscle_display()
        if label not in muscles:
            muscles.append(label)
    prs = [row for row in completed if row.is_pr]
    duration = session.duration
    if duration is None and session.started_at is not None:
        duration = timezone.now() - session.started_at
    return {
        "duration": duration,
        "duration_label": format_duration(duration),
        "volume": session.total_volume_kg,
        "sets": len(working),
        "prs": prs,
        "muscles": muscles,
    }


def format_duration(duration) -> str:
    if duration is None:
        return "0:00"
    total = max(0, int(duration.total_seconds()))
    hours, remainder = divmod(total, 3600)
    minutes, seconds = divmod(remainder, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{seconds:02d}"
    return f"{minutes}:{seconds:02d}"


def _start_from_template(user, template: WorkoutTemplate) -> WorkoutSession:
    rows = list(template.template_exercises.order_by("position"))
    session = WorkoutSession.objects.create(
        user=user,
        template=template,
        name=template.name,
        exercise_order=[row.exercise_id for row in rows],
    )
    planned = [
        _planned_empty_set(session, row.exercise_id, fallback_reps=row.target_reps)
        for row in rows
    ]
    SessionSet.objects.bulk_create(planned)
    return session


def _start_repeat(user) -> WorkoutSession:
    previous = (
        WorkoutSession.objects.filter(user=user, ended_at__isnull=False)
        .order_by("-started_at", "-pk")
        .first()
    )
    if previous is None:
        return WorkoutSession.objects.create(user=user, name=_("Workout"))
    order: list[int] = []
    for exercise_id in previous.sets.order_by("id").values_list(
        "exercise_id", flat=True
    ):
        if exercise_id not in order:
            order.append(exercise_id)
    session = WorkoutSession.objects.create(
        user=user,
        template=previous.template,
        name=previous.name,
        exercise_order=order,
    )
    copies = [
        _planned_empty_set(
            session,
            exercise_id,
            fallback_reps=_template_target_reps(session, exercise_id),
        )
        for exercise_id in order
    ]
    SessionSet.objects.bulk_create(copies)
    return session


def _empty_set(session: WorkoutSession, exercise_id: int) -> SessionSet:
    planned = _planned_empty_set(
        session,
        exercise_id,
        fallback_reps=_template_target_reps(session, exercise_id),
    )
    return SessionSet.objects.create(
        session=planned.session,
        exercise_id=planned.exercise_id,
        set_number=planned.set_number,
        reps=planned.reps,
        weight_kg=planned.weight_kg,
        completed_at=None,
    )


def _planned_empty_set(
    session: WorkoutSession,
    exercise_id: int,
    *,
    fallback_reps: int,
) -> SessionSet:
    previous = _previous(session, exercise_id)
    if previous is not None:
        weight = Decimal(previous["weight"])
        reps = previous["reps"]
    else:
        weight = Decimal("0")
        reps = fallback_reps
    return SessionSet(
        session=session,
        exercise_id=exercise_id,
        set_number=1,
        reps=reps,
        weight_kg=weight,
        completed_at=None,
    )


def _template_target_reps(session: WorkoutSession, exercise_id: int) -> int:
    if session.template_id:
        row = (
            session.template.template_exercises.filter(exercise_id=exercise_id)
            .values_list("target_reps", flat=True)
            .first()
        )
        if row is not None:
            return int(row)
    return 8


def _session_minutes(session: WorkoutSession) -> int:
    if session.duration is None:
        return 45
    return min(240, max(5, int(session.duration.total_seconds() // 60) or 5))


def _done_rows(session: WorkoutSession) -> list[PlannedExercise]:
    """Exercises with at least one completed set, in logger order."""

    completed = list(
        session.sets.filter(completed_at__isnull=False).order_by("set_number", "id")
    )
    by_exercise: dict[int, list[SessionSet]] = {}
    for row in completed:
        by_exercise.setdefault(row.exercise_id, []).append(row)
    order = [
        int(item) for item in (session.exercise_order or []) if int(item) in by_exercise
    ]
    for exercise_id in by_exercise:
        if exercise_id not in order:
            order.append(exercise_id)
    planned = {}
    if session.template_id:
        planned = {
            row.exercise_id: row for row in session.template.template_exercises.all()
        }
    rows = []
    for exercise_id in dict.fromkeys(order):
        done = by_exercise[exercise_id]
        working = [row for row in done if not row.is_warmup] or done
        previous = planned.get(exercise_id)
        rows.append(
            PlannedExercise(
                exercise_id=exercise_id,
                target_sets=min(20, max(1, len(working))),
                target_reps=min(500, max(1, working[-1].reps)),
                rest_seconds=previous.rest_seconds if previous else 90,
                superset_group=previous.superset_group if previous else None,
                notes=previous.notes if previous else "",
            )
        )
    return rows


def _template_from_session(
    session: WorkoutSession, rows: list[PlannedExercise] | None = None
) -> WorkoutTemplate | None:
    """Create one template from the done exercises. None if nothing was done."""

    if rows is None:
        rows = _done_rows(session)
    if not rows:
        return None
    source = session.template if session.template_id else None
    return create_template(
        owner=session.user,
        name=session.name,
        rows=rows,
        description=session.notes,
        est_duration_min=_session_minutes(session),
        level=source.level if source else ExperienceLevel.BEGINNER,
        goal=source.goal if source else Goal.GENERAL,
    )


def _remember_exercise(session: WorkoutSession, exercise_id: int) -> None:
    order = [int(item) for item in (session.exercise_order or [])]
    if exercise_id not in order:
        order.append(exercise_id)
        session.exercise_order = order
        session.save(update_fields=["exercise_order"])


def _previous_map(session: WorkoutSession, exercise_id: int) -> dict[int, dict]:
    last = (
        SessionSet.objects.filter(
            session__user_id=session.user_id,
            exercise_id=exercise_id,
            is_warmup=False,
            completed_at__isnull=False,
        )
        .exclude(session_id=session.pk)
        .order_by("-completed_at", "-id")
        .first()
    )
    if last is None:
        return {}
    rows = SessionSet.objects.filter(
        session_id=last.session_id,
        exercise_id=exercise_id,
        is_warmup=False,
        completed_at__isnull=False,
    )
    return {
        row.set_number: {"weight": _number(row.weight_kg), "reps": row.reps}
        for row in rows
    }


def _previous(session: WorkoutSession, exercise_id: int) -> dict | None:
    row = (
        SessionSet.objects.filter(
            session__user_id=session.user_id,
            exercise_id=exercise_id,
            is_warmup=False,
            completed_at__isnull=False,
        )
        .exclude(session_id=session.pk)
        .order_by("-completed_at", "-id")
        .first()
    )
    if row is None:
        return None
    return {"weight": _number(row.weight_kg), "reps": row.reps}


def _rest_seconds(session: WorkoutSession, exercise_id: int) -> int:
    if session.template_id:
        row = (
            session.template.template_exercises.filter(exercise_id=exercise_id)
            .values_list("rest_seconds", flat=True)
            .first()
        )
        if row is not None:
            return int(row)
    return 90


def _set_payload(row: SessionSet) -> dict:
    untouched = row.completed_at is None and row.weight_kg == 0
    return {
        "id": row.pk,
        "set_number": row.set_number,
        "weight": "" if untouched else _number(row.weight_kg),
        "reps": row.reps,
        "rpe": "" if row.rpe is None else _number(row.rpe),
        "warmup": row.is_warmup,
        "done": row.completed_at is not None,
        "is_pr": row.is_pr,
        "bar": "" if row.bar_weight_kg is None else _number(row.bar_weight_kg),
        "plates": row.plates or [],
        "notice": row.load_notice,
        "load_kind": row.load_kind,
        "duration": (
            ""
            if row.duration_seconds is None
            else _number(Decimal(row.duration_seconds) / Decimal(60))
        ),
        "distance": "" if row.distance_km is None else _number(row.distance_km),
        "incline": "" if row.incline is None else _number(row.incline),
        "plate_label": _plate_label(row.plates),
    }


def _plate_label(plates) -> str:
    if not plates:
        return ""
    parts = [f"{item['weight']} kg × {item['count']}" for item in plates]
    return _("per side: %(plates)s") % {"plates": ", ".join(parts)}


def _number(value: Decimal) -> str:
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text


def _decimal(value, *, default: Decimal) -> Decimal:
    if value is None or str(value).strip() == "":
        return default
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError("weight") from exc
    return parsed.quantize(_WEIGHT)


def _rpe(value) -> Decimal | None:
    if value is None or str(value).strip() == "":
        return None
    parsed = _decimal(value, default=Decimal("0"))
    if parsed < 1 or parsed > 10:
        raise ValueError("rpe")
    return parsed


def _flag(value) -> bool:
    return str(value).lower() in {"1", "true", "on", "yes"}
