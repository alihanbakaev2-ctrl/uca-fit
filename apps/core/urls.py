"""Core routes: home, manifest, and service worker."""

from __future__ import annotations

from django.urls import path

from core.views import (
    CreditsView,
    HomeView,
    ManifestView,
    PrivacyView,
    ServiceWorkerView,
)

app_name = "core"

urlpatterns = [
    path("", HomeView.as_view(), name="home"),
    path("credits/", CreditsView.as_view(), name="credits"),
    path("privacy/", PrivacyView.as_view(), name="privacy"),
    path("manifest.webmanifest", ManifestView.as_view(), name="manifest"),
    path("sw.js", ServiceWorkerView.as_view(), name="service_worker"),
]
