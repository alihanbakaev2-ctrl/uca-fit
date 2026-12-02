"""Admin for the exercise catalog."""

from __future__ import annotations

from django.contrib import admin

from accounts.permissions import OfficialContentAdminMixin

from .models import Exercise, FavoriteExercise


@admin.register(Exercise)
class ExerciseAdmin(OfficialContentAdminMixin, admin.ModelAdmin):
    list_display = (
        "name",
        "primary_muscle",
        "equipment_type",
        "status",
        "is_active",
        "difficulty",
        "category",
        "is_custom",
        "created_by",
    )
    list_filter = (
        "primary_muscle",
        "equipment_type",
        "status",
        "is_active",
        "difficulty",
        "category",
        "is_custom",
    )
    filter_horizontal = ("equipment",)
    search_fields = ("name", "slug", "description")
    autocomplete_fields = ("created_by",)
    list_select_related = ("created_by",)
    prepopulated_fields = {"slug": ("name",)}

    def is_official_object(self, obj) -> bool:
        return not obj.is_custom


@admin.register(FavoriteExercise)
class FavoriteExerciseAdmin(admin.ModelAdmin):
    list_display = ("user", "exercise")
    list_filter = ("exercise__primary_muscle", "exercise__category")
    search_fields = ("user__email", "exercise__name", "exercise__slug")
    autocomplete_fields = ("user", "exercise")
    list_select_related = ("user", "exercise")
