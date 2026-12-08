"""Campus gym routes."""

from __future__ import annotations

from django.urls import path

from gym.views import (
    ChallengeJoinView,
    CheckInView,
    CheckOutView,
    CrowdChartView,
    DismissRulesBannerView,
    EntranceCardView,
    EntranceCheckInView,
    GymEquipmentView,
    GymIndexView,
    GymRulesView,
)

app_name = "gym"

urlpatterns = [
    path("", GymIndexView.as_view(), name="index"),
    path("equipment/", GymEquipmentView.as_view(), name="equipment"),
    path("rules/", GymRulesView.as_view(), name="rules"),
    path("rules/dismiss/", DismissRulesBannerView.as_view(), name="rules_dismiss"),
    path("crowd/", CrowdChartView.as_view(), name="crowd_chart"),
    path("check-in/", CheckInView.as_view(), name="check_in"),
    path("check-out/", CheckOutView.as_view(), name="check_out"),
    path("checkin/<str:token>/", EntranceCheckInView.as_view(), name="entrance"),
    path(
        "checkin/<str:token>/card/",
        EntranceCardView.as_view(),
        name="entrance_card",
    ),
    path(
        "challenges/<int:pk>/join/",
        ChallengeJoinView.as_view(),
        name="challenge_join",
    ),
]
