"""Profile and onboarding routes."""

from __future__ import annotations

from django.urls import path

from accounts.views import OnboardingView, ProfileView, StartProgramView

app_name = "accounts"

urlpatterns = [
    path("profile/", ProfileView.as_view(), name="profile"),
    path("onboarding/", OnboardingView.as_view(), name="onboarding"),
    path("onboarding/start/", StartProgramView.as_view(), name="onboarding_start"),
    path(
        "onboarding/<int:step>/",
        OnboardingView.as_view(),
        name="onboarding_step",
    ),
]
