"""Achievement routes."""

from __future__ import annotations

from django.urls import path

from achievements.views import AchievementIndexView

app_name = "achievements"

urlpatterns = [
    path("", AchievementIndexView.as_view(), name="index"),
]
