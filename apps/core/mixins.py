"""View mixins shared by the tab pages."""

from __future__ import annotations

from typing import Any

from django.http import HttpRequest, HttpResponse
from django.utils.cache import patch_vary_headers


class NavMixin:
    """Expose the active bottom-tab key to templates."""

    nav_item: str = ""

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context: dict[str, Any] = super().get_context_data(**kwargs)  # type: ignore[misc]
        context["nav_item"] = self.nav_item
        return context


class HtmxTemplateMixin:
    """Render a partial template when the request comes from HTMX."""

    htmx_template_name: str | None = None

    def get_template_names(self) -> list[str]:
        htmx = getattr(self.request, "htmx", False)
        if htmx and self.htmx_template_name:
            return [self.htmx_template_name]
        return super().get_template_names()  # type: ignore[misc]

    def dispatch(
        self,
        request: HttpRequest,
        *args: Any,
        **kwargs: Any,
    ) -> HttpResponse:
        response = super().dispatch(request, *args, **kwargs)  # type: ignore[misc]
        patch_vary_headers(response, ["HX-Request"])
        return response
