"""Send signed-in members through onboarding before the rest of the app."""

from __future__ import annotations

from django.core.exceptions import ObjectDoesNotExist
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect
from django.urls import reverse


class OnboardingRequiredMiddleware:
    """Redirect authenticated users whose profile is unfinished to /onboarding."""

    EXEMPT_PREFIXES = (
        "/onboarding",
        "/accounts/",
        "/admin/",
        "/i18n/",
        "/static/",
        "/media/",
    )
    EXEMPT_PATHS = {"/manifest.webmanifest", "/sw.js", "/privacy/"}

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        if self._needs_onboarding(request):
            target = reverse("accounts:onboarding")
            if getattr(request, "htmx", False):
                response = HttpResponse(status=204)
                response["HX-Redirect"] = target
                return response
            return redirect(target)
        return self.get_response(request)

    def _needs_onboarding(self, request: HttpRequest) -> bool:
        user = getattr(request, "user", None)
        if user is None or not user.is_authenticated:
            return False
        path = request.path_info
        if path in self.EXEMPT_PATHS or path.startswith(self.EXEMPT_PREFIXES):
            return False
        try:
            return not user.profile.onboarding_completed
        except (AttributeError, ObjectDoesNotExist):
            return True
