"""Templates, programs, and a member's enrollment."""

from __future__ import annotations

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from core.choices import ExperienceLevel, Goal
from exercises.models import Exercise


class WorkoutTemplate(models.Model):
    """A reusable session. No owner means the template is official."""

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="workout_templates",
        verbose_name=_("owner"),
        help_text=_("Leave empty for an official template."),
    )
    name = models.CharField(_("name"), max_length=160)
    description = models.TextField(_("description"), blank=True)
    level = models.CharField(
        _("level"),
        max_length=16,
        choices=ExperienceLevel.choices,
        default=ExperienceLevel.BEGINNER,
        db_index=True,
    )
    goal = models.CharField(
        _("goal"),
        max_length=16,
        choices=Goal.choices,
        default=Goal.GENERAL,
        db_index=True,
    )
    est_duration_min = models.PositiveSmallIntegerField(
        _("estimated duration (minutes)"),
        default=45,
        validators=[MinValueValidator(5), MaxValueValidator(240)],
    )
    is_public = models.BooleanField(_("public"), default=False, db_index=True)

    class Meta:
        verbose_name = _("workout template")
        verbose_name_plural = _("workout templates")
        ordering = ["name"]
        indexes = [
            models.Index(fields=["goal", "level"], name="template_goal_level_idx"),
            models.Index(
                fields=["is_public", "owner"],
                name="template_public_owner_idx",
            ),
        ]

    def __str__(self) -> str:
        return self.name


class TemplateExercise(models.Model):
    template = models.ForeignKey(
        WorkoutTemplate,
        on_delete=models.CASCADE,
        related_name="template_exercises",
        verbose_name=_("template"),
    )
    exercise = models.ForeignKey(
        Exercise,
        on_delete=models.PROTECT,
        related_name="template_rows",
        verbose_name=_("exercise"),
    )
    position = models.PositiveSmallIntegerField(
        _("position"),
        validators=[MinValueValidator(1)],
    )
    target_sets = models.PositiveSmallIntegerField(
        _("target sets"),
        default=3,
        validators=[MinValueValidator(1), MaxValueValidator(20)],
    )
    target_reps = models.PositiveSmallIntegerField(
        _("target reps"),
        default=8,
        validators=[MinValueValidator(1), MaxValueValidator(500)],
    )
    rest_seconds = models.PositiveSmallIntegerField(
        _("rest (seconds)"),
        default=90,
        validators=[MaxValueValidator(600)],
    )
    superset_group = models.PositiveSmallIntegerField(
        _("superset group"),
        null=True,
        blank=True,
        help_text=_("Rows with the same number are a superset."),
    )
    notes = models.TextField(_("notes"), blank=True)

    class Meta:
        verbose_name = _("template exercise")
        verbose_name_plural = _("template exercises")
        ordering = ["position"]
        constraints = [
            models.UniqueConstraint(
                fields=["template", "position"],
                name="unique_template_position",
            )
        ]

    def __str__(self) -> str:
        return f"{self.template} · {self.position}. {self.exercise}"


class Program(models.Model):
    name = models.CharField(_("name"), max_length=160)
    description = models.TextField(_("description"), blank=True)
    weeks = models.PositiveSmallIntegerField(
        _("weeks"),
        default=4,
        validators=[MinValueValidator(1), MaxValueValidator(52)],
    )
    days_per_week = models.PositiveSmallIntegerField(
        _("days per week"),
        default=3,
        validators=[MinValueValidator(1), MaxValueValidator(7)],
    )
    level = models.CharField(
        _("level"),
        max_length=16,
        choices=ExperienceLevel.choices,
        default=ExperienceLevel.BEGINNER,
        db_index=True,
    )
    goal = models.CharField(
        _("goal"),
        max_length=16,
        choices=Goal.choices,
        default=Goal.GENERAL,
        db_index=True,
    )
    is_official = models.BooleanField(_("official"), default=False, db_index=True)

    class Meta:
        verbose_name = _("program")
        verbose_name_plural = _("programs")
        ordering = ["name"]
        indexes = [
            models.Index(
                fields=["is_official", "goal", "level"],
                name="program_official_goal_idx",
            )
        ]

    def __str__(self) -> str:
        return self.name


class ProgramDay(models.Model):
    program = models.ForeignKey(
        Program,
        on_delete=models.CASCADE,
        related_name="days",
        verbose_name=_("program"),
    )
    week_number = models.PositiveSmallIntegerField(
        _("week"),
        validators=[MinValueValidator(1)],
    )
    day_number = models.PositiveSmallIntegerField(
        _("day"),
        validators=[MinValueValidator(1), MaxValueValidator(7)],
    )
    template = models.ForeignKey(
        WorkoutTemplate,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="program_days",
        verbose_name=_("template"),
        help_text=_("Leave empty for a rest day."),
    )

    class Meta:
        verbose_name = _("program day")
        verbose_name_plural = _("program days")
        ordering = ["week_number", "day_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["program", "week_number", "day_number"],
                name="unique_program_day",
            )
        ]

    def __str__(self) -> str:
        label = self.template.name if self.template_id else _("Rest")
        return f"{self.program} · W{self.week_number}D{self.day_number} · {label}"


class ProgramStatus(models.TextChoices):
    ACTIVE = "active", _("Active")
    PAUSED = "paused", _("Paused")
    COMPLETED = "completed", _("Completed")


class UserProgram(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="program_enrollments",
        verbose_name=_("user"),
    )
    program = models.ForeignKey(
        Program,
        on_delete=models.PROTECT,
        related_name="enrollments",
        verbose_name=_("program"),
    )
    start_date = models.DateField(_("start date"), default=timezone.localdate)
    status = models.CharField(
        _("status"),
        max_length=16,
        choices=ProgramStatus.choices,
        default=ProgramStatus.ACTIVE,
        db_index=True,
    )

    class Meta:
        verbose_name = _("user program")
        verbose_name_plural = _("user programs")
        indexes = [
            models.Index(fields=["user", "status"], name="userprogram_user_status_idx")
        ]

    def __str__(self) -> str:
        return f"{self.user} · {self.program}"
