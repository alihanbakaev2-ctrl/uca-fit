"""Workout library, builder, and programs."""

from __future__ import annotations

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import ValidationError
from django.db.models import ProtectedError
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext_lazy as _
from django.views import View
from django.views.generic import CreateView, TemplateView

from accounts.permissions import can_write_official_content
from core.choices import DayOfWeek, ExperienceLevel, Goal
from core.mixins import HtmxTemplateMixin, NavMixin
from exercises.models import Exercise, ExerciseStatus
from exercises.queries import apply_search, visible_exercises
from tracking.logger import clear_abandoned_session, open_session, start_session

from .forms import TemplateExerciseForm, WorkoutTemplateForm
from .models import (
    Program,
    ProgramStatus,
    TemplateExercise,
    UserProgram,
    WorkoutTemplate,
)
from .queries import (
    DURATION_CHOICES,
    discover_templates,
    has_discover_filters,
    mine_templates,
)
from .services import (
    TodayWorkout,
    clone_template,
    copied_name,
    get_todays_workout,
    remove_template_exercise,
    set_exercise_order,
    start_program,
)

TABS = ("mine", "discover", "programs")


def _tab(request: HttpRequest) -> str:
    tab = request.GET.get("tab", "mine")
    return tab if tab in TABS else "mine"


def _owned(user, pk: int) -> WorkoutTemplate:
    template = get_object_or_404(WorkoutTemplate, pk=pk)
    if template.owner_id == user.pk:
        return template
    if template.owner_id is None and can_write_official_content(user):
        return template
    raise Http404


def _builder_catalog(user, workout: WorkoutTemplate):
    """Official templates can only pick active official exercises."""

    if workout.owner_id is None:
        return Exercise.objects.filter(
            is_custom=False,
            status=ExerciseStatus.OFFICIAL,
            is_active=True,
        )
    return visible_exercises(user)


def _visible(user, pk: int) -> WorkoutTemplate:
    template = get_object_or_404(WorkoutTemplate, pk=pk)
    if template.owner_id not in (None, user.pk) and not template.is_public:
        raise Http404
    return template


def _exercise_forms(workout: WorkoutTemplate) -> list[TemplateExerciseForm]:
    rows = workout.template_exercises.select_related("exercise")
    return [TemplateExerciseForm(instance=row, prefix=str(row.pk)) for row in rows]


def _exercise_list(request: HttpRequest, workout: WorkoutTemplate) -> HttpResponse:
    return render(
        request,
        "workouts/partials/template_exercises.html",
        {"workout": workout, "exercise_forms": _exercise_forms(workout)},
    )


def _parse_order(raw: str) -> list[int]:
    ordered: list[int] = []
    for part in raw.split(","):
        piece = part.strip()
        if not piece:
            continue
        try:
            ordered.append(int(piece))
        except ValueError:
            return []
    return ordered


def _filter_groups(request: HttpRequest) -> list[dict]:
    selected = {
        "level": request.GET.getlist("level"),
        "goal": request.GET.getlist("goal"),
        "duration": request.GET.getlist("duration"),
    }
    choices = {
        "level": ExperienceLevel.choices,
        "goal": Goal.choices,
        "duration": DURATION_CHOICES,
    }
    labels = {
        "level": _("Level"),
        "goal": _("Goal"),
        "duration": _("Duration"),
    }
    return [
        {
            "key": key,
            "label": labels[key],
            "choices": choices[key],
            "selected": selected[key],
        }
        for key in ("level", "goal", "duration")
    ]


def _calendar(program: Program, today: TodayWorkout | None) -> tuple[list, list]:
    scheduled = {
        (day.week_number, day.day_number): day
        for day in program.days.select_related("template")
    }
    labels = [DayOfWeek(index).label for index in range(7)]
    active = today if today and today.enrollment.program_id == program.pk else None
    weeks = []
    for week_number in range(1, program.weeks + 1):
        cells = []
        for day_number in range(1, 8):
            row = scheduled.get((week_number, day_number))
            template = row.template if row is not None and row.template_id else None
            cells.append(
                {
                    "label": labels[day_number - 1],
                    "template": template,
                    "is_rest": template is None,
                    "is_today": bool(
                        active
                        and active.week_number == week_number
                        and active.day_number == day_number
                    ),
                }
            )
        weeks.append({"number": week_number, "days": cells})
    return labels, weeks


class WorkoutIndexView(LoginRequiredMixin, NavMixin, HtmxTemplateMixin, TemplateView):
    template_name = "workouts/index.html"
    htmx_template_name = "workouts/partials/index_content.html"
    nav_item = "workouts"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        tab = _tab(self.request)
        context["tab"] = tab
        if tab == "discover":
            context["workouts"] = discover_templates(
                self.request.user, self.request.GET
            )
            context["filter_groups"] = _filter_groups(self.request)
            context["has_filters"] = has_discover_filters(self.request.GET)
        elif tab == "programs":
            context["programs"] = Program.objects.filter(is_official=True)
        else:
            context["workouts"] = mine_templates(self.request.user)
            context["today"] = get_todays_workout(self.request.user)
        return context

    def get(self, request: HttpRequest, *args, **kwargs) -> HttpResponse:
        target = request.htmx.target if request.htmx else None
        if target == "workout-page":
            return render(
                request,
                "workouts/partials/page.html",
                self.get_context_data(),
            )
        return super().get(request, *args, **kwargs)


class TemplateCreateView(LoginRequiredMixin, NavMixin, CreateView):
    model = WorkoutTemplate
    form_class = WorkoutTemplateForm
    template_name = "workouts/form.html"
    nav_item = "workouts"

    def form_valid(self, form):
        # Starting a workout never creates a template. The member logs a quick
        # workout under this name and can choose "Save as template" at the end.
        _session, created = start_session(
            self.request.user, name=form.cleaned_data["name"]
        )
        if created:
            messages.success(self.request, _("Workout started."))
        else:
            messages.info(self.request, _("Finish your current workout first."))
        return redirect("workouts:active")


class TemplatePreviewView(LoginRequiredMixin, NavMixin, TemplateView):
    template_name = "workouts/preview.html"
    nav_item = "workouts"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        workout = _visible(self.request.user, self.kwargs["pk"])
        context["workout"] = workout
        context["rows"] = workout.template_exercises.select_related("exercise")
        current = open_session(self.request.user)
        if current is not None and current.template_id != workout.pk:
            context["current_session"] = current
            context["current_done"] = current.sets.filter(
                completed_at__isnull=False
            ).count()
        else:
            context["current_session"] = None
        return context


class TemplateBuilderView(LoginRequiredMixin, NavMixin, TemplateView):
    template_name = "workouts/builder.html"
    nav_item = "workouts"

    def _workout(self) -> WorkoutTemplate:
        if not hasattr(self, "workout"):
            self.workout = _owned(self.request.user, self.kwargs["pk"])
        return self.workout

    def get_context_data(self, **kwargs):
        form = kwargs.pop("form", None)
        context = super().get_context_data(**kwargs)
        workout = self._workout()
        context["workout"] = workout
        context["form"] = form or WorkoutTemplateForm(instance=workout)
        context["exercise_forms"] = _exercise_forms(workout)
        context["saved"] = False
        context["official"] = workout.owner_id is None
        return context

    def post(self, request: HttpRequest, *args, **kwargs) -> HttpResponse:
        workout = self._workout()
        form = WorkoutTemplateForm(request.POST, instance=workout)
        if form.is_valid():
            workout = form.save()
            if not request.htmx:
                messages.success(request, _("Workout saved."))
                return redirect("workouts:edit", pk=workout.pk)
            return render(
                request,
                "workouts/partials/template_form.html",
                {"form": form, "workout": workout, "saved": True},
            )
        if request.htmx:
            return render(
                request,
                "workouts/partials/template_form.html",
                {"form": form, "workout": workout, "saved": False},
            )
        return self.render_to_response(self.get_context_data(form=form))


class TemplateDuplicateView(LoginRequiredMixin, View):
    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        workout = _owned(request.user, pk)
        copy = clone_template(
            template=workout,
            user=request.user,
            name=copied_name(workout.name),
        )
        messages.success(request, _("Workout duplicated."))
        return redirect("workouts:edit", pk=copy.pk)


class TemplateDeleteView(LoginRequiredMixin, View):
    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        workout = _owned(request.user, pk)
        try:
            workout.delete()
        except ProtectedError:
            messages.error(
                request,
                _("This workout is part of a program and cannot be deleted."),
            )
            return redirect("workouts:edit", pk=pk)
        messages.success(request, _("Workout deleted."))
        return redirect("workouts:index")


class TemplateShareView(LoginRequiredMixin, View):
    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        workout = _owned(request.user, pk)
        workout.is_public = not workout.is_public
        workout.save(update_fields=["is_public"])
        if request.htmx:
            return render(
                request,
                "workouts/partials/share_button.html",
                {"template": workout},
            )
        messages.success(
            request,
            _("Workout shared.") if workout.is_public else _("Workout is private."),
        )
        return redirect("workouts:index")


class TemplateStartView(LoginRequiredMixin, View):
    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        workout = _visible(request.user, pk)
        clear_abandoned_session(request.user)
        current = open_session(request.user)
        if current is not None and current.template_id != workout.pk:
            if request.POST.get("replace") != "1":
                messages.info(
                    request,
                    _("Finish or discard your current workout first."),
                )
                return redirect("workouts:preview", pk=workout.pk)
            current.delete()
            messages.info(request, _("Previous workout discarded."))
        _session, created = start_session(request.user, template=workout)
        if created:
            messages.success(request, _("Workout started."))
        return redirect("workouts:active")


class TemplateSaveView(LoginRequiredMixin, View):
    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        workout = _visible(request.user, pk)
        copy = clone_template(template=workout, user=request.user)
        messages.success(request, _("Saved to your workouts."))
        return redirect("workouts:edit", pk=copy.pk)


class TemplateExerciseAddView(LoginRequiredMixin, View):
    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        workout = _owned(request.user, pk)
        try:
            exercise_id = int(request.POST.get("exercise", ""))
        except ValueError as exc:
            raise Http404 from exc
        exercise = get_object_or_404(
            _builder_catalog(request.user, workout),
            pk=exercise_id,
        )
        highest = (
            workout.template_exercises.order_by("-position")
            .values_list("position", flat=True)
            .first()
        )
        TemplateExercise.objects.create(
            template=workout,
            exercise=exercise,
            position=(highest or 0) + 1,
        )
        return _exercise_list(request, workout)


class TemplateReorderView(LoginRequiredMixin, View):
    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        workout = _owned(request.user, pk)
        set_exercise_order(workout, _parse_order(request.POST.get("order", "")))
        return _exercise_list(request, workout)


class ExercisePickerView(LoginRequiredMixin, View):
    def get(self, request: HttpRequest, pk: int) -> HttpResponse:
        workout = _owned(request.user, pk)
        exercises = apply_search(
            _builder_catalog(request.user, workout),
            request.GET.get("q", ""),
        ).order_by("name")[:20]
        return render(
            request,
            "workouts/partials/picker_results.html",
            {"workout": workout, "exercises": exercises},
        )


class TemplateExerciseUpdateView(LoginRequiredMixin, View):
    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        row = get_object_or_404(
            TemplateExercise.objects.select_related("exercise", "template"),
            pk=pk,
        )
        _owned(request.user, row.template_id)
        form = TemplateExerciseForm(request.POST, instance=row, prefix=str(row.pk))
        if form.is_valid():
            form.save()
            form = TemplateExerciseForm(instance=row, prefix=str(row.pk))
        return render(request, "workouts/partials/template_row.html", {"form": form})


class TemplateExerciseDeleteView(LoginRequiredMixin, View):
    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        row = get_object_or_404(
            TemplateExercise.objects.select_related("template"),
            pk=pk,
        )
        workout = _owned(request.user, row.template_id)
        try:
            remove_template_exercise(row)
        except ValidationError:
            # The last exercise stays: a saved workout is never empty.
            pass
        return _exercise_list(request, workout)


class ProgramDetailView(LoginRequiredMixin, NavMixin, TemplateView):
    template_name = "workouts/program.html"
    nav_item = "workouts"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        program = get_object_or_404(Program, pk=self.kwargs["pk"], is_official=True)
        today = get_todays_workout(self.request.user)
        if today and today.enrollment.program_id != program.pk:
            today = None
        labels, weeks = _calendar(program, today)
        context.update(
            {
                "program": program,
                "day_labels": labels,
                "weeks": weeks,
                "today": today,
                "enrollment": UserProgram.objects.filter(
                    user=self.request.user,
                    program=program,
                    status=ProgramStatus.ACTIVE,
                ).first(),
            }
        )
        return context


class ProgramStartView(LoginRequiredMixin, View):
    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        program = get_object_or_404(Program, pk=pk, is_official=True)
        UserProgram.objects.filter(
            user=request.user,
            status=ProgramStatus.ACTIVE,
        ).exclude(program=program).update(status=ProgramStatus.PAUSED)
        start_program(user=request.user, program=program)
        messages.success(request, _("Program started."))
        return redirect("workouts:program", pk=program.pk)
