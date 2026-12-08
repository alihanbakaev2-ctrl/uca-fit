"""History routes. Mounted at /history/."""

from __future__ import annotations

from django.urls import path

from tracking.history import HistoryDeleteView, HistoryDetailView, HistoryListView

app_name = "history"

urlpatterns = [
    path("", HistoryListView.as_view(), name="index"),
    path("<int:pk>/", HistoryDetailView.as_view(), name="detail"),
    path("<int:pk>/delete/", HistoryDeleteView.as_view(), name="delete"),
]
