"""History routes. Mounted at /history/."""

from __future__ import annotations

from django.urls import path

from tracking.history import (
    HistoryDeleteView,
    HistoryDetailView,
    HistoryEditView,
    HistoryListView,
)

app_name = "history"

urlpatterns = [
    path("", HistoryListView.as_view(), name="index"),
    path("<int:pk>/", HistoryDetailView.as_view(), name="detail"),
    path("<int:pk>/edit/", HistoryEditView.as_view(), name="edit"),
    path("<int:pk>/delete/", HistoryDeleteView.as_view(), name="delete"),
]
