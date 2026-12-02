"""Progress charts, records, body metrics, and private photos."""

from __future__ import annotations

import mimetypes

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import FileResponse, HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views import View
from django.views.generic import TemplateView

from core.mixins import HtmxTemplateMixin, NavMixin
from exercises.queries import visible_exercises

from .forms import BodyMetricForm, ProgressPhotoForm
from .models import BodyMetric, ProgressPhoto
from .services import (
    RANGE_KEYS,
    body_trend,
    exercise_trend,
    heatmap,
    logged_exercises,
    muscle_distribution,
    overview,
    personal_records,
    range_window,
    weekly_frequency,
    weekly_volume,
)


def selected_range(request: HttpRequest) -> str:
    key = request.GET.get("range", "3m")
    if key not in RANGE_KEYS:
        return "3m"
    return key


class ProgressView(LoginRequiredMixin, NavMixin, HtmxTemplateMixin, TemplateView):
    template_name = "tracking/index.html"
    htmx_template_name = "tracking/partials/index_content.html"
    nav_item = "progress"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        key = selected_range(self.request)
        start, end = range_window(key)
        user = self.request.user
        today = timezone.localdate()
        metric = BodyMetric.objects.filter(user=user, date=today).first()
        context.update(
            {
                "range_key": key,
                "ranges": (
                    ("4w", _("4 weeks")),
                    ("3m", _("3 months")),
                    ("6m", _("6 months")),
                    ("1y", _("1 year")),
                    ("all", _("All")),
                ),
                "overview": overview(user, today=today),
                "heatmap": heatmap(user, start=start, end=end),
                "records": personal_records(user),
                "exercises": logged_exercises(user),
                "selected_exercise": self.request.GET.get("exercise", ""),
                "metric_form": BodyMetricForm(instance=metric, initial={"date": today}),
                "photo_form": ProgressPhotoForm(initial={"date": today}),
                "photos": ProgressPhoto.objects.filter(user=user),
                "metrics": BodyMetric.objects.filter(user=user),
            }
        )
        return context


class FrequencyChartView(LoginRequiredMixin, View):
    def get(self, request: HttpRequest) -> JsonResponse:
        start, end = range_window(selected_range(request))
        return JsonResponse(weekly_frequency(request.user, start=start, end=end))


class VolumeChartView(LoginRequiredMixin, View):
    def get(self, request: HttpRequest) -> JsonResponse:
        start, end = range_window(selected_range(request))
        return JsonResponse(weekly_volume(request.user, start=start, end=end))


class MuscleChartView(LoginRequiredMixin, View):
    def get(self, request: HttpRequest) -> JsonResponse:
        return JsonResponse(muscle_distribution(request.user))


class ExerciseChartView(LoginRequiredMixin, View):
    def get(self, request: HttpRequest) -> HttpResponse:
        exercise = _selected_exercise(request)
        start, end = range_window(selected_range(request))
        if exercise is None:
            payload = exercise_trend(request.user, 0, start=start, end=end)
        else:
            payload = exercise_trend(request.user, exercise.pk, start=start, end=end)
        if request.headers.get("HX-Request"):
            return render(
                request,
                "tracking/partials/exercise_chart.html",
                {
                    "exercises": logged_exercises(request.user),
                    "selected_exercise": "" if exercise is None else str(exercise.pk),
                    "range_key": selected_range(request),
                },
            )
        return JsonResponse(payload)


class BodyChartView(LoginRequiredMixin, View):
    def get(self, request: HttpRequest) -> JsonResponse:
        return JsonResponse(body_trend(request.user))


class RecordListView(LoginRequiredMixin, View):
    def get(self, request: HttpRequest) -> HttpResponse:
        return render(
            request,
            "tracking/partials/records.html",
            {"records": personal_records(request.user, request.GET.get("q", ""))},
        )


class BodyMetricCreateView(LoginRequiredMixin, View):
    def post(self, request: HttpRequest) -> HttpResponse:
        form = BodyMetricForm(request.POST)
        if form.is_valid():
            metric, _created = BodyMetric.objects.get_or_create(
                user=request.user,
                date=form.cleaned_data["date"],
            )
            for field in form.Meta.fields:
                if field == "date":
                    continue
                value = form.cleaned_data.get(field)
                if value is not None:
                    setattr(metric, field, value)
            metric.save()
            messages.success(request, _("Measurement saved."))
        else:
            messages.error(request, _("Check the measurement and try again."))
        return redirect("tracking:progress")


class ProgressPhotoCreateView(LoginRequiredMixin, View):
    def post(self, request: HttpRequest) -> HttpResponse:
        form = ProgressPhotoForm(request.POST, request.FILES)
        if form.is_valid():
            photo = form.save(commit=False)
            photo.user = request.user
            photo.save()
            messages.success(request, _("Photo saved."))
        else:
            messages.error(request, _("Choose a photo and try again."))
        return redirect("tracking:progress")


class ProgressPhotoFileView(LoginRequiredMixin, View):
    def get(self, request: HttpRequest, pk: int) -> FileResponse:
        photo = get_object_or_404(ProgressPhoto, pk=pk, user=request.user)
        content_type = mimetypes.guess_type(photo.image.name)[0] or "image/jpeg"
        response = FileResponse(photo.image.open("rb"), content_type=content_type)
        response["Cache-Control"] = "private, max-age=3600"
        response["X-Content-Type-Options"] = "nosniff"
        return response


class ProgressPhotoDeleteView(LoginRequiredMixin, View):
    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        photo = get_object_or_404(ProgressPhoto, pk=pk, user=request.user)
        photo.delete()
        messages.info(request, _("Photo deleted."))
        return redirect("tracking:progress")


def _selected_exercise(request: HttpRequest):
    raw = request.GET.get("exercise", "")
    if not str(raw).isdigit():
        return None
    return (
        visible_exercises(request.user)
        .filter(pk=int(raw), session_sets__session__user=request.user)
        .distinct()
        .first()
    )
