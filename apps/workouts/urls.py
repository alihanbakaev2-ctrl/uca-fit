"""Workout routes."""

from __future__ import annotations

from django.urls import path

from workouts.active import (
    ActiveWorkoutView,
    AddSessionExerciseView,
    AddSetView,
    DeleteSetView,
    DiscardWorkoutView,
    FinishWorkoutView,
    ReplaceSessionExerciseView,
    SessionNameView,
    SessionOrderView,
    SessionPickerView,
    SetLogView,
    WorkoutSummaryView,
)
from workouts.views import (
    ExercisePickerView,
    ProgramDetailView,
    ProgramStartView,
    TemplateBuilderView,
    TemplateCreateView,
    TemplateDeleteView,
    TemplateDuplicateView,
    TemplateExerciseAddView,
    TemplateExerciseDeleteView,
    TemplateExerciseUpdateView,
    TemplatePreviewView,
    TemplateReorderView,
    TemplateSaveView,
    TemplateShareView,
    TemplateStartView,
    WorkoutIndexView,
)

app_name = "workouts"

urlpatterns = [
    path("", WorkoutIndexView.as_view(), name="index"),
    path("active/", ActiveWorkoutView.as_view(), name="active"),
    path("active/sets/", SetLogView.as_view(), name="log_set"),
    path("active/sets/add/", AddSetView.as_view(), name="add_set"),
    path("active/sets/<int:pk>/delete/", DeleteSetView.as_view(), name="delete_set"),
    path(
        "active/exercises/add/",
        AddSessionExerciseView.as_view(),
        name="add_session_exercise",
    ),
    path(
        "active/exercises/replace/",
        ReplaceSessionExerciseView.as_view(),
        name="replace_exercise",
    ),
    path("active/order/", SessionOrderView.as_view(), name="session_order"),
    path("active/name/", SessionNameView.as_view(), name="session_name"),
    path("active/finish/", FinishWorkoutView.as_view(), name="finish"),
    path("active/discard/", DiscardWorkoutView.as_view(), name="discard"),
    path("active/picker/", SessionPickerView.as_view(), name="session_picker"),
    path("active/summary/<int:pk>/", WorkoutSummaryView.as_view(), name="summary"),
    path("new/", TemplateCreateView.as_view(), name="create"),
    path("programs/<int:pk>/", ProgramDetailView.as_view(), name="program"),
    path("programs/<int:pk>/start/", ProgramStartView.as_view(), name="program_start"),
    path("rows/<int:pk>/", TemplateExerciseUpdateView.as_view(), name="row"),
    path(
        "rows/<int:pk>/delete/",
        TemplateExerciseDeleteView.as_view(),
        name="row_delete",
    ),
    path("<int:pk>/", TemplatePreviewView.as_view(), name="preview"),
    path("<int:pk>/edit/", TemplateBuilderView.as_view(), name="edit"),
    path("<int:pk>/duplicate/", TemplateDuplicateView.as_view(), name="duplicate"),
    path("<int:pk>/delete/", TemplateDeleteView.as_view(), name="delete"),
    path("<int:pk>/share/", TemplateShareView.as_view(), name="share"),
    path("<int:pk>/start/", TemplateStartView.as_view(), name="start"),
    path("<int:pk>/save/", TemplateSaveView.as_view(), name="save"),
    path(
        "<int:pk>/exercises/add/",
        TemplateExerciseAddView.as_view(),
        name="add_exercise",
    ),
    path("<int:pk>/exercises/reorder/", TemplateReorderView.as_view(), name="reorder"),
    path("<int:pk>/picker/", ExercisePickerView.as_view(), name="picker"),
]
