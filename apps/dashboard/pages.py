"""Overview, gym settings, equipment, check-in export, and the entrance poster."""

from __future__ import annotations

import csv
import json
from datetime import time

from django.contrib import messages
from django.forms import modelformset_factory
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views import View
from django.views.generic import FormView, TemplateView, UpdateView

from accounts.permissions import GymManagerRequiredMixin
from gym.models import (
    CheckIn,
    GymEquipment,
    GymHours,
    GymSettings,
    PlateInventory,
    SpecialClosure,
)
from gym.services import token_matches

from .forms import (
    GymEquipmentForm,
    GymHoursForm,
    GymSettingsForm,
    PlateInventoryForm,
    SpecialClosureForm,
)
from .poster import poster_pdf, poster_png
from .services import overview

HoursFormSet = modelformset_factory(
    GymHours,
    form=GymHoursForm,
    extra=0,
    can_delete=False,
)


def _stamp(moment) -> str:
    if moment is None:
        return ""
    return timezone.localtime(moment).strftime("%Y-%m-%d %H:%M")


def _hours():
    for day in range(7):
        GymHours.objects.get_or_create(
            day_of_week=day,
            defaults={
                "open_time": time(7, 0),
                "close_time": time(22, 0),
                "is_closed": False,
            },
        )
    return GymHours.objects.order_by("day_of_week")


class OverviewView(GymManagerRequiredMixin, TemplateView):
    template_name = "manage/overview.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        data = overview()
        context.update(data)
        context["peak_chart"] = json.dumps(data["peak_chart"])
        return context


class SettingsView(GymManagerRequiredMixin, TemplateView):
    template_name = "manage/settings.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        settings_form = kwargs.get("form") or GymSettingsForm(
            instance=GymSettings.load()
        )
        context["form"] = settings_form
        context["hours"] = kwargs.get("hours") or HoursFormSet(queryset=_hours())
        context["closure_form"] = kwargs.get("closure_form") or SpecialClosureForm()
        context["closures"] = SpecialClosure.objects.all()
        return context

    def post(self, request: HttpRequest) -> HttpResponse:
        if "save-settings" in request.POST:
            form = GymSettingsForm(request.POST, instance=GymSettings.load())
            if form.is_valid():
                form.save()
                messages.success(request, _("Gym settings saved."))
                return redirect("manage:settings")
            return self.render_to_response(self.get_context_data(form=form))
        if "save-hours" in request.POST:
            hours = HoursFormSet(request.POST, queryset=_hours())
            if hours.is_valid():
                hours.save()
                messages.success(request, _("Hours saved."))
                return redirect("manage:settings")
            return self.render_to_response(self.get_context_data(hours=hours))
        closure_form = SpecialClosureForm(request.POST)
        if closure_form.is_valid():
            closure_form.save()
            messages.success(request, _("Special closure saved."))
            return redirect("manage:settings")
        return self.render_to_response(self.get_context_data(closure_form=closure_form))


class ClosureDeleteView(GymManagerRequiredMixin, View):
    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        get_object_or_404(SpecialClosure, pk=pk).delete()
        messages.success(request, _("Special closure removed."))
        return redirect("manage:settings")


class EquipmentListView(GymManagerRequiredMixin, TemplateView):
    template_name = "manage/equipment.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["equipment"] = GymEquipment.objects.all()
        context["plates"] = PlateInventory.objects.all()
        return context


class EquipmentCreateView(GymManagerRequiredMixin, FormView):
    template_name = "manage/form.html"
    form_class = GymEquipmentForm

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["heading"] = _("New equipment")
        context["back_url"] = reverse("manage:equipment")
        return context

    def form_valid(self, form):
        form.save()
        messages.success(self.request, _("Equipment saved. The logger uses this list."))
        return redirect("manage:equipment")


class EquipmentUpdateView(GymManagerRequiredMixin, UpdateView):
    model = GymEquipment
    form_class = GymEquipmentForm
    template_name = "manage/form.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["heading"] = self.object.name
        context["back_url"] = reverse("manage:equipment")
        return context

    def form_valid(self, form):
        form.save()
        messages.success(self.request, _("Equipment saved. The logger uses this list."))
        return redirect("manage:equipment")


class EquipmentDeleteView(GymManagerRequiredMixin, View):
    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        get_object_or_404(GymEquipment, pk=pk).delete()
        messages.success(request, _("Equipment removed."))
        return redirect("manage:equipment")


class PlateCreateView(GymManagerRequiredMixin, FormView):
    template_name = "manage/form.html"
    form_class = PlateInventoryForm

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["heading"] = _("Add plates")
        context["back_url"] = reverse("manage:equipment")
        return context

    def form_valid(self, form):
        form.save()
        messages.success(self.request, _("Plates saved. The logger uses this pool."))
        return redirect("manage:equipment")


class PlateUpdateView(GymManagerRequiredMixin, UpdateView):
    model = PlateInventory
    form_class = PlateInventoryForm
    template_name = "manage/form.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["heading"] = _("Edit plates")
        context["back_url"] = reverse("manage:equipment")
        return context

    def form_valid(self, form):
        form.save()
        messages.success(self.request, _("Plates saved. The logger uses this pool."))
        return redirect("manage:equipment")


class PlateDeleteView(GymManagerRequiredMixin, View):
    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        get_object_or_404(PlateInventory, pk=pk).delete()
        messages.success(request, _("Plates removed."))
        return redirect("manage:equipment")


class CheckInExportView(GymManagerRequiredMixin, View):
    def get(self, request: HttpRequest) -> HttpResponse:
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="check-ins.csv"'
        writer = csv.writer(response)
        writer.writerow(["email", "checked_in_at", "checked_out_at"])
        for row in CheckIn.objects.select_related("user").iterator():
            writer.writerow(
                [
                    row.user.email,
                    timezone.localtime(row.checked_in_at).strftime("%Y-%m-%d %H:%M"),
                    _stamp(row.checked_out_at),
                ]
            )
        return response


def _checkin_url(request: HttpRequest) -> str:
    from django.conf import settings

    token = str(getattr(settings, "GYM_CHECKIN_TOKEN", "") or "")
    if not token_matches(token):
        return ""
    return request.build_absolute_uri(reverse("gym:entrance", args=[token]))


class EntrancePosterView(GymManagerRequiredMixin, TemplateView):
    template_name = "manage/entrance.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["checkin_url"] = _checkin_url(self.request)
        return context


class EntranceFileView(GymManagerRequiredMixin, View):
    kind = "png"

    def get(self, request: HttpRequest) -> HttpResponse:
        url = _checkin_url(request)
        if not url:
            messages.error(request, _("The check-in token is not set."))
            return redirect("manage:entrance")
        title = GymSettings.load().name
        if self.kind == "pdf":
            payload = poster_pdf(url, title)
            content_type = "application/pdf"
            filename = "uca-fit-entrance.pdf"
        else:
            payload = poster_png(url, title)
            content_type = "image/png"
            filename = "uca-fit-entrance.png"
        response = HttpResponse(payload, content_type=content_type)
        response["Content-Disposition"] = f'inline; filename="{filename}"'
        return response
