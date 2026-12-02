"""Official templates, programs, announcements, and challenges."""

from __future__ import annotations

from django.contrib import messages
from django.db import transaction
from django.db.models import ProtectedError
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views import View
from django.views.generic import FormView, TemplateView, UpdateView

from accounts.permissions import GymManagerRequiredMixin
from achievements.models import Challenge
from core.choices import DayOfWeek
from gym.models import Announcement
from workouts.forms import WorkoutTemplateForm
from workouts.models import Program, ProgramDay, WorkoutTemplate

from .forms import AnnouncementForm, ChallengeForm, ProgramForm


def _official_templates():
    return WorkoutTemplate.objects.filter(owner__isnull=True).order_by("name")


def _week_count(form: ProgramForm, program: Program | None) -> int:
    raw = form["weeks"].value() if form.is_bound else None
    fallback = program.weeks if program is not None else 4
    try:
        count = int(raw if raw not in (None, "") else fallback)
    except (TypeError, ValueError):
        count = fallback
    return max(1, min(count, 52))


def _grid(program: Program | None, form: ProgramForm) -> list[dict]:
    selected = {}
    if program is not None:
        selected = {
            (day.week_number, day.day_number): day.template_id
            for day in program.days.all()
        }
    grid = []
    for week in range(1, _week_count(form, program) + 1):
        cells = []
        for day in DayOfWeek:
            number = day.value + 1
            cells.append(
                {
                    "label": day.label,
                    "name": f"slot-{week}-{number}",
                    "selected": selected.get((week, number)),
                }
            )
        grid.append({"number": week, "cells": cells})
    return grid


def _inactive_names(template: WorkoutTemplate) -> list[str]:
    return list(
        template.template_exercises.filter(exercise__is_active=False).values_list(
            "exercise__name",
            flat=True,
        )
    )


class TemplateListView(GymManagerRequiredMixin, TemplateView):
    template_name = "manage/templates.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["templates"] = _official_templates()
        return context


class TemplateCreateView(GymManagerRequiredMixin, FormView):
    template_name = "manage/form.html"
    form_class = WorkoutTemplateForm

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["heading"] = _("New official template")
        context["back_url"] = reverse("manage:templates")
        return context

    def form_valid(self, form: WorkoutTemplateForm) -> HttpResponse:
        workout = form.save(commit=False)
        workout.owner = None
        workout.is_public = True
        workout.save()
        messages.success(self.request, _("Template created."))
        return redirect("workouts:edit", pk=workout.pk)


class ProgramListView(GymManagerRequiredMixin, TemplateView):
    template_name = "manage/programs.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["programs"] = Program.objects.filter(is_official=True)
        return context


class ProgramFormView(GymManagerRequiredMixin, TemplateView):
    template_name = "manage/program_form.html"

    def _program(self) -> Program | None:
        pk = self.kwargs.get("pk")
        if pk is None:
            return None
        return get_object_or_404(Program, pk=pk, is_official=True)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        program = self._program()
        context["program"] = program
        form = kwargs.get("form") or ProgramForm(instance=program)
        context["form"] = form
        context["templates"] = _official_templates()
        context["errors"] = kwargs.get("errors") or []
        context["grid"] = _grid(program, form)
        return context

    def post(self, request: HttpRequest, pk: int | None = None) -> HttpResponse:
        program = self._program()
        form = ProgramForm(request.POST, instance=program)
        if not form.is_valid():
            return self.render_to_response(self.get_context_data(form=form))
        chosen, errors = _slots(request, form.cleaned_data["weeks"])
        if errors:
            return self.render_to_response(
                self.get_context_data(form=form, errors=errors)
            )
        with transaction.atomic():
            saved = form.save(commit=False)
            saved.is_official = True
            saved.save()
            saved.days.all().delete()
            ProgramDay.objects.bulk_create(
                [
                    ProgramDay(
                        program=saved,
                        week_number=week,
                        day_number=day,
                        template=template,
                    )
                    for (week, day), template in chosen.items()
                ]
            )
        messages.success(request, _("Program saved."))
        return redirect("manage:program_edit", pk=saved.pk)


def _slots(request: HttpRequest, weeks: int) -> tuple[dict, list[str]]:
    templates = {item.pk: item for item in _official_templates()}
    chosen: dict[tuple[int, int], WorkoutTemplate] = {}
    errors: list[str] = []
    for week in range(1, weeks + 1):
        for day in range(1, 8):
            raw = request.POST.get(f"slot-{week}-{day}", "")
            if not raw:
                continue
            try:
                template = templates[int(raw)]
            except (KeyError, TypeError, ValueError):
                errors.append(_("Choose an official template."))
                continue
            names = _inactive_names(template)
            if names:
                errors.append(
                    _("%(template)s uses inactive exercises: %(names)s.")
                    % {"template": template.name, "names": ", ".join(names)}
                )
                continue
            chosen[(week, day)] = template
    return chosen, errors


class ProgramDeleteView(GymManagerRequiredMixin, View):
    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        program = get_object_or_404(Program, pk=pk, is_official=True)
        try:
            program.delete()
        except ProtectedError:
            messages.error(
                request,
                _("Members are enrolled in this program, so it cannot be deleted."),
            )
            return redirect("manage:program_edit", pk=pk)
        messages.success(request, _("Program deleted."))
        return redirect("manage:programs")


class AnnouncementListView(GymManagerRequiredMixin, TemplateView):
    template_name = "manage/announcements.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["form"] = kwargs.get("form") or AnnouncementForm()
        context["announcements"] = Announcement.objects.select_related("author")
        return context

    def post(self, request: HttpRequest) -> HttpResponse:
        form = AnnouncementForm(request.POST)
        if form.is_valid():
            announcement = form.save(commit=False)
            announcement.author = request.user
            announcement.save()
            messages.success(request, _("Announcement posted."))
            return redirect("manage:announcements")
        return self.render_to_response(self.get_context_data(form=form))


class AnnouncementPinView(GymManagerRequiredMixin, View):
    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        announcement = get_object_or_404(Announcement, pk=pk)
        announcement.pinned = not announcement.pinned
        announcement.save(update_fields=["pinned"])
        messages.success(request, _("Announcement updated."))
        return redirect("manage:announcements")


class AnnouncementDeleteView(GymManagerRequiredMixin, View):
    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        get_object_or_404(Announcement, pk=pk).delete()
        messages.success(request, _("Announcement deleted."))
        return redirect("manage:announcements")


class ChallengeListView(GymManagerRequiredMixin, TemplateView):
    template_name = "manage/challenges.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["challenges"] = Challenge.objects.all()
        return context


class ChallengeCreateView(GymManagerRequiredMixin, FormView):
    template_name = "manage/form.html"
    form_class = ChallengeForm

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["heading"] = _("New challenge")
        context["back_url"] = reverse("manage:challenges")
        return context

    def form_valid(self, form):
        form.save()
        messages.success(self.request, _("Challenge saved."))
        return redirect("manage:challenges")


class ChallengeUpdateView(GymManagerRequiredMixin, UpdateView):
    model = Challenge
    form_class = ChallengeForm
    template_name = "manage/form.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["heading"] = self.object.title
        context["back_url"] = reverse("manage:challenges")
        return context

    def form_valid(self, form):
        form.save()
        messages.success(self.request, _("Challenge saved."))
        return redirect("manage:challenges")


class ChallengeDeleteView(GymManagerRequiredMixin, View):
    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        get_object_or_404(Challenge, pk=pk).delete()
        messages.success(request, _("Challenge deleted."))
        return redirect("manage:challenges")
