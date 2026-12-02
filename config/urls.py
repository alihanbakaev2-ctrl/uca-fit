"""Root URL configuration."""

from __future__ import annotations

from django.contrib import admin
from django.urls import include, path

from workouts.active import ActiveWorkoutView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("i18n/", include("django.conf.urls.i18n")),
    path("accounts/", include("allauth.urls")),
    path("exercises/", include("exercises.urls")),
    path("workout/active/", ActiveWorkoutView.as_view(), name="workout_active"),
    path("workouts/", include("workouts.urls")),
    path("history/", include("tracking.history_urls")),
    path("progress/", include("tracking.urls")),
    path("", include("accounts.urls")),
    path("gym/", include("gym.urls")),
    path("manage/", include("dashboard.urls")),
    path("achievements/", include("achievements.urls")),
    path("", include("core.urls")),
]
