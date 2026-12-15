"""Accounts: email login and training profile."""

from __future__ import annotations

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _

from core.choices import ExperienceLevel, Goal

from .managers import UserManager


class Language(models.TextChoices):
    EN = "en", _("English")
    RU = "ru", _("Russian")
    KY = "ky", _("Kyrgyz")


class User(AbstractUser):
    """Campus account. Login is the email address; username is filled in if omitted."""

    email = models.EmailField(_("email address"), unique=True)
    is_gym_manager = models.BooleanField(_("gym manager"), default=False, db_index=True)
    preferred_language = models.CharField(
        _("preferred language"),
        max_length=8,
        choices=Language.choices,
        default=Language.EN,
    )

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []

    objects = UserManager()

    class Meta:
        verbose_name = _("user")
        verbose_name_plural = _("users")

    def __str__(self) -> str:
        return self.email

    def save(self, *args, **kwargs):
        if self.email:
            self.email = self.__class__.objects.normalize_email(self.email).lower()
        if not self.username:
            self.username = self._unique_username()
        super().save(*args, **kwargs)

    def _unique_username(self) -> str:
        local = (self.email or "user").split("@", 1)[0]
        base = (slugify(local, allow_unicode=True) or "user")[:140]
        candidate = base
        suffix = 2
        queryset = type(self).objects.all()
        if self.pk:
            queryset = queryset.exclude(pk=self.pk)
        while queryset.filter(username__iexact=candidate).exists():
            tail = f"-{suffix}"
            candidate = f"{base[:150 - len(tail)]}{tail}"
            suffix += 1
        return candidate


class Profile(models.Model):
    """Training profile created automatically for every user."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="profile",
        verbose_name=_("user"),
    )
    full_name = models.CharField(_("full name"), max_length=150, blank=True)
    faculty = models.CharField(_("Faculty / Department"), max_length=120, blank=True)
    avatar = models.ImageField(_("avatar"), upload_to="avatars/", blank=True)
    height_cm = models.PositiveSmallIntegerField(
        _("height (cm)"),
        null=True,
        blank=True,
        validators=[MinValueValidator(50), MaxValueValidator(260)],
    )
    goal = models.CharField(
        _("goal"),
        max_length=16,
        choices=Goal.choices,
        default=Goal.GENERAL,
    )
    experience = models.CharField(
        _("experience"),
        max_length=16,
        choices=ExperienceLevel.choices,
        default=ExperienceLevel.BEGINNER,
    )
    days_per_week = models.PositiveSmallIntegerField(
        _("days per week"),
        default=3,
        validators=[MinValueValidator(1), MaxValueValidator(7)],
    )
    session_length_min = models.PositiveSmallIntegerField(
        _("session length (minutes)"),
        default=60,
        validators=[MinValueValidator(10), MaxValueValidator(240)],
    )
    onboarding_completed = models.BooleanField(_("onboarding completed"), default=False)
    privacy_accepted_at = models.DateTimeField(
        _("privacy notice accepted at"),
        null=True,
        blank=True,
    )

    class Meta:
        verbose_name = _("profile")
        verbose_name_plural = _("profiles")

    def __str__(self) -> str:
        return self.full_name or self.user.email
