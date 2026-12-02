"""Badges and time-boxed challenges."""

from __future__ import annotations

from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class Achievement(models.Model):
    key = models.SlugField(_("key"), max_length=64, unique=True)
    name = models.CharField(_("name"), max_length=120)
    description = models.TextField(_("description"), blank=True)
    icon = models.CharField(
        _("icon"),
        max_length=80,
        blank=True,
        help_text=_("Icon name or emoji."),
    )

    class Meta:
        verbose_name = _("achievement")
        verbose_name_plural = _("achievements")
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class UserAchievement(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="earned_achievements",
        verbose_name=_("user"),
    )
    achievement = models.ForeignKey(
        Achievement,
        on_delete=models.CASCADE,
        related_name="awards",
        verbose_name=_("achievement"),
    )
    earned_at = models.DateTimeField(_("earned at"), default=timezone.now)

    class Meta:
        verbose_name = _("user achievement")
        verbose_name_plural = _("user achievements")
        ordering = ["-earned_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "achievement"],
                name="unique_user_achievement",
            )
        ]

    def __str__(self) -> str:
        return f"{self.user} · {self.achievement}"


class ChallengeMetric(models.TextChoices):
    WORKOUTS = "workouts", _("Workouts")
    VOLUME = "volume", _("Volume")
    STREAK = "streak", _("Streak")


class Challenge(models.Model):
    title = models.CharField(_("title"), max_length=160)
    description = models.TextField(_("description"), blank=True)
    metric = models.CharField(
        _("metric"),
        max_length=16,
        choices=ChallengeMetric.choices,
        db_index=True,
    )
    target_value = models.DecimalField(
        _("target"),
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    start_date = models.DateField(_("start date"))
    end_date = models.DateField(_("end date"))

    class Meta:
        verbose_name = _("challenge")
        verbose_name_plural = _("challenges")
        ordering = ["-start_date"]
        indexes = [
            models.Index(fields=["start_date", "end_date"], name="challenge_dates_idx")
        ]

    def __str__(self) -> str:
        return self.title

    def clean(self):
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValidationError(_("End date must be on or after the start date."))


class ChallengeParticipant(models.Model):
    challenge = models.ForeignKey(
        Challenge,
        on_delete=models.CASCADE,
        related_name="participants",
        verbose_name=_("challenge"),
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="challenge_entries",
        verbose_name=_("user"),
    )
    progress = models.DecimalField(
        _("progress"),
        max_digits=10,
        decimal_places=2,
        default=Decimal("0"),
        validators=[MinValueValidator(Decimal("0"))],
    )
    display_name = models.CharField(_("display name"), max_length=80, blank=True)
    show_on_leaderboard = models.BooleanField(
        _("show on leaderboard"),
        default=False,
    )

    class Meta:
        verbose_name = _("challenge participant")
        verbose_name_plural = _("challenge participants")
        constraints = [
            models.UniqueConstraint(
                fields=["challenge", "user"],
                name="unique_challenge_participant",
            )
        ]
        indexes = [
            models.Index(
                fields=["challenge", "progress"],
                name="challenge_progress_idx",
            )
        ]

    def __str__(self) -> str:
        return f"{self.user} · {self.challenge}"
