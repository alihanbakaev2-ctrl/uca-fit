"""Admin for badges and challenges."""

from __future__ import annotations

from django.contrib import admin

from .models import Achievement, Challenge, ChallengeParticipant, UserAchievement


class ChallengeParticipantInline(admin.TabularInline):
    model = ChallengeParticipant
    extra = 0
    autocomplete_fields = ("user",)


@admin.register(Achievement)
class AchievementAdmin(admin.ModelAdmin):
    list_display = ("key", "name", "icon")
    search_fields = ("key", "name", "description")
    prepopulated_fields = {"key": ("name",)}


@admin.register(UserAchievement)
class UserAchievementAdmin(admin.ModelAdmin):
    list_display = ("user", "achievement", "earned_at")
    list_filter = ("achievement", "earned_at")
    search_fields = ("user__email", "achievement__name", "achievement__key")
    autocomplete_fields = ("user", "achievement")
    list_select_related = ("user", "achievement")
    date_hierarchy = "earned_at"


@admin.register(Challenge)
class ChallengeAdmin(admin.ModelAdmin):
    list_display = ("title", "metric", "target_value", "start_date", "end_date")
    list_filter = ("metric", "start_date")
    search_fields = ("title", "description")
    date_hierarchy = "start_date"
    inlines = [ChallengeParticipantInline]


@admin.register(ChallengeParticipant)
class ChallengeParticipantAdmin(admin.ModelAdmin):
    list_display = (
        "challenge",
        "user",
        "progress",
        "display_name",
        "show_on_leaderboard",
    )
    list_filter = ("challenge",)
    search_fields = ("user__email", "challenge__title")
    autocomplete_fields = ("challenge", "user")
    list_select_related = ("challenge", "user")
