"""In-progress workout logger."""

from __future__ import annotations

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.http import Http404, HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views import View
from django.views.generic import TemplateView

from core.mixins import HtmxTemplateMixin, NavMixin
from exercises.queries import apply_search, visible_exercises
from tracking.logger import (
    _plate_label,
    add_exercise,
    add_set,
    finish_session,
    open_session,
    remove_set,
    replace_exercise,
    save_order,
    session_plan,
    start_session,
    summary,
    upsert_set,
)
from tracking.models import SessionSet, WorkoutSession


def _require_open(user) -> WorkoutSession:
    session = open_session(user)
    if session is None:
        raise Http404
    return session


def _logger_urls() -> dict[str, str]:
    return {
        "sets": reverse("workouts:log_set"),
        "add_set": reverse("workouts:add_set"),
        "delete_set": reverse("workouts:delete_set", args=[0]),
        "add_exercise": reverse("workouts:add_session_exercise"),
        "replace": reverse("workouts:replace_exercise"),
        "order": reverse("workouts:session_order"),
        "name": reverse("workouts:session_name"),
        "finish": reverse("workouts:finish"),
        "discard": reverse("workouts:discard"),
    }


def _wants_json(request: HttpRequest) -> bool:
    accept = request.headers.get("Accept", "")
    return "application/json" in accept


def _saved_set(session: WorkoutSession, row: SessionSet) -> JsonResponse:
    row.refresh_from_db()
    session.refresh_from_db()
    return JsonResponse(
        {
            "ok": True,
            "id": row.pk,
            "set_number": row.set_number,
            "is_pr": row.is_pr,
            "volume": str(session.total_volume_kg),
            "weight": "" if row.weight_kg is None else str(row.weight_kg),
            "bar_weight_kg": (
                "" if row.bar_weight_kg is None else str(row.bar_weight_kg)
            ),
            "plates": row.plates or [],
            "notice": row.load_notice,
            "plate_label": _plate_label(row.plates),
        }
    )


class ActiveWorkoutView(LoginRequiredMixin, NavMixin, HtmxTemplateMixin, TemplateView):
    """Start gate, or the logger when a session is already open."""

    nav_item = "workouts"

    def get_template_names(self) -> list[str]:
        htmx = getattr(self.request, "htmx", False)
        if open_session(self.request.user) is not None:
            name = "workouts/partials/logger.html" if htmx else "workouts/logger.html"
        else:
            name = (
                "workouts/partials/active_content.html"
                if htmx
                else "workouts/active.html"
            )
        return [name]

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        session = open_session(self.request.user)
        context["session"] = session
        context["has_history"] = WorkoutSession.objects.filter(
            user=self.request.user,
            ended_at__isnull=False,
        ).exists()
        if session is not None:
            plan = session_plan(session)
            plan["urls"] = _logger_urls()
            plan["labels"] = {
                "pr": _("Personal record"),
                "offline": _(
                    "Saved on this phone. It will upload when you are back online."
                ),
                "discard": _("Discard this workout? Logged sets will be deleted."),
            }
            context["plan"] = plan
        return context

    def post(self, request: HttpRequest) -> HttpResponse:
        repeat = request.POST.get("mode") == "repeat"
        _session, created = start_session(request.user, repeat=repeat)
        if created:
            messages.success(request, _("Workout started."))
        else:
            messages.info(request, _("Finish your current workout first."))
        return redirect("workouts:active")


class SetLogView(LoginRequiredMixin, View):
    def post(self, request: HttpRequest) -> HttpResponse:
        session = _require_open(request.user)
        exercise = _posted_exercise(request)
        if exercise is None:
            return JsonResponse({"ok": False}, status=400)
        try:
            row = upsert_set(session, exercise, request.POST)
        except (ValueError, SessionSet.DoesNotExist, ValidationError, IntegrityError):
            return JsonResponse({"ok": False}, status=400)
        return _saved_set(session, row)


class AddSetView(LoginRequiredMixin, View):
    def post(self, request: HttpRequest) -> HttpResponse:
        session = _require_open(request.user)
        exercise = _posted_exercise(request)
        if exercise is None or not session.sets.filter(exercise=exercise).exists():
            return JsonResponse({"ok": False}, status=400)
        row = add_set(session, exercise.pk)
        return _saved_set(session, row)


class DeleteSetView(LoginRequiredMixin, View):
    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        session = _require_open(request.user)
        row = get_object_or_404(SessionSet, pk=pk, session=session)
        force = request.POST.get("force") == "1"
        try:
            remove_set(row, force=force)
        except ValueError:
            return JsonResponse({"ok": False}, status=400)
        session.refresh_from_db()
        return JsonResponse({"ok": True, "volume": str(session.total_volume_kg)})


class AddSessionExerciseView(LoginRequiredMixin, View):
    def post(self, request: HttpRequest) -> HttpResponse:
        session = _require_open(request.user)
        exercise = _posted_exercise(request)
        if exercise is None:
            return JsonResponse({"ok": False}, status=400)
        row = add_exercise(session, exercise)
        row.refresh_from_db()
        return JsonResponse({"ok": True, "plan": session_plan(session)})


class ReplaceSessionExerciseView(LoginRequiredMixin, View):
    def post(self, request: HttpRequest) -> HttpResponse:
        session = _require_open(request.user)
        exercise = _posted_exercise(request)
        try:
            source_id = int(request.POST.get("from", ""))
        except ValueError:
            return JsonResponse({"ok": False}, status=400)
        if exercise is None or not session.sets.filter(exercise_id=source_id).exists():
            return JsonResponse({"ok": False}, status=400)
        replace_exercise(session, source_id, exercise)
        return JsonResponse({"ok": True, "plan": session_plan(session)})


class SessionOrderView(LoginRequiredMixin, View):
    def post(self, request: HttpRequest) -> HttpResponse:
        session = _require_open(request.user)
        ids = []
        for part in request.POST.get("order", "").split(","):
            if part.strip().isdigit():
                ids.append(int(part))
        save_order(session, ids)
        return JsonResponse({"ok": True})


class SessionNameView(LoginRequiredMixin, View):
    def post(self, request: HttpRequest) -> HttpResponse:
        session = _require_open(request.user)
        name = request.POST.get("name", "").strip()[:160]
        if not name:
            return JsonResponse({"ok": False}, status=400)
        session.name = name
        session.save(update_fields=["name"])
        return JsonResponse({"ok": True, "name": session.name})


class FinishWorkoutView(LoginRequiredMixin, NavMixin, TemplateView):
    template_name = "workouts/finish.html"
    nav_item = "workouts"

    def dispatch(self, request: HttpRequest, *args, **kwargs) -> HttpResponse:
        if not request.user.is_authenticated:
            return super().dispatch(request, *args, **kwargs)
        self.session = open_session(request.user)
        if self.session is None:
            return redirect("workouts:active")
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["session"] = self.session
        context["summary"] = summary(self.session)
        return context

    def post(self, request: HttpRequest) -> HttpResponse:
        notes = request.POST.get("notes", "")
        save_template = request.POST.get("save_template") in {"1", "on", "true"}
        created = finish_session(
            self.session,
            notes=notes,
            save_template=save_template,
        )
        if created is not None:
            messages.success(request, _("Saved as a template."))
        messages.success(request, _("Workout saved."))
        url = reverse("workouts:summary", kwargs={"pk": self.session.pk})
        if _wants_json(request):
            return JsonResponse({"ok": True, "url": url})
        return redirect(url)


class DiscardWorkoutView(LoginRequiredMixin, View):
    def post(self, request: HttpRequest) -> HttpResponse:
        session = _require_open(request.user)
        session.delete()
        messages.info(request, _("Workout discarded."))
        return redirect("workouts:index")


class WorkoutSummaryView(LoginRequiredMixin, NavMixin, TemplateView):
    template_name = "workouts/summary.html"
    nav_item = "workouts"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        session = get_object_or_404(
            WorkoutSession,
            pk=self.kwargs["pk"],
            user=self.request.user,
        )
        context["session"] = session
        context["summary"] = summary(session)
        return context


class SessionPickerView(LoginRequiredMixin, View):
    def get(self, request: HttpRequest) -> HttpResponse:
        _require_open(request.user)
        exercises = apply_search(
            visible_exercises(request.user),
            request.GET.get("q", ""),
        ).order_by("name")[:20]
        return render(
            request,
            "workouts/partials/session_picker_results.html",
            {"exercises": exercises},
        )


def _posted_exercise(request: HttpRequest):
    try:
        exercise_id = int(request.POST.get("exercise", ""))
    except ValueError:
        return None
    return visible_exercises(request.user).filter(pk=exercise_id).first()
