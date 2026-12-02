"""Progress routes. Mounted at /progress/."""

from __future__ import annotations

from django.urls import path

from tracking.progress import (
    BodyChartView,
    BodyMetricCreateView,
    ExerciseChartView,
    FrequencyChartView,
    MuscleChartView,
    ProgressPhotoCreateView,
    ProgressPhotoDeleteView,
    ProgressPhotoFileView,
    ProgressView,
    RecordListView,
    VolumeChartView,
)

app_name = "tracking"

urlpatterns = [
    path("", ProgressView.as_view(), name="progress"),
    path("charts/frequency/", FrequencyChartView.as_view(), name="chart_frequency"),
    path("charts/volume/", VolumeChartView.as_view(), name="chart_volume"),
    path("charts/muscles/", MuscleChartView.as_view(), name="chart_muscles"),
    path("charts/exercise/", ExerciseChartView.as_view(), name="chart_exercise"),
    path("charts/body/", BodyChartView.as_view(), name="chart_body"),
    path("records/", RecordListView.as_view(), name="records"),
    path("metrics/", BodyMetricCreateView.as_view(), name="metrics"),
    path("photos/", ProgressPhotoCreateView.as_view(), name="photos"),
    path("photos/<int:pk>/", ProgressPhotoFileView.as_view(), name="photo"),
    path(
        "photos/<int:pk>/delete/",
        ProgressPhotoDeleteView.as_view(),
        name="photo_delete",
    ),
]
