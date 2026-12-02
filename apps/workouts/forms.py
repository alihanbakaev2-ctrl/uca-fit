"""Forms for a member's workout templates."""

from __future__ import annotations

from django import forms
from django.utils.translation import gettext_lazy as _

from .models import TemplateExercise, WorkoutTemplate


class WorkoutTemplateForm(forms.ModelForm):
    name = forms.CharField(
        label=_("Workout name"),
        max_length=160,
        widget=forms.TextInput(attrs={"class": "input", "autocomplete": "off"}),
    )

    class Meta:
        model = WorkoutTemplate
        fields = ("name", "description", "level", "goal", "est_duration_min")
        labels = {
            "description": _("Description"),
            "level": _("Level"),
            "goal": _("Goal"),
            "est_duration_min": _("Estimated duration (minutes)"),
        }
        widgets = {
            "description": forms.Textarea(attrs={"class": "input", "rows": 3}),
            "level": forms.Select(attrs={"class": "input"}),
            "goal": forms.Select(attrs={"class": "input"}),
            "est_duration_min": forms.NumberInput(
                attrs={"class": "input", "min": 5, "max": 240}
            ),
        }


class TemplateExerciseForm(forms.ModelForm):
    class Meta:
        model = TemplateExercise
        fields = (
            "target_sets",
            "target_reps",
            "rest_seconds",
            "superset_group",
            "notes",
        )
        labels = {
            "target_sets": _("Sets"),
            "target_reps": _("Reps"),
            "rest_seconds": _("Rest (seconds)"),
            "superset_group": _("Superset"),
            "notes": _("Notes"),
        }
        widgets = {
            "target_sets": forms.NumberInput(
                attrs={"class": "input", "min": 1, "max": 20}
            ),
            "target_reps": forms.NumberInput(
                attrs={"class": "input", "min": 1, "max": 500}
            ),
            "rest_seconds": forms.NumberInput(
                attrs={"class": "input", "min": 0, "max": 600}
            ),
            "superset_group": forms.NumberInput(
                attrs={"class": "input", "min": 1, "max": 20}
            ),
            "notes": forms.Textarea(attrs={"class": "input", "rows": 2}),
        }
