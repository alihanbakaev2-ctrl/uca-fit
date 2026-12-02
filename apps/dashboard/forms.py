"""Manager forms. Option lists stay on the gym models the logger reads."""

from __future__ import annotations

import json

from django import forms
from django.utils.translation import gettext_lazy as _

from achievements.models import Challenge
from exercises.forms import ExerciseForm
from exercises.progress import text_items
from gym.models import (
    Announcement,
    GymEquipment,
    GymHours,
    GymSettings,
    PlateInventory,
    SpecialClosure,
)
from workouts.models import Program

FLOOR_TYPES = (
    ("dumbbell", _("Dumbbell")),
    ("kettlebell", _("Kettlebell")),
    ("bar", _("Bar")),
    ("plate", _("Plate")),
    ("machine", _("Machine")),
    ("leg_press", _("Leg press")),
    ("bench", _("Bench")),
    ("pullup", _("Pull-up bar")),
    ("cardio", _("Cardio")),
)

INPUT = {"class": "input"}


class GymSettingsForm(forms.ModelForm):
    class Meta:
        model = GymSettings
        fields = (
            "name",
            "location",
            "capacity",
            "phone",
            "timezone",
            "welcome_message",
            "rules",
        )
        widgets = {
            "name": forms.TextInput(attrs=INPUT),
            "location": forms.TextInput(attrs=INPUT),
            "capacity": forms.NumberInput(attrs={**INPUT, "min": 1}),
            "phone": forms.TextInput(attrs=INPUT),
            "timezone": forms.TextInput(attrs=INPUT),
            "welcome_message": forms.Textarea(attrs={**INPUT, "rows": 3}),
            "rules": forms.Textarea(attrs={**INPUT, "rows": 6}),
        }


class GymHoursForm(forms.ModelForm):
    open_time = forms.TimeField(
        label=_("opens"),
        required=False,
        widget=forms.TimeInput(attrs={**INPUT, "type": "time"}, format="%H:%M"),
        input_formats=["%H:%M", "%H:%M:%S"],
    )
    close_time = forms.TimeField(
        label=_("closes"),
        required=False,
        widget=forms.TimeInput(attrs={**INPUT, "type": "time"}, format="%H:%M"),
        input_formats=["%H:%M", "%H:%M:%S"],
    )

    class Meta:
        model = GymHours
        fields = ("open_time", "close_time", "is_closed")


class SpecialClosureForm(forms.ModelForm):
    date = forms.DateField(
        label=_("date"),
        widget=forms.DateInput(attrs={**INPUT, "type": "date"}, format="%Y-%m-%d"),
        input_formats=["%Y-%m-%d"],
    )
    open_time = forms.TimeField(
        label=_("opens"),
        required=False,
        widget=forms.TimeInput(attrs={**INPUT, "type": "time"}, format="%H:%M"),
        input_formats=["%H:%M", "%H:%M:%S"],
    )
    close_time = forms.TimeField(
        label=_("closes"),
        required=False,
        widget=forms.TimeInput(attrs={**INPUT, "type": "time"}, format="%H:%M"),
        input_formats=["%H:%M", "%H:%M:%S"],
    )

    class Meta:
        model = SpecialClosure
        fields = ("date", "reason", "open_time", "close_time")
        widgets = {"reason": forms.TextInput(attrs=INPUT)}


class GymEquipmentForm(forms.ModelForm):
    config_text = forms.CharField(
        label=_("Config"),
        required=False,
        widget=forms.Textarea(attrs={**INPUT, "rows": 5}),
        help_text=_(
            "JSON the logger reads. Examples: weight_kg, "
            "stack_min_kg, stack_max_kg, step_kg, sled_weight_kg."
        ),
    )

    class Meta:
        model = GymEquipment
        fields = ("name", "equipment_type", "quantity", "is_available", "notes")
        widgets = {
            "name": forms.TextInput(attrs=INPUT),
            "equipment_type": forms.Select(attrs=INPUT),
            "quantity": forms.NumberInput(attrs={**INPUT, "min": 1}),
            "notes": forms.Textarea(attrs={**INPUT, "rows": 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        choices = list(FLOOR_TYPES)
        current = self.instance.equipment_type if self.instance.pk else ""
        known = {value for value, _label in choices}
        if current and current not in known:
            choices.append((current, current))
        self.fields["equipment_type"].widget = forms.Select(
            attrs=INPUT,
            choices=choices,
        )
        if self.instance.pk:
            self.fields["config_text"].initial = json.dumps(
                self.instance.config or {},
                indent=2,
            )

    def clean_config_text(self):
        raw = (self.cleaned_data.get("config_text") or "").strip()
        if not raw:
            return {}
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise forms.ValidationError(_("Config must be JSON.")) from exc
        if not isinstance(parsed, dict):
            raise forms.ValidationError(_("Config must be a JSON object."))
        return parsed

    def save(self, commit=True):
        equipment = super().save(commit=False)
        equipment.config = self.cleaned_data["config_text"]
        if commit:
            equipment.save()
        return equipment


class PlateInventoryForm(forms.ModelForm):
    class Meta:
        model = PlateInventory
        fields = ("weight_kg", "count")
        widgets = {
            "weight_kg": forms.NumberInput(attrs={**INPUT, "step": "0.25", "min": 0}),
            "count": forms.NumberInput(attrs={**INPUT, "min": 0}),
        }


class ManagerExerciseForm(ExerciseForm):
    class Meta(ExerciseForm.Meta):
        fields = [
            *ExerciseForm.Meta.fields,
            "manager_note",
            "is_active",
        ]
        widgets = {
            **ExerciseForm.Meta.widgets,
            "manager_note": forms.Textarea(attrs={**INPUT, "rows": 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.fields["instructions_text"].initial = "\n".join(
                text_items(self.instance.instructions)
            )
            self.fields["tips_text"].initial = "\n".join(text_items(self.instance.tips))


class VideoUploadForm(forms.Form):
    video_file = forms.FileField(
        label=_("Demo video"),
        widget=forms.ClearableFileInput(
            attrs={"class": "input", "accept": "video/mp4,video/webm"}
        ),
    )

    def clean_video_file(self):
        upload = self.cleaned_data["video_file"]
        from exercises.models import validate_demo_video

        validate_demo_video(upload)
        return upload


class ProgramForm(forms.ModelForm):
    class Meta:
        model = Program
        fields = (
            "name",
            "description",
            "weeks",
            "days_per_week",
            "level",
            "goal",
        )
        widgets = {
            "name": forms.TextInput(attrs=INPUT),
            "description": forms.Textarea(attrs={**INPUT, "rows": 3}),
            "weeks": forms.NumberInput(attrs={**INPUT, "min": 1, "max": 52}),
            "days_per_week": forms.NumberInput(attrs={**INPUT, "min": 1, "max": 7}),
            "level": forms.Select(attrs=INPUT),
            "goal": forms.Select(attrs=INPUT),
        }


class AnnouncementForm(forms.ModelForm):
    class Meta:
        model = Announcement
        fields = ("title", "body", "pinned")
        widgets = {
            "title": forms.TextInput(attrs=INPUT),
            "body": forms.Textarea(attrs={**INPUT, "rows": 4}),
        }


class ChallengeForm(forms.ModelForm):
    class Meta:
        model = Challenge
        fields = (
            "title",
            "description",
            "metric",
            "target_value",
            "start_date",
            "end_date",
        )
        widgets = {
            "title": forms.TextInput(attrs=INPUT),
            "description": forms.Textarea(attrs={**INPUT, "rows": 3}),
            "metric": forms.Select(attrs=INPUT),
            "target_value": forms.NumberInput(
                attrs={**INPUT, "step": "0.01", "min": 0}
            ),
            "start_date": forms.DateInput(
                attrs={**INPUT, "type": "date"},
                format="%Y-%m-%d",
            ),
            "end_date": forms.DateInput(
                attrs={**INPUT, "type": "date"},
                format="%Y-%m-%d",
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ("start_date", "end_date"):
            self.fields[name].input_formats = ["%Y-%m-%d"]
