"""Exercise routes."""

from __future__ import annotations

from django.urls import path

from exercises.views import (
    AddToWorkoutView,
    ExerciseCreateView,
    ExerciseDetailView,
    ExerciseIndexView,
    FavoriteListView,
    FavoriteToggleView,
    SuggestExerciseView,
)

app_name = "exercises"

urlpatterns = [
    path("", ExerciseIndexView.as_view(), name="index"),
    path("favorites/", FavoriteListView.as_view(), name="favorites"),
    path("new/", ExerciseCreateView.as_view(), name="create"),
    path("<str:slug>/favorite/", FavoriteToggleView.as_view(), name="favorite"),
    path("<str:slug>/suggest/", SuggestExerciseView.as_view(), name="suggest"),
    path("<str:slug>/add/", AddToWorkoutView.as_view(), name="add"),
    path("<str:slug>/", ExerciseDetailView.as_view(), name="detail"),
]
