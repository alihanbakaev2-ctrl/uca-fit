"""Official exercises, suggestions, and demo videos."""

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
from exercises.models import (
    DemoKind,
    DemoSource,
    EquipmentType,
    Exercise,
    ExerciseStatus,
)
from exercises.progress import lines

from .forms import ManagerExerciseForm, VideoUploadForm

DEMO_VIDEO_FIELDS = [
    "video_file",
    "demo_kind",
    "demo_source",
    "demo_license",
    "demo_author",
    "demo_origin_url",
]

GUIDANCE = _(
    "Film in portrait, 10–20 seconds, mp4 or webm, under 30 MB. "
    "The service worker does not cache these files."
)


def official_exercises():
    return Exercise.objects.filter(
        is_custom=False,
        status=ExerciseStatus.OFFICIAL,
    )


def video_coverage() -> dict[str, int]:
    rows = official_exercises()
    total = rows.count()
    ready = rows.exclude(video_file="").count()
    return {"ready": ready, "total": total}


def cover_coverage() -> dict[str, int]:
    rows = official_exercises()
    own = rows.filter(cover_is_reference=False).exclude(cover="").count()
    reference = rows.filter(cover_is_reference=True).exclude(cover="").count()
    missing = rows.filter(cover="").count()
    return {
        "own": own,
        "reference": reference,
        "missing": missing,
        "total": rows.count(),
    }


def _apply_text(form: ManagerExerciseForm, exercise: Exercise) -> None:
    exercise.equipment_type = form.cleaned_data.get("equipment_type") or "bodyweight"
    exercise.instructions = lines(form.cleaned_data.get("instructions_text") or "")
    exercise.tips = lines(form.cleaned_data.get("tips_text") or "")


class ExerciseListView(GymManagerRequiredMixin, TemplateView):
    template_name = "manage/exercises.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        equipment = self.request.GET.get("equipment", "")
        status = self.request.GET.get("status", "")
        rows = Exercise.objects.all()
        if equipment in EquipmentType.values:
            rows = rows.filter(equipment_type=equipment)
        if status in ExerciseStatus.values:
            rows = rows.filter(status=status)
        context["exercises"] = rows.order_by("name")
        context["equipment"] = equipment
        context["status"] = status
        context["equipment_choices"] = EquipmentType.choices
        context["status_choices"] = ExerciseStatus.choices
        context["pending_count"] = Exercise.objects.filter(
            status=ExerciseStatus.PENDING
        ).count()
        return context


class ExerciseCreateView(GymManagerRequiredMixin, FormView):
    template_name = "manage/exercise_form.html"
    form_class = ManagerExerciseForm

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["heading"] = _("New exercise")
        return context

    def form_valid(self, form: ManagerExerciseForm) -> HttpResponse:
        exercise = form.save(commit=False)
        exercise.is_custom = False
        exercise.status = ExerciseStatus.OFFICIAL
        exercise.created_by = self.request.user
        _apply_text(form, exercise)
        exercise.save()
        form.apply_gear(exercise)
        messages.success(self.request, _("Exercise saved."))
        return redirect("manage:exercises")


class ExerciseUpdateView(GymManagerRequiredMixin, UpdateView):
    model = Exercise
    form_class = ManagerExerciseForm
    template_name = "manage/exercise_form.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["heading"] = self.object.name
        return context

    def form_valid(self, form: ManagerExerciseForm) -> HttpResponse:
        exercise = form.save(commit=False)
        _apply_text(form, exercise)
        exercise.save()
        form.apply_gear(exercise)
        messages.success(self.request, _("Exercise saved."))
        return redirect("manage:exercises")


class ExerciseDeactivateView(GymManagerRequiredMixin, View):
    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        exercise = get_object_or_404(Exercise, pk=pk)
        exercise.is_active = False
        exercise.save(update_fields=["is_active"])
        messages.success(request, _("Exercise deactivated."))
        return redirect("manage:exercises")


class ExerciseDeleteView(GymManagerRequiredMixin, View):
    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        exercise = get_object_or_404(Exercise, pk=pk)
        if exercise.session_sets.exists():
            messages.error(
                request,
                _("This exercise has logged sets, so it cannot be deleted."),
            )
            return redirect("manage:exercise_edit", pk=exercise.pk)
        try:
            exercise.delete()
        except ProtectedError:
            messages.error(
                request,
                _("This exercise is used by a template, so it cannot be deleted."),
            )
            return redirect("manage:exercise_edit", pk=exercise.pk)
        messages.success(request, _("Exercise deleted."))
        return redirect("manage:exercises")


class ExerciseModerateView(GymManagerRequiredMixin, View):
    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        exercise = get_object_or_404(Exercise, pk=pk)
        action = request.POST.get("action")
        if action == "approve":
            exercise.status = ExerciseStatus.OFFICIAL
            exercise.is_custom = False
            exercise.is_active = True
            exercise.save(update_fields=["status", "is_custom", "is_active"])
            messages.success(request, _("Exercise approved."))
        elif action == "reject":
            exercise.status = ExerciseStatus.REJECTED
            exercise.save(update_fields=["status"])
            messages.success(request, _("Exercise rejected."))
        return redirect("manage:exercises")


class VideoListView(GymManagerRequiredMixin, TemplateView):
    template_name = "manage/videos.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["exercises"] = official_exercises().order_by("name")
        context["coverage"] = video_coverage()
        context["cover_coverage"] = cover_coverage()
        context["guidance"] = GUIDANCE
        return context


class VideoUpdateView(GymManagerRequiredMixin, View):
    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        exercise = get_object_or_404(official_exercises(), pk=pk)
        if request.POST.get("action") == "delete":
            # Library clips are shared between exercises: only delete own files.
            if exercise.video_file and exercise.demo_is_own:
                exercise.video_file.delete(save=False)
            exercise.video_file = ""
            exercise.demo_kind = ""
            exercise.demo_source = ""
            exercise.demo_license = ""
            exercise.demo_author = ""
            exercise.demo_origin_url = ""
            exercise.save(update_fields=DEMO_VIDEO_FIELDS)
            messages.success(request, _("Video removed."))
            return redirect("manage:videos")
        form = VideoUploadForm(request.POST, request.FILES)
        if not form.is_valid():
            detail = " ".join(
                str(error) for errors in form.errors.values() for error in errors
            )
            messages.error(request, detail or _("Upload an mp4 or webm video."))
            return redirect("manage:videos")
        previous_is_own = exercise.demo_is_own
        previous = exercise.video_file.name if exercise.video_file else ""
        exercise.video_file = form.cleaned_data["video_file"]
        exercise.demo_kind = DemoKind.VIDEO
        exercise.demo_source = DemoSource.OWN
        exercise.demo_license = ""
        exercise.demo_author = ""
        exercise.demo_origin_url = ""
        with transaction.atomic():
            exercise.save(update_fields=DEMO_VIDEO_FIELDS)
        if previous and previous_is_own and previous != exercise.video_file.name:
            try:
                exercise.video_file.storage.delete(previous)
            except OSError:
                pass
        messages.success(request, _("Video saved."))
        return redirect(f"{reverse('manage:videos')}#exercise-{exercise.pk}")
