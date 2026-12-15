"""Export and erase one member's training data."""

from __future__ import annotations

from django.db import transaction
from django.db.models.deletion import ProtectedError

from exercises.models import Exercise
from tracking.models import ProgressPhoto, WorkoutSession
from workouts.models import WorkoutTemplate


def export_member_data(user) -> dict:
    """Workouts and body measurements belonging to this member."""

    workouts = []
    sessions = user.workout_sessions.prefetch_related("sets__exercise").order_by(
        "started_at", "pk"
    )
    for session in sessions:
        workouts.append(
            {
                "name": session.name,
                "started_at": session.started_at,
                "ended_at": session.ended_at,
                "notes": session.notes,
                "sets": [
                    {
                        "exercise": row.exercise.name,
                        "set_number": row.set_number,
                        "reps": row.reps,
                        "weight_kg": row.weight_kg,
                    }
                    for row in session.sets.all()
                ],
            }
        )
    measurements = [
        {
            "date": row.date,
            "weight_kg": row.weight_kg,
            "body_fat_pct": row.body_fat_pct,
            "chest_cm": row.chest_cm,
            "waist_cm": row.waist_cm,
            "hips_cm": row.hips_cm,
            "arm_cm": row.arm_cm,
            "thigh_cm": row.thigh_cm,
        }
        for row in user.body_metrics.order_by("date", "pk")
    ]
    return {"workouts": workouts, "measurements": measurements}


def _delete_file(field) -> None:
    if field:
        field.delete(save=False)


@transaction.atomic
def delete_member_account(user) -> None:
    """Remove the user and the personal data listed on the delete page."""

    for photo in list(ProgressPhoto.objects.filter(user=user)):
        _delete_file(photo.image)
        photo.delete()

    profile = getattr(user, "profile", None)
    if profile is not None:
        _delete_file(profile.avatar)

    WorkoutSession.objects.filter(user=user).delete()
    WorkoutTemplate.objects.filter(owner=user).delete()

    custom = Exercise.objects.filter(created_by=user, is_custom=True)
    for exercise in list(custom):
        for field_name in ("image", "cover", "video_file", "thumbnail"):
            _delete_file(getattr(exercise, field_name))
        try:
            exercise.delete()
        except ProtectedError:
            # Another member still references this exercise. Leave their rows.
            continue

    user.delete()
