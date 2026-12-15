"""Profile tab and the onboarding wizard."""

from __future__ import annotations

from typing import Any

from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.serializers.json import DjangoJSONEncoder
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views import View
from django.views.generic import TemplateView

from core.choices import ExperienceLevel, Goal
from core.mixins import HtmxTemplateMixin, NavMixin
from tracking.models import BodyMetric
from workouts.services import recommend_program, start_program

from .forms import (
    DeleteAccountForm,
    OnboardingBodyForm,
    OnboardingExperienceForm,
    OnboardingGoalForm,
    OnboardingNameForm,
    OnboardingScheduleForm,
)
from .member_data import delete_member_account, export_member_data
from .models import Profile

SESSION_STEP = "onboarding_step"
RECOMMEND_STEP = 6
FORMS = {
    1: OnboardingNameForm,
    2: OnboardingGoalForm,
    3: OnboardingExperienceForm,
    4: OnboardingScheduleForm,
    5: OnboardingBodyForm,
}


class ProfileView(LoginRequiredMixin, NavMixin, HtmxTemplateMixin, TemplateView):
    """Account shell with language and sign-out."""

    template_name = "accounts/profile.html"
    htmx_template_name = "accounts/partials/profile_content.html"
    nav_item = "profile"


class DownloadDataView(LoginRequiredMixin, View):
    """JSON export of this member's workouts and measurements."""

    def get(self, request: HttpRequest) -> JsonResponse:
        response = JsonResponse(
            export_member_data(request.user),
            encoder=DjangoJSONEncoder,
        )
        response["Content-Disposition"] = 'attachment; filename="uca-fit-data.json"'
        return response


class DeleteAccountView(LoginRequiredMixin, View):
    """Ask for the password, then erase the member and their data."""

    def get(self, request: HttpRequest) -> HttpResponse:
        return render(
            request,
            "accounts/delete_account.html",
            {"form": DeleteAccountForm(request.user)},
        )

    def post(self, request: HttpRequest) -> HttpResponse:
        form = DeleteAccountForm(request.user, request.POST)
        if not form.is_valid():
            return render(request, "accounts/delete_account.html", {"form": form})
        user = request.user
        logout(request)
        delete_member_account(user)
        return redirect("account_login")


class OnboardingView(LoginRequiredMixin, View):
    """Five HTMX steps, then a program recommendation."""

    def dispatch(self, request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponse:
        if request.user.is_authenticated and _completed(request):
            return redirect("core:home")
        return super().dispatch(request, *args, **kwargs)

    def get(self, request: HttpRequest, step: int | None = None) -> HttpResponse:
        stored = _stored_step(request)
        current = stored if step is None else step
        if current < 1 or current > stored:
            return redirect("accounts:onboarding_step", step=stored)
        return self._render(request, current)

    def post(self, request: HttpRequest, step: int | None = None) -> HttpResponse:
        current = step or 1
        if current not in FORMS or current > _stored_step(request):
            return redirect("accounts:onboarding")
        if current == 5 and request.POST.get("skip"):
            return self._advance(request, current)
        form = FORMS[current](request.POST)
        if not form.is_valid():
            return self._render(request, current, form)
        _save_step(request, current, form)
        return self._advance(request, current)

    def _advance(self, request: HttpRequest, step: int) -> HttpResponse:
        nxt = RECOMMEND_STEP if step >= 5 else step + 1
        request.session[SESSION_STEP] = max(_stored_step(request), nxt)
        show = _stored_step(request)
        if request.htmx:
            response = self._render(request, show)
            response["HX-Push-Url"] = reverse("accounts:onboarding_step", args=[show])
            return response
        return redirect("accounts:onboarding_step", step=show)

    def _render(
        self,
        request: HttpRequest,
        step: int,
        form: Any | None = None,
    ) -> HttpResponse:
        profile = request.user.profile
        if form is None and step in FORMS:
            form = FORMS[step](initial=_initial(profile, step))
        program = None
        if step == RECOMMEND_STEP:
            program = recommend_program(
                goal=profile.goal,
                experience=profile.experience,
                days_per_week=profile.days_per_week,
                session_length_min=profile.session_length_min,
            )
        context = {
            "step": step,
            "progress": min(step, 5),
            "form": form,
            "program": program,
            "goal_cards": _cards(Goal.choices, _GOAL_ICONS),
            "experience_cards": _cards(ExperienceLevel.choices, _EXPERIENCE_ICONS),
        }
        if request.htmx:
            return render(request, "accounts/partials/onboarding_wizard.html", context)
        return render(request, "accounts/onboarding.html", context)


class StartProgramView(LoginRequiredMixin, View):
    """Create the recommended enrollment and leave the wizard."""

    def post(self, request: HttpRequest) -> HttpResponse:
        if _stored_step(request) < RECOMMEND_STEP:
            return redirect("accounts:onboarding")
        profile = request.user.profile
        program = recommend_program(
            goal=profile.goal,
            experience=profile.experience,
            days_per_week=profile.days_per_week,
            session_length_min=profile.session_length_min,
        )
        if program is not None:
            start_program(user=request.user, program=program)
            messages.success(
                request,
                _("You started %(name)s.") % {"name": program.name},
            )
        profile.onboarding_completed = True
        profile.save(update_fields=["onboarding_completed"])
        request.session.pop(SESSION_STEP, None)
        return redirect("core:home")


def _completed(request: HttpRequest) -> bool:
    return bool(request.user.profile.onboarding_completed)


def _stored_step(request: HttpRequest) -> int:
    try:
        step = int(request.session.get(SESSION_STEP, 1))
    except (TypeError, ValueError):
        step = 1
    return min(max(step, 1), RECOMMEND_STEP)


def _initial(profile: Profile, step: int) -> dict[str, Any]:
    if step == 1:
        return {
            "full_name": profile.full_name,
            "faculty": profile.faculty,
        }
    if step == 2:
        return {"goal": profile.goal}
    if step == 3:
        return {"experience": profile.experience}
    if step == 4:
        days = profile.days_per_week if 2 <= profile.days_per_week <= 6 else 3
        length = profile.session_length_min
        if length not in {30, 45, 60, 90}:
            length = 60
        return {"days_per_week": days, "session_length_min": length}
    return {"height_cm": profile.height_cm}


def _save_step(request: HttpRequest, step: int, form: Any) -> None:
    profile = request.user.profile
    cleaned = form.cleaned_data
    if step == 1:
        profile.full_name = cleaned["full_name"]
        profile.faculty = cleaned.get("faculty") or ""
        profile.save(update_fields=["full_name", "faculty"])
    elif step == 2:
        profile.goal = cleaned["goal"]
        profile.save(update_fields=["goal"])
    elif step == 3:
        profile.experience = cleaned["experience"]
        profile.save(update_fields=["experience"])
    elif step == 4:
        profile.days_per_week = cleaned["days_per_week"]
        profile.session_length_min = cleaned["session_length_min"]
        profile.save(update_fields=["days_per_week", "session_length_min"])
    elif step == 5:
        if cleaned.get("height_cm"):
            profile.height_cm = cleaned["height_cm"]
            profile.save(update_fields=["height_cm"])
        if cleaned.get("weight_kg"):
            BodyMetric.objects.update_or_create(
                user=request.user,
                date=timezone.localdate(),
                defaults={"weight_kg": cleaned["weight_kg"]},
            )


def _cards(choices, icons: dict[str, str]) -> list[dict[str, str]]:
    return [
        {"value": value, "label": label, "icon": icons.get(value, "")}
        for value, label in choices
    ]


_GOAL_ICONS = {
    "strength": "🏋️",
    "muscle": "💪",
    "fat_loss": "🔥",
    "endurance": "🏃",
    "general": "✨",
}
_EXPERIENCE_ICONS = {
    "beginner": "🌱",
    "intermediate": "📈",
    "advanced": "🏆",
}
