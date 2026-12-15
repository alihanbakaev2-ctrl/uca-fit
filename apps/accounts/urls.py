"""Profile and onboarding routes."""

from __future__ import annotations

from django.urls import path

from accounts.views import (
    DeleteAccountView,
    DownloadDataView,
    OnboardingView,
    ProfileView,
    StartProgramView,
)

app_name = "accounts"

urlpatterns = [
    path("profile/", ProfileView.as_view(), name="profile"),
    path("profile/export/", DownloadDataView.as_view(), name="export"),
    path("profile/delete/", DeleteAccountView.as_view(), name="delete"),
    path("onboarding/", OnboardingView.as_view(), name="onboarding"),
    path("onboarding/start/", StartProgramView.as_view(), name="onboarding_start"),
    path(
        "onboarding/<int:step>/",
        OnboardingView.as_view(),
        name="onboarding_step",
    ),
]
