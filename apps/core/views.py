"""Home and PWA endpoints."""

from __future__ import annotations

from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import HttpRequest, HttpResponse
from django.views.generic import TemplateView

from core.mixins import HtmxTemplateMixin, NavMixin
from gym.services import home_dashboard


class HomeView(LoginRequiredMixin, NavMixin, HtmxTemplateMixin, TemplateView):
    """Landing tab. Workout summaries will replace the placeholder cards."""

    template_name = "core/home.html"
    htmx_template_name = "core/partials/home_content.html"
    nav_item = "home"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(home_dashboard(self.request.user))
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
