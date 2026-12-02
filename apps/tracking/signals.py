"""Keep personal records and session volume in step with logged sets."""

from __future__ import annotations

from django.db.models.signals import post_delete, post_save, pre_save
from django.dispatch import receiver

from .models import SessionSet, WorkoutSession
from .services import sync_after_set_change


@receiver(pre_save, sender=SessionSet)
def remember_previous_set(
    sender, instance: SessionSet, raw: bool = False, **kwargs
) -> None:
    instance._previous_exercise_id = None
    instance._previous_session_id = None
    if raw or not instance.pk:
        return
    previous = (
        SessionSet.objects.filter(pk=instance.pk)
        .values("exercise_id", "session_id")
        .first()
    )
    if previous is None:
        return
    instance._previous_exercise_id = previous["exercise_id"]
    instance._previous_session_id = previous["session_id"]


@receiver(post_save, sender=SessionSet)
def records_after_save(
    sender, instance: SessionSet, raw: bool = False, **kwargs
) -> None:
    if raw:
        return
    sync_after_set_change(
        session_id=instance.session_id,
        exercise_id=instance.exercise_id,
        previous_session_id=getattr(instance, "_previous_session_id", None),
        previous_exercise_id=getattr(instance, "_previous_exercise_id", None),
    )


@receiver(post_delete, sender=SessionSet)
def records_after_delete(sender, instance: SessionSet, **kwargs) -> None:
    sync_after_set_change(
        session_id=instance.session_id,
        exercise_id=instance.exercise_id,
    )


@receiver(pre_save, sender=WorkoutSession)
def remember_open_session(
    sender, instance: WorkoutSession, raw: bool = False, **kwargs
) -> None:
    instance._was_open = True
    if raw or not instance.pk:
        return
    previous = (
        WorkoutSession.objects.filter(pk=instance.pk)
        .values_list("ended_at", flat=True)
        .first()
    )
    instance._was_open = previous is None


@receiver(post_save, sender=WorkoutSession)
def achievements_after_finish(
    sender, instance: WorkoutSession, raw: bool = False, **kwargs
) -> None:
    if raw or instance.ended_at is None or not getattr(instance, "_was_open", False):
        return
    from achievements.services import check_achievements, refresh_challenge_progress

    check_achievements(instance.user)
    refresh_challenge_progress(instance.user)
