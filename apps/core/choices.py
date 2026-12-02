"""Choices shared by more than one app."""

from __future__ import annotations

from django.db import models
from django.utils.translation import gettext_lazy as _


class Goal(models.TextChoices):
    STRENGTH = "strength", _("Strength")
    MUSCLE = "muscle", _("Muscle")
    FAT_LOSS = "fat_loss", _("Fat loss")
    ENDURANCE = "endurance", _("Endurance")
    GENERAL = "general", _("General fitness")


class ExperienceLevel(models.TextChoices):
    BEGINNER = "beginner", _("Beginner")
    INTERMEDIATE = "intermediate", _("Intermediate")
    ADVANCED = "advanced", _("Advanced")


class DayOfWeek(models.IntegerChoices):
    MONDAY = 0, _("Monday")
    TUESDAY = 1, _("Tuesday")
    WEDNESDAY = 2, _("Wednesday")
    THURSDAY = 3, _("Thursday")
    FRIDAY = 4, _("Friday")
    SATURDAY = 5, _("Saturday")
    SUNDAY = 6, _("Sunday")
