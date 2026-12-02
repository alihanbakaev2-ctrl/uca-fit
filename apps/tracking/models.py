"""Logged sessions, body metrics, and private progress photos."""

from __future__ import annotations

from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from core.storage import PrivateMediaStorage
from exercises.models import Exercise
from workouts.models import WorkoutTemplate

_ONE_RM_QUANTUM = Decimal("0.01")


class WorkoutSession(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="workout_sessions",
        verbose_name=_("user"),
    )
    template = models.ForeignKey(
        WorkoutTemplate,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="sessions",
        verbose_name=_("template"),
    )
    name = models.CharField(_("name"), max_length=160)
    started_at = models.DateTimeField(_("started at"), default=timezone.now)
    ended_at = models.DateTimeField(_("ended at"), null=True, blank=True)
    notes = models.TextField(_("notes"), blank=True)
    exercise_order = models.JSONField(_("exercise order"), default=list, blank=True)
    total_volume_kg = models.DecimalField(
        _("total volume (kg)"),
        max_digits=12,
        decimal_places=2,
        default=Decimal("0"),
        editable=False,
    )

    class Meta:
        verbose_name = _("workout session")
        verbose_name_plural = _("workout sessions")
        ordering = ["-started_at"]
        indexes = [
            models.Index(fields=["user", "started_at"], name="session_user_started_idx")
        ]

    def __str__(self) -> str:
        return f"{self.name} · {self.user}"

    @property
    def duration(self) -> timedelta | None:
        if self.started_at is None or self.ended_at is None:
            return None
        return self.ended_at - self.started_at


class SessionSet(models.Model):
    session = models.ForeignKey(
        WorkoutSession,
        on_delete=models.CASCADE,
        related_name="sets",
        verbose_name=_("session"),
    )
    exercise = models.ForeignKey(
        Exercise,
        on_delete=models.PROTECT,
        related_name="session_sets",
        verbose_name=_("exercise"),
    )
    set_number = models.PositiveSmallIntegerField(
        _("set number"),
        validators=[MinValueValidator(1)],
    )
    reps = models.PositiveSmallIntegerField(_("reps"))
    weight_kg = models.DecimalField(_("weight (kg)"), max_digits=6, decimal_places=2)
    bar_weight_kg = models.DecimalField(
        _("bar weight (kg)"),
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
    )
    plates = models.JSONField(_("plates per side"), default=list, blank=True)
    load_kind = models.CharField(_("load"), max_length=20, blank=True)
    load_notice = models.CharField(_("load note"), max_length=240, blank=True)
    duration_seconds = models.PositiveIntegerField(
        _("duration (seconds)"),
        null=True,
        blank=True,
    )
    distance_km = models.DecimalField(
        _("distance (km)"),
        max_digits=6,
        decimal_places=2,
        null=True,
        blank=True,
    )
    incline = models.DecimalField(
        _("incline or level"),
        max_digits=4,
        decimal_places=1,
        null=True,
        blank=True,
    )
    rpe = models.DecimalField(
        _("RPE"),
        max_digits=3,
        decimal_places=1,
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(10)],
    )
    is_warmup = models.BooleanField(_("warmup"), default=False)
    is_pr = models.BooleanField(_("personal record"), default=False, editable=False)
    completed_at = models.DateTimeField(_("completed at"), null=True, blank=True)

    class Meta:
        verbose_name = _("session set")
        verbose_name_plural = _("session sets")
        ordering = ["set_number", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["session", "exercise", "set_number"],
                name="unique_session_exercise_set",
            )
        ]
        indexes = [
            models.Index(
                fields=["exercise", "session"],
                name="set_exercise_session_idx",
            )
        ]

    def __str__(self) -> str:
        return f"{self.exercise} · set {self.set_number}"

    @property
    def estimated_1rm(self) -> Decimal | None:
        """Epley estimate: weight × (1 + reps / 30). Cardio has no 1RM."""
        if self.exercise_id:
            exercise = self.exercise
            if exercise.equipment_type == "cardio" or exercise.category == "cardio":
                return None
        if self.weight_kg is None or not self.reps:
            return None
        estimate = self.weight_kg * (Decimal(1) + (Decimal(self.reps) / Decimal(30)))
        return estimate.quantize(_ONE_RM_QUANTUM, rounding=ROUND_HALF_UP)


class BodyMetric(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="body_metrics",
        verbose_name=_("user"),
    )
    date = models.DateField(_("date"), default=timezone.localdate)
    weight_kg = models.DecimalField(
        _("weight (kg)"),
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
    )
    body_fat_pct = models.DecimalField(
        _("body fat (%)"),
        max_digits=4,
        decimal_places=1,
        null=True,
        blank=True,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
    )
    chest_cm = models.DecimalField(
        _("chest (cm)"), max_digits=5, decimal_places=1, null=True, blank=True
    )
    waist_cm = models.DecimalField(
        _("waist (cm)"), max_digits=5, decimal_places=1, null=True, blank=True
    )
    hips_cm = models.DecimalField(
        _("hips (cm)"), max_digits=5, decimal_places=1, null=True, blank=True
    )
    arm_cm = models.DecimalField(
        _("arm (cm)"), max_digits=5, decimal_places=1, null=True, blank=True
    )
    thigh_cm = models.DecimalField(
        _("thigh (cm)"), max_digits=5, decimal_places=1, null=True, blank=True
    )

    class Meta:
        verbose_name = _("body metric")
        verbose_name_plural = _("body metrics")
        ordering = ["-date"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "date"],
                name="unique_body_metric_per_day",
            )
        ]

    def __str__(self) -> str:
        return f"{self.user} · {self.date}"


class ProgressPhoto(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="progress_photos",
        verbose_name=_("user"),
    )
    date = models.DateField(_("date"), default=timezone.localdate)
    image = models.ImageField(
        _("photo"),
        upload_to="progress_photos/%Y/%m/",
        storage=PrivateMediaStorage,
    )

    class Meta:
        verbose_name = _("progress photo")
        verbose_name_plural = _("progress photos")
        ordering = ["-date"]
        indexes = [
            models.Index(fields=["user", "date"], name="progressphoto_user_date_idx")
        ]

    def __str__(self) -> str:
        return f"{self.user} · {self.date}"
