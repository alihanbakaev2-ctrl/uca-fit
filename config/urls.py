"""Root URL configuration."""

from __future__ import annotations

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from workouts.active import ActiveWorkoutView

urlpatterns = [
    path("admin/", admin.site.urls),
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

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
