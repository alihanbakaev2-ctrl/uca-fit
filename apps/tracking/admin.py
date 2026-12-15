"""Admin for logged training and body measurements."""

from __future__ import annotations

from django.contrib import admin

from .models import BodyMetric, ProgressPhoto, SessionSet, WorkoutSession


class SessionSetInline(admin.TabularInline):
    model = SessionSet
    extra = 0
    autocomplete_fields = ("exercise",)
    fields = (
        "exercise",
        "set_number",
        "reps",
        "weight_kg",
        "rpe",
        "is_warmup",
        "is_pr",
        "estimated_1rm_display",
        "completed_at",
    )
    readonly_fields = ("is_pr", "estimated_1rm_display")

    @admin.display(description="Est. 1RM")
    def estimated_1rm_display(self, obj: SessionSet) -> str:
        if not obj.pk:
            return ""
        value = obj.estimated_1rm
        if value is None:
            return ""
        return f"{value} kg"


@admin.register(WorkoutSession)
class WorkoutSessionAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "user",
        "started_at",
        "ended_at",
        "duration_display",
        "total_volume_kg",
    )
    list_filter = ("started_at",)
    search_fields = ("name", "notes", "user__email")
    autocomplete_fields = ("user", "template")
    list_select_related = ("user", "template")
    date_hierarchy = "started_at"
    readonly_fields = ("total_volume_kg", "duration_display")
    inlines = [SessionSetInline]

    @admin.display(description="Duration")
    def duration_display(self, obj: WorkoutSession) -> str:
        duration = obj.duration
        if duration is None:
            return "—"
        minutes, seconds = divmod(int(duration.total_seconds()), 60)
        return f"{minutes}m {seconds:02d}s"


@admin.register(SessionSet)
class SessionSetAdmin(admin.ModelAdmin):
    list_display = (
        "session",
        "exercise",
        "set_number",
        "reps",
        "weight_kg",
        "rpe",
        "is_warmup",
        "is_pr",
        "completed_at",
    )
    list_filter = ("is_warmup", "is_pr", "exercise")
    search_fields = ("session__name", "session__user__email", "exercise__name")
    autocomplete_fields = ("session", "exercise")
    list_select_related = ("session", "session__user", "exercise")
    readonly_fields = ("is_pr",)


class _HiddenFromManagers(admin.ModelAdmin):
    """Gym managers must not open another member's private body data."""

    def _blocked(self, request) -> bool:
        return bool(getattr(request.user, "is_gym_manager", False))

    def has_module_permission(self, request):
        if self._blocked(request):
            return False
        return super().has_module_permission(request)

    def has_view_permission(self, request, obj=None):
        if self._blocked(request):
            return False
        return super().has_view_permission(request, obj)

    def has_add_permission(self, request):
        if self._blocked(request):
            return False
        return super().has_add_permission(request)

    def has_change_permission(self, request, obj=None):
        if self._blocked(request):
            return False
        return super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        if self._blocked(request):
            return False
        return super().has_delete_permission(request, obj)


@admin.register(BodyMetric)
class BodyMetricAdmin(_HiddenFromManagers):
    list_display = (
        "user",
        "date",
        "weight_kg",
        "body_fat_pct",
        "waist_cm",
        "chest_cm",
    )
    list_filter = ("date",)
    search_fields = ("user__email",)
    autocomplete_fields = ("user",)
    list_select_related = ("user",)
    date_hierarchy = "date"


@admin.register(ProgressPhoto)
class ProgressPhotoAdmin(_HiddenFromManagers):
    list_display = ("user", "date")
    list_filter = ("date",)
    search_fields = ("user__email",)
    autocomplete_fields = ("user",)
    list_select_related = ("user",)
    date_hierarchy = "date"
