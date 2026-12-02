"""Manager dashboard routes."""

from __future__ import annotations

from django.urls import path

from dashboard.catalog import (
    ExerciseCreateView,
    ExerciseDeactivateView,
    ExerciseDeleteView,
    ExerciseListView,
    ExerciseModerateView,
    ExerciseUpdateView,
    VideoListView,
    VideoUpdateView,
)
from dashboard.content import (
    AnnouncementDeleteView,
    AnnouncementListView,
    AnnouncementPinView,
    ChallengeCreateView,
    ChallengeDeleteView,
    ChallengeListView,
    ChallengeUpdateView,
    ProgramDeleteView,
    ProgramFormView,
    ProgramListView,
    TemplateCreateView,
    TemplateListView,
)
from dashboard.pages import (
    CheckInExportView,
    ClosureDeleteView,
    EntranceFileView,
    EntrancePosterView,
    EquipmentCreateView,
    EquipmentDeleteView,
    EquipmentListView,
    EquipmentUpdateView,
    OverviewView,
    PlateCreateView,
    PlateDeleteView,
    PlateUpdateView,
    SettingsView,
)

app_name = "manage"

urlpatterns = [
    path("", OverviewView.as_view(), name="overview"),
    path("settings/", SettingsView.as_view(), name="settings"),
    path(
        "settings/closures/<int:pk>/delete/",
        ClosureDeleteView.as_view(),
        name="closure_delete",
    ),
    path("equipment/", EquipmentListView.as_view(), name="equipment"),
    path("equipment/new/", EquipmentCreateView.as_view(), name="equipment_new"),
    path("equipment/<int:pk>/", EquipmentUpdateView.as_view(), name="equipment_edit"),
    path(
        "equipment/<int:pk>/delete/",
        EquipmentDeleteView.as_view(),
        name="equipment_delete",
    ),
    path("plates/new/", PlateCreateView.as_view(), name="plate_new"),
    path("plates/<int:pk>/", PlateUpdateView.as_view(), name="plate_edit"),
    path("plates/<int:pk>/delete/", PlateDeleteView.as_view(), name="plate_delete"),
    path("exercises/", ExerciseListView.as_view(), name="exercises"),
    path("exercises/new/", ExerciseCreateView.as_view(), name="exercise_new"),
    path("exercises/<int:pk>/", ExerciseUpdateView.as_view(), name="exercise_edit"),
    path(
        "exercises/<int:pk>/deactivate/",
        ExerciseDeactivateView.as_view(),
        name="exercise_deactivate",
    ),
    path(
        "exercises/<int:pk>/delete/",
        ExerciseDeleteView.as_view(),
        name="exercise_delete",
    ),
    path(
        "exercises/<int:pk>/moderate/",
        ExerciseModerateView.as_view(),
        name="exercise_moderate",
    ),
    path("videos/", VideoListView.as_view(), name="videos"),
    path("videos/<int:pk>/", VideoUpdateView.as_view(), name="video"),
    path("templates/", TemplateListView.as_view(), name="templates"),
    path("templates/new/", TemplateCreateView.as_view(), name="template_new"),
    path("programs/", ProgramListView.as_view(), name="programs"),
    path("programs/new/", ProgramFormView.as_view(), name="program_new"),
    path("programs/<int:pk>/", ProgramFormView.as_view(), name="program_edit"),
    path(
        "programs/<int:pk>/delete/",
        ProgramDeleteView.as_view(),
        name="program_delete",
    ),
    path("announcements/", AnnouncementListView.as_view(), name="announcements"),
    path(
        "announcements/<int:pk>/pin/",
        AnnouncementPinView.as_view(),
        name="announcement_pin",
    ),
    path(
        "announcements/<int:pk>/delete/",
        AnnouncementDeleteView.as_view(),
        name="announcement_delete",
    ),
    path("challenges/", ChallengeListView.as_view(), name="challenges"),
    path("challenges/new/", ChallengeCreateView.as_view(), name="challenge_new"),
    path("challenges/<int:pk>/", ChallengeUpdateView.as_view(), name="challenge_edit"),
    path(
        "challenges/<int:pk>/delete/",
        ChallengeDeleteView.as_view(),
        name="challenge_delete",
    ),
    path("entrance/", EntrancePosterView.as_view(), name="entrance"),
    path(
        "entrance/poster.png",
        EntranceFileView.as_view(kind="png"),
        name="poster_png",
    ),
    path(
        "entrance/poster.pdf",
        EntranceFileView.as_view(kind="pdf"),
        name="poster_pdf",
    ),
    path("check-ins.csv", CheckInExportView.as_view(), name="checkins"),
]
