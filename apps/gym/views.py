"""Campus gym pages."""

from __future__ import annotations

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import (
    Http404,
    HttpRequest,
    HttpResponse,
    HttpResponseForbidden,
    JsonResponse,
)
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views import View
from django.views.generic import TemplateView

from achievements.forms import ChallengeJoinForm
from achievements.models import Challenge
from achievements.services import challenge_card, measure_progress
from core.mixins import HtmxTemplateMixin, NavMixin

from .models import GymSettings
from .services import (
    RULES_BANNER_DISMISSED,
    check_in,
    check_out,
    current_visit,
    equipment_page,
    gym_page,
    hourly_checkin_chart,
    token_matches,
    user_can_post_entrance,
)


class GymIndexView(LoginRequiredMixin, NavMixin, HtmxTemplateMixin, TemplateView):
    template_name = "gym/index.html"
    htmx_template_name = "gym/partials/index_content.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(gym_page(self.request.user, session=self.request.session))
        return context


class GymEquipmentView(LoginRequiredMixin, NavMixin, HtmxTemplateMixin, TemplateView):
    """Read-only floor catalog: what's in our gym."""

    template_name = "gym/equipment.html"
    htmx_template_name = "gym/partials/equipment_content.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(equipment_page())
        return context


class GymRulesView(LoginRequiredMixin, NavMixin, HtmxTemplateMixin, TemplateView):
    """Member-facing gym rules from GymSettings."""

    template_name = "gym/rules.html"
    htmx_template_name = "gym/partials/rules_content.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["settings"] = GymSettings.load()
        return context


class DismissRulesBannerView(LoginRequiredMixin, View):
    """Remember that this member dismissed the post-onboarding rules banner."""

    def post(self, request: HttpRequest) -> HttpResponse:
        request.session[RULES_BANNER_DISMISSED] = True
        if request.htmx:
            return HttpResponse("")
        return redirect("gym:index")


class CrowdChartView(LoginRequiredMixin, View):
    def get(self, request: HttpRequest) -> JsonResponse:
        return JsonResponse(hourly_checkin_chart())


class CheckInView(LoginRequiredMixin, View):
    def post(self, request: HttpRequest) -> HttpResponse:
        check_in(request.user)
        messages.success(request, _("Checked in."))
        return _presence_response(request)


class CheckOutView(LoginRequiredMixin, View):
    def post(self, request: HttpRequest) -> HttpResponse:
        check_out(request.user)
        messages.success(request, _("Checked out."))
        return _presence_response(request)


class EntranceCheckInView(LoginRequiredMixin, TemplateView):
    """Page opened from the printed entrance QR."""

    template_name = "gym/entrance.html"

    def dispatch(self, request: HttpRequest, *args, **kwargs) -> HttpResponse:
        if not token_matches(kwargs.get("token", "")):
            raise Http404
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["visit"] = current_visit(self.request.user)
        context["token"] = self.kwargs["token"]
        return context

    def post(self, request: HttpRequest, token: str) -> HttpResponse:
        check_in(request.user)
        messages.success(request, _("Checked in."))
        return redirect("gym:index")


class EntranceCardView(LoginRequiredMixin, TemplateView):
    """Printable entrance card for gym managers."""

    template_name = "gym/entrance_card.html"

    def dispatch(self, request: HttpRequest, *args, **kwargs) -> HttpResponse:
        if not token_matches(kwargs.get("token", "")):
            raise Http404
        if request.user.is_authenticated and not user_can_post_entrance(request.user):
            return HttpResponseForbidden()
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["checkin_url"] = self.request.build_absolute_uri(
            reverse("gym:entrance", args=[self.kwargs["token"]])
        )
        return context


class ChallengeJoinView(LoginRequiredMixin, View):
    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        challenge = get_object_or_404(Challenge, pk=pk)
        today = timezone.localdate()
        if challenge.start_date > today or challenge.end_date < today:
            raise Http404
        existing = challenge.participants.filter(user=request.user).first()
        form = ChallengeJoinForm(request.POST, instance=existing)
        entry = existing
        if form.is_valid():
            entry = form.save(commit=False)
            entry.user = request.user
            entry.challenge = challenge
            entry.progress = measure_progress(request.user, challenge)
            entry.save()
            messages.success(request, _("You joined the challenge."))
            form = None
        card = challenge_card(
            request.user,
            challenge,
            form=form,
            entry=entry,
        )
        if request.htmx:
            return render(request, "gym/partials/challenge_card.html", {"item": card})
        return redirect("gym:index")


def _presence_response(request: HttpRequest) -> HttpResponse:
    if request.htmx:
        return render(
            request,
            "gym/partials/presence.html",
            {
                "visit": current_visit(request.user),
                "can_print_entrance": user_can_post_entrance(request.user),
                "entrance_token": settings.GYM_CHECKIN_TOKEN,
            },
        )
    return redirect("gym:index")
