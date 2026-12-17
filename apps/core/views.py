"""Home and PWA endpoints."""

from __future__ import annotations

from django.conf import settings
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import HttpRequest, HttpResponse
from django.views.generic import TemplateView

from core.mixins import HtmxTemplateMixin, NavMixin
from exercises.covers.matching import licence_needs_attribution
from exercises.models import DemoKind, DemoSource, Exercise
from workouts.queries import mine_templates

from .player import player_status


class HomeView(LoginRequiredMixin, NavMixin, HtmxTemplateMixin, TemplateView):
    """Landing tab: the member's own workouts, newest first."""

    template_name = "core/home.html"
    htmx_template_name = "core/partials/home_content.html"
    nav_item = "home"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["workouts"] = mine_templates(self.request.user).order_by("-pk")
        context["player"] = player_status(self.request.user)
        return context


# The privacy notice text must be reviewed by UCA before launch.
class PrivacyView(TemplateView):
    """Public notice of what UCA Fit stores and who can see it."""

    template_name = "core/privacy.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["privacy_contact_email"] = settings.PRIVACY_CONTACT_EMAIL
        return context


class CreditsView(TemplateView):
    """Attribution for reference exercise covers that require credit."""

    template_name = "core/credits.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        rows = []
        for exercise in (
            Exercise.objects.filter(cover_is_reference=True)
            .exclude(cover="")
            .order_by("name")
        ):
            if not licence_needs_attribution(exercise.cover_license):
                continue
            rows.append(exercise)
        context["covers"] = rows
        demos = []
        for exercise in (
            Exercise.objects.filter(
                demo_source__in=[
                    DemoSource.WGER,
                    DemoSource.FREE_EXERCISE_DB,
                    DemoSource.CC0_NAMNQ,
                ]
            )
            .exclude(demo_kind__in=["", DemoKind.NONE])
            .order_by("name")
        ):
            # wger image pairs can carry two licences joined with " + ".
            parts = exercise.demo_license.split(" + ")
            if exercise.has_demo and any(licence_needs_attribution(p) for p in parts):
                demos.append(exercise)
        context["demos"] = demos
        return context


class ManifestView(TemplateView):
    """Web app manifest served from the site root so install scope is `/`."""

    template_name = "pwa/manifest.webmanifest"
    content_type = "application/manifest+json; charset=utf-8"

    def get(
        self, request: HttpRequest, *args: object, **kwargs: object
    ) -> HttpResponse:
        response = super().get(request, *args, **kwargs)
        response["Cache-Control"] = "no-cache"
        return response


class ServiceWorkerView(TemplateView):
    """Service worker at `/sw.js` so it can control the whole origin."""

    template_name = "pwa/sw.js"
    content_type = "application/javascript; charset=utf-8"

    def get(
        self, request: HttpRequest, *args: object, **kwargs: object
    ) -> HttpResponse:
        response = super().get(request, *args, **kwargs)
        response["Cache-Control"] = "no-cache"
        response["Service-Worker-Allowed"] = "/"
        return response
