"""Past workout sessions."""

from __future__ import annotations

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.paginator import Paginator
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views import View
from django.views.generic import TemplateView

from core.mixins import NavMixin

from .forms import SessionEditForm, SetEditForm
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


class HistoryEditView(LoginRequiredMixin, NavMixin, View):
    nav_item = "workouts"

    def get(self, request: HttpRequest, pk: int) -> HttpResponse:
        session = _finished(request.user, pk)
        return self._render(request, session, SessionEditForm(instance=session), None)

    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        session = _finished(request.user, pk)
        session_form = SessionEditForm(request.POST, instance=session)
        rows = list(session.sets.select_related("exercise"))
        set_forms = [
            SetEditForm(request.POST, instance=row, prefix=f"set-{row.pk}")
            for row in rows
        ]
        if session_form.is_valid() and all(form.is_valid() for form in set_forms):
            session_form.save()
            for form in set_forms:
                form.save()
            messages.success(request, _("Session updated."))
            return redirect("history:detail", pk=session.pk)
        return self._render(request, session, session_form, set_forms)

    def _render(self, request, session, session_form, set_forms):
        rows = list(session.sets.select_related("exercise"))
        if set_forms is None:
            set_forms = [
                SetEditForm(instance=row, prefix=f"set-{row.pk}") for row in rows
            ]
        return render(
            request,
            "history/edit.html",
            {
                "nav_item": self.nav_item,
                "session": session,
                "session_form": session_form,
                "set_rows": list(zip(rows, set_forms, strict=True)),
            },
        )


class HistoryDeleteView(LoginRequiredMixin, View):
    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        session = _finished(request.user, pk)
        session.delete()
        messages.info(request, _("Session deleted."))
        return redirect("history:index")
