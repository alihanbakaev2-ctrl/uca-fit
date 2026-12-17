"""Exercise catalog."""

from __future__ import annotations

import os

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _

from core.choices import ExperienceLevel

from .demos import youtube

VIDEO_MAX_BYTES = 30 * 1024 * 1024
# Folders that build_demo_library and the old seed_exercise_videos write to.
PIPELINE_VIDEO_PREFIXES = ("exercise_videos/cc0/", "exercise_videos/wger/")
COVER_MAX_BYTES = 2 * 1024 * 1024


def validate_demo_video(upload) -> None:
    if not upload:
        return
    extension = os.path.splitext(upload.name)[1].lower()
    if extension not in {".mp4", ".webm"}:
        raise ValidationError(_("Upload an mp4 or webm video."))
    size = getattr(upload, "size", 0) or 0
    if size > VIDEO_MAX_BYTES:
        raise ValidationError(_("Video must be 30 MB or smaller."))


def validate_cover_image(upload) -> None:
    if not upload:
        return
    extension = os.path.splitext(upload.name)[1].lower()
    if extension not in {".jpg", ".jpeg", ".png", ".webp"}:
        raise ValidationError(_("Cover must be a jpg, png, or webp image."))
    size = getattr(upload, "size", 0) or 0
    if size > COVER_MAX_BYTES:
        raise ValidationError(_("Cover must be 2 MB or smaller."))


class Muscle(models.TextChoices):
    CHEST = "chest", _("Chest")
    BACK = "back", _("Back")
    SHOULDERS = "shoulders", _("Shoulders")
    BICEPS = "biceps", _("Biceps")
    TRICEPS = "triceps", _("Triceps")
    FOREARMS = "forearms", _("Forearms")
    CORE = "core", _("Core")
    GLUTES = "glutes", _("Glutes")
    QUADRICEPS = "quadriceps", _("Quadriceps")
    HAMSTRINGS = "hamstrings", _("Hamstrings")
    CALVES = "calves", _("Calves")
    FULL_BODY = "full_body", _("Full body")


class EquipmentType(models.TextChoices):
    BARBELL = "barbell", _("Barbell")
    DUMBBELL = "dumbbell", _("Dumbbell")
    KETTLEBELL = "kettlebell", _("Kettlebell")
    MACHINE = "machine", _("Machine")
    BODYWEIGHT = "bodyweight", _("Bodyweight")
    CARDIO = "cardio", _("Cardio")
    PLATE = "plate", _("Plate")
    OTHER = "other", _("Other")


class ExerciseStatus(models.TextChoices):
    OFFICIAL = "official", _("Official")
    PRIVATE = "private", _("Private")
    PENDING = "pending", _("Pending")
    REJECTED = "rejected", _("Rejected")


class DemoKind(models.TextChoices):
    VIDEO = "video", _("Video")
    VIDEO_EXTERNAL = "video_external", _("External video")
    PHOTOS = "photos", _("Photo demo")
    NONE = "none", _("None")


class DemoSource(models.TextChoices):
    CC0_NAMNQ = "cc0_namnq", _("namnq/workout-free-videos (CC0)")
    WGER = "wger", _("wger")
    FREE_EXERCISE_DB = "free_exercise_db", _("Free Exercise DB")
    OWN = "own", _("Uploaded by a manager")


class ExerciseCategory(models.TextChoices):
    STRENGTH = "strength", _("Strength")
    CARDIO = "cardio", _("Cardio")
    MOBILITY = "mobility", _("Mobility")
    BODYWEIGHT = "bodyweight", _("Bodyweight")


class Exercise(models.Model):
    name = models.CharField(_("name"), max_length=160)
    slug = models.SlugField(
        _("slug"),
        max_length=180,
        unique=True,
        allow_unicode=True,
        blank=True,
    )
    description = models.TextField(_("description"), blank=True)
    instructions = models.JSONField(
        _("instructions"),
        default=list,
        blank=True,
        help_text=_("Steps, in order."),
    )
    tips = models.JSONField(_("tips"), default=list, blank=True)
    primary_muscle = models.CharField(
        _("primary muscle"),
        max_length=20,
        choices=Muscle.choices,
        db_index=True,
    )
    secondary_muscles = models.JSONField(
        _("secondary muscles"),
        default=list,
        blank=True,
        help_text=_("Muscle codes, such as biceps or core."),
    )
    equipment_type = models.CharField(
        _("equipment type"),
        max_length=20,
        choices=EquipmentType.choices,
        default=EquipmentType.OTHER,
        db_index=True,
    )
    equipment = models.ManyToManyField(
        "gym.GymEquipment",
        blank=True,
        related_name="exercises",
        verbose_name=_("equipment"),
    )
    difficulty = models.CharField(
        _("difficulty"),
        max_length=16,
        choices=ExperienceLevel.choices,
        db_index=True,
    )
    category = models.CharField(
        _("category"),
        max_length=16,
        choices=ExerciseCategory.choices,
        db_index=True,
    )
    image = models.ImageField(_("image"), upload_to="exercises/", blank=True)
    cover = models.ImageField(
        _("cover"),
        upload_to="exercise_covers/",
        blank=True,
        validators=[validate_cover_image],
    )
    cover_source = models.CharField(_("cover source"), max_length=64, blank=True)
    cover_license = models.CharField(_("cover license"), max_length=64, blank=True)
    cover_author = models.CharField(_("cover author"), max_length=160, blank=True)
    cover_origin_url = models.URLField(
        _("cover origin URL"), max_length=500, blank=True
    )
    cover_is_reference = models.BooleanField(
        _("cover is reference"),
        default=False,
    )
    video_url = models.URLField(_("video URL"), max_length=300, blank=True)
    youtube_id = models.CharField(
        _("YouTube video ID"),
        max_length=11,
        blank=True,
        validators=[
            RegexValidator(
                r"^[A-Za-z0-9_-]{11}$", _("Enter an 11-character YouTube video ID.")
            )
        ],
        help_text=_("Short demo embedded muted and looping. An uploaded video wins."),
    )
    youtube_channel = models.CharField(_("YouTube channel"), max_length=120, blank=True)
    video_file = models.FileField(
        _("demo video"),
        upload_to="exercise_videos/",
        blank=True,
        validators=[validate_demo_video],
    )
    demo_kind = models.CharField(
        _("demo kind"),
        max_length=16,
        choices=DemoKind.choices,
        blank=True,
        help_text=_("Set by build_demo_library or a manager upload."),
    )
    demo_source = models.CharField(
        _("demo source"),
        max_length=20,
        choices=DemoSource.choices,
        blank=True,
    )
    demo_license = models.CharField(_("demo license"), max_length=64, blank=True)
    demo_author = models.CharField(_("demo author"), max_length=200, blank=True)
    demo_origin_url = models.URLField(_("demo origin URL"), max_length=500, blank=True)
    demo_frame_start = models.ImageField(
        _("demo start frame"),
        upload_to="exercise_demo_frames/",
        blank=True,
    )
    demo_frame_end = models.ImageField(
        _("demo end frame"),
        upload_to="exercise_demo_frames/",
        blank=True,
    )
    thumbnail = models.ImageField(
        _("thumbnail"),
        upload_to="exercise_thumbs/",
        blank=True,
    )
    status = models.CharField(
        _("status"),
        max_length=16,
        choices=ExerciseStatus.choices,
        default=ExerciseStatus.OFFICIAL,
        db_index=True,
    )
    is_active = models.BooleanField(_("active"), default=True, db_index=True)
    manager_note = models.TextField(_("manager note"), blank=True)
    is_custom = models.BooleanField(_("custom"), default=False, db_index=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="custom_exercises",
        verbose_name=_("created by"),
    )

    class Meta:
        verbose_name = _("exercise")
        verbose_name_plural = _("exercises")
        ordering = ["name"]
        indexes = [
            models.Index(
                fields=["category", "difficulty"],
                name="exercise_category_level_idx",
            ),
            models.Index(
                fields=["primary_muscle", "equipment_type"],
                name="exercise_muscle_equip_idx",
            ),
        ]

    def __str__(self) -> str:
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = self._unique_slug()
        super().save(*args, **kwargs)

    def _unique_slug(self) -> str:
        base = (slugify(self.name, allow_unicode=True) or "exercise")[:160]
        candidate = base
        suffix = 2
        queryset = type(self).objects.all()
        if self.pk:
            queryset = queryset.exclude(pk=self.pk)
        while queryset.filter(slug=candidate).exists():
            tail = f"-{suffix}"
            candidate = f"{base[:180 - len(tail)]}{tail}"
            suffix += 1
        return candidate

    @property
    def has_video(self) -> bool:
        """An uploaded or pipeline video file/link (not YouTube)."""

        if self.video_file:
            return True
        return self.demo_kind == DemoKind.VIDEO_EXTERNAL and bool(self.video_url)

    @property
    def has_youtube(self) -> bool:
        """The YouTube demo shows unless a person uploaded their own video."""

        return bool(self.youtube_id) and not self.demo_is_own

    @property
    def youtube_embed_url(self) -> str | None:
        return youtube.embed_url(self.youtube_id) if self.youtube_id else None

    @property
    def youtube_thumbnail_url(self) -> str | None:
        return youtube.thumbnail_url(self.youtube_id) if self.youtube_id else None

    @property
    def youtube_watch_url(self) -> str | None:
        return youtube.watch_url(self.youtube_id) if self.youtube_id else None

    @property
    def shows_video_file(self) -> bool:
        return self.has_video and not self.has_youtube

    @property
    def demo_video_url(self) -> str | None:
        if self.video_file:
            return self.video_file.url
        if self.demo_kind == DemoKind.VIDEO_EXTERNAL and self.video_url:
            return self.video_url
        return None

    @property
    def has_photo_demo(self) -> bool:
        return (
            not self.has_video
            and not self.has_youtube
            and self.demo_kind == DemoKind.PHOTOS
            and bool(self.demo_frame_start)
            and bool(self.demo_frame_end)
        )

    @property
    def has_moving_demo(self) -> bool:
        return self.has_video or self.has_youtube

    @property
    def has_demo(self) -> bool:
        return self.has_video or self.has_youtube or self.has_photo_demo

    @property
    def demo_is_own(self) -> bool:
        """True for a video a person uploaded. The pipeline never replaces it."""

        if not self.video_file:
            return False
        if self.demo_source == DemoSource.OWN:
            return True
        if self.demo_source:
            return False
        # Files from before demo_source existed: anything outside the folders
        # the seed scripts write to was uploaded by a manager.
        name = self.video_file.name or ""
        return not name.startswith(PIPELINE_VIDEO_PREFIXES)

    @property
    def demo_credit_needed(self) -> bool:
        if self.has_youtube:
            return False
        return bool(self.demo_source) and self.demo_source != DemoSource.OWN

    @property
    def cover_url(self) -> str | None:
        """Own cover, then the YouTube demo's frame, then reference photos."""

        if self.cover and not self.cover_is_reference:
            return self.cover.url
        if self.youtube_id:
            return self.youtube_thumbnail_url
        if self.cover:
            return self.cover.url
        if self.thumbnail:
            return self.thumbnail.url
        return None

    @property
    def cover_status(self) -> str:
        if self.cover and not self.cover_is_reference:
            return "own"
        if self.youtube_id:
            return "youtube"
        if self.cover and self.cover_is_reference:
            return "reference"
        return "missing"


class FavoriteExercise(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="favorite_exercises",
        verbose_name=_("user"),
    )
    exercise = models.ForeignKey(
        Exercise,
        on_delete=models.CASCADE,
        related_name="favorites",
        verbose_name=_("exercise"),
    )

    class Meta:
        verbose_name = _("favorite exercise")
        verbose_name_plural = _("favorite exercises")
        constraints = [
            models.UniqueConstraint(
                fields=["user", "exercise"],
                name="unique_favorite_exercise",
            )
        ]

    def __str__(self) -> str:
        return f"{self.user} · {self.exercise}"
