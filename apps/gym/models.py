"""The UCA gym in Naryn: equipment and check-ins."""

from __future__ import annotations

from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

SETTINGS_CACHE_KEY = "uca-gym-settings"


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
