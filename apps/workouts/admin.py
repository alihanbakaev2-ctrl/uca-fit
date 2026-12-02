"""Admin for templates and programs."""

from __future__ import annotations

from django.contrib import admin

from accounts.permissions import OfficialContentAdminMixin

from .models import Program, ProgramDay, TemplateExercise, UserProgram, WorkoutTemplate


class TemplateExerciseInline(admin.TabularInline):
    model = TemplateExercise
    extra = 0
    autocomplete_fields = ("exercise",)
    ordering = ("position",)


class ProgramDayInline(admin.TabularInline):
    model = ProgramDay
    extra = 0
    autocomplete_fields = ("template",)
    ordering = ("week_number", "day_number")


@admin.register(WorkoutTemplate)
class WorkoutTemplateAdmin(OfficialContentAdminMixin, admin.ModelAdmin):
    list_display = (
        "name",
        "owner",
        "level",
        "goal",
        "est_duration_min",
        "is_public",
    )
    list_filter = ("level", "goal", "is_public")
    search_fields = ("name", "description", "owner__email")
    autocomplete_fields = ("owner",)
    list_select_related = ("owner",)
    inlines = [TemplateExerciseInline]

    def is_official_object(self, obj) -> bool:
        return obj.owner_id is None


@admin.register(TemplateExercise)
class TemplateExerciseAdmin(admin.ModelAdmin):
    list_display = (
        "template",
        "position",
        "exercise",
        "target_sets",
        "target_reps",
        "rest_seconds",
        "superset_group",
    )
    list_filter = ("superset_group", "exercise__category", "exercise__equipment")
    search_fields = ("template__name", "exercise__name", "notes")
    autocomplete_fields = ("template", "exercise")
    list_select_related = ("template", "exercise")


@admin.register(Program)
class ProgramAdmin(OfficialContentAdminMixin, admin.ModelAdmin):
    list_display = (
        "name",
        "weeks",
        "days_per_week",
        "level",
        "goal",
        "is_official",
    )
    list_filter = ("level", "goal", "is_official")
    search_fields = ("name", "description")
    inlines = [ProgramDayInline]

    def is_official_object(self, obj) -> bool:
        return obj.is_official


@admin.register(ProgramDay)
class ProgramDayAdmin(admin.ModelAdmin):
    list_display = ("program", "week_number", "day_number", "template")
    list_filter = ("week_number", "program")
    search_fields = ("program__name", "template__name")
    autocomplete_fields = ("program", "template")
    list_select_related = ("program", "template")


@admin.register(UserProgram)
class UserProgramAdmin(admin.ModelAdmin):
    list_display = ("user", "program", "start_date", "status")
    list_filter = ("status", "program")
    search_fields = ("user__email", "program__name")
    autocomplete_fields = ("user", "program")
    list_select_related = ("user", "program")
    date_hierarchy = "start_date"
