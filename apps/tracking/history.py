"""Past workout sessions."""

from __future__ import annotations

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.paginator import Paginator
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.utils.translation import gettext as _
from django.views import View
from django.views.generic import TemplateView

from core.mixins import NavMixin

from .logger import session_plan, summary
from .models import WorkoutSession

PAGE_SIZE = 10


def _finished(user, pk: int) -> WorkoutSession:
    return get_object_or_404(
        WorkoutSession,
        pk=pk,
        user=user,
        ended_at__isnull=False,
    )


class HistoryListView(LoginRequiredMixin, NavMixin, TemplateView):
    template_name = "history/index.html"
    nav_item = "workouts"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        sessions = WorkoutSession.objects.filter(
            user=self.request.user,
            ended_at__isnull=False,
        ).order_by("-started_at", "-pk")
        paginator = Paginator(sessions, PAGE_SIZE)
        context["page"] = paginator.get_page(self.request.GET.get("page"))
        return context


class HistoryDetailView(LoginRequiredMixin, NavMixin, TemplateView):
    template_name = "history/detail.html"
    nav_item = "workouts"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        session = _finished(self.request.user, self.kwargs["pk"])
        context["session"] = session
        context["summary"] = summary(session)
        context["plan"] = session_plan(session)
        return context


class HistoryDeleteView(LoginRequiredMixin, View):
    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        session = _finished(request.user, pk)
        session.delete()
        messages.info(request, _("Session deleted."))
        return redirect("history:index")
