"""The UCA gym in Naryn: hours, equipment, and check-ins."""

from __future__ import annotations

from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from core.choices import DayOfWeek

SETTINGS_CACHE_KEY = "uca-gym-settings"


class GymHours(models.Model):
    day_of_week = models.PositiveSmallIntegerField(
        _("day of week"),
        choices=DayOfWeek.choices,
        unique=True,
    )
    open_time = models.TimeField(_("opens"), null=True, blank=True)
    close_time = models.TimeField(_("closes"), null=True, blank=True)
    is_closed = models.BooleanField(_("closed"), default=False)

    class Meta:
        verbose_name = _("gym hours")
        verbose_name_plural = _("gym hours")
        ordering = ["day_of_week"]

    def __str__(self) -> str:
        return self.get_day_of_week_display()

    def clean(self):
        if self.is_closed:
            return
        if self.open_time is None or self.close_time is None:
            raise ValidationError(_("Open days need an open and a close time."))
        if self.close_time <= self.open_time:
            raise ValidationError(_("Close time must be after open time."))


class GymSettingsQuerySet(models.QuerySet):
    def delete(self):
        raise ValidationError(_("The gym settings row cannot be deleted."))


class GymSettings(models.Model):
    """Singleton for the one campus gym. The primary key is always 1."""

    name = models.CharField(_("name"), max_length=120, default="UCA Gym")
    location = models.CharField(
        _("location"),
        max_length=160,
        default="UCA campus, Naryn",
    )
    capacity = models.PositiveSmallIntegerField(_("capacity"), null=True, blank=True)
    phone = models.CharField(_("phone"), max_length=40, blank=True)
    rules = models.TextField(_("rules"), blank=True)
    welcome_message = models.TextField(_("welcome message"), blank=True)
    timezone = models.CharField(_("timezone"), max_length=64, default="Asia/Bishkek")

    objects = GymSettingsQuerySet.as_manager()

    class Meta:
        verbose_name = _("gym settings")
        verbose_name_plural = _("gym settings")

    def __str__(self) -> str:
        return self.name

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)
        cache.delete(SETTINGS_CACHE_KEY)

    def delete(self, *args, **kwargs):
        raise ValidationError(_("The gym settings row cannot be deleted."))

    @classmethod
    def load(cls) -> GymSettings:
        cached = cache.get(SETTINGS_CACHE_KEY)
        if isinstance(cached, cls):
            return cached
        obj, _created = cls.objects.get_or_create(pk=1)
        cache.set(SETTINGS_CACHE_KEY, obj, 300)
        return obj


class SpecialClosure(models.Model):
    """A one-day override. Blank hours mean the gym is closed that day."""

    date = models.DateField(_("date"), unique=True)
    reason = models.CharField(_("reason"), max_length=160)
    open_time = models.TimeField(_("opens"), null=True, blank=True)
    close_time = models.TimeField(_("closes"), null=True, blank=True)

    class Meta:
        verbose_name = _("special closure")
        verbose_name_plural = _("special closures")
        ordering = ["date"]

    def __str__(self) -> str:
        return f"{self.date} · {self.reason}"

    def clean(self):
        if (self.open_time is None) ^ (self.close_time is None):
            raise ValidationError(_("Custom hours need both an open and a close time."))
        if (
            self.open_time is not None
            and self.close_time is not None
            and self.close_time <= self.open_time
        ):
            raise ValidationError(_("Close time must be after open time."))

    @property
    def has_custom_hours(self) -> bool:
        return self.open_time is not None and self.close_time is not None


class GymEquipment(models.Model):
    name = models.CharField(_("name"), max_length=120, unique=True)
    equipment_type = models.CharField(_("type"), max_length=32, db_index=True)
    quantity = models.PositiveSmallIntegerField(
        _("quantity"),
        default=1,
        validators=[MinValueValidator(1), MaxValueValidator(500)],
    )
    is_available = models.BooleanField(_("available"), default=True)
    notes = models.TextField(_("notes"), blank=True)
    config = models.JSONField(_("config"), default=dict, blank=True)

    class Meta:
        verbose_name = _("gym equipment")
        verbose_name_plural = _("gym equipment")
        ordering = ["equipment_type", "name"]

    def __str__(self) -> str:
        return self.name


class PlateInventory(models.Model):
    weight_kg = models.DecimalField(
        _("weight (kg)"),
        max_digits=5,
        decimal_places=2,
        unique=True,
    )
    count = models.PositiveSmallIntegerField(
        _("count"), validators=[MinValueValidator(0)]
    )

    class Meta:
        verbose_name = _("plate")
        verbose_name_plural = _("plates")
        ordering = ["-weight_kg"]

    def __str__(self) -> str:
        return f"{self.weight_kg} kg × {self.count}"


class Announcement(models.Model):
    title = models.CharField(_("title"), max_length=160)
    body = models.TextField(_("body"))
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="announcements",
        verbose_name=_("author"),
    )
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    pinned = models.BooleanField(_("pinned"), default=False, db_index=True)

    class Meta:
        verbose_name = _("announcement")
        verbose_name_plural = _("announcements")
        ordering = ["-pinned", "-created_at"]

    def __str__(self) -> str:
        return self.title


class CheckIn(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="check_ins",
        verbose_name=_("user"),
    )
    checked_in_at = models.DateTimeField(_("checked in"), default=timezone.now)
    checked_out_at = models.DateTimeField(_("checked out"), null=True, blank=True)

    class Meta:
        verbose_name = _("check-in")
        verbose_name_plural = _("check-ins")
        ordering = ["-checked_in_at"]
        indexes = [
            models.Index(
                fields=["user", "checked_in_at"],
                name="checkin_user_time_idx",
            )
        ]

    def __str__(self) -> str:
        return f"{self.user} · {self.checked_in_at:%Y-%m-%d %H:%M}"
