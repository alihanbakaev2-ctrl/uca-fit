"""Forms for history edits, body metrics, and progress photos."""

from __future__ import annotations

from django import forms
from django.utils.translation import gettext_lazy as _

from .models import BodyMetric, ProgressPhoto, SessionSet, WorkoutSession


class SessionEditForm(forms.ModelForm):
    class Meta:
        model = WorkoutSession
        fields = ["name", "notes"]
        labels = {
            "name": _("Session name"),
            "notes": _("Notes"),
        }
        widgets = {
            "name": forms.TextInput(attrs={"class": "input"}),
            "notes": forms.Textarea(attrs={"class": "input min-h-28", "rows": 4}),
        }


class SetEditForm(forms.ModelForm):
    class Meta:
        model = SessionSet
        fields = ["weight_kg", "reps", "rpe", "is_warmup"]
        labels = {
            "weight_kg": _("kg"),
            "reps": _("Reps"),
            "rpe": _("RPE"),
            "is_warmup": _("Warm-up"),
        }
        widgets = {
            "weight_kg": forms.NumberInput(
                attrs={"class": "input", "inputmode": "decimal", "step": "0.5"}
            ),
            "reps": forms.NumberInput(
                attrs={"class": "input", "inputmode": "numeric", "step": "1"}
            ),
            "rpe": forms.NumberInput(
                attrs={"class": "input", "inputmode": "decimal", "step": "0.5"}
            ),
        }


class BodyMetricForm(forms.ModelForm):
    class Meta:
        model = BodyMetric
        fields = [
            "date",
            "weight_kg",
            "body_fat_pct",
            "chest_cm",
            "waist_cm",
            "hips_cm",
            "arm_cm",
            "thigh_cm",
        ]
        widgets = {
            "date": forms.DateInput(
                attrs={"class": "input", "type": "date"},
                format="%Y-%m-%d",
            ),
            "weight_kg": forms.NumberInput(
                attrs={"class": "input", "inputmode": "decimal", "step": "0.1"}
            ),
            "body_fat_pct": forms.NumberInput(
                attrs={"class": "input", "inputmode": "decimal", "step": "0.1"}
            ),
            "chest_cm": forms.NumberInput(
                attrs={"class": "input", "inputmode": "decimal", "step": "0.1"}
            ),
            "waist_cm": forms.NumberInput(
                attrs={"class": "input", "inputmode": "decimal", "step": "0.1"}
            ),
            "hips_cm": forms.NumberInput(
                attrs={"class": "input", "inputmode": "decimal", "step": "0.1"}
            ),
            "arm_cm": forms.NumberInput(
                attrs={"class": "input", "inputmode": "decimal", "step": "0.1"}
            ),
            "thigh_cm": forms.NumberInput(
                attrs={"class": "input", "inputmode": "decimal", "step": "0.1"}
            ),
        }

    def clean(self):
        cleaned = super().clean()
        measured = [
            cleaned.get("weight_kg"),
            cleaned.get("body_fat_pct"),
            cleaned.get("chest_cm"),
            cleaned.get("waist_cm"),
            cleaned.get("hips_cm"),
            cleaned.get("arm_cm"),
            cleaned.get("thigh_cm"),
        ]
        if not any(value is not None for value in measured):
            raise forms.ValidationError(_("Enter a weight or a measurement."))
        return cleaned


class ProgressPhotoForm(forms.ModelForm):
    class Meta:
        model = ProgressPhoto
        fields = ["date", "image"]
        widgets = {
            "date": forms.DateInput(
                attrs={"class": "input", "type": "date"},
                format="%Y-%m-%d",
            ),
            "image": forms.ClearableFileInput(attrs={"class": "block w-full text-sm"}),
        }
