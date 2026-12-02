"""Forms for member-created exercises."""

from __future__ import annotations

from django import forms
from django.utils.translation import gettext_lazy as _

from exercises.models import Exercise, Muscle
from gym.loading import exercise_type_for_gear
from gym.models import GymEquipment


class ExerciseForm(forms.ModelForm):
    name = forms.CharField(
        label=_("Exercise name"),
        max_length=160,
        widget=forms.TextInput(attrs={"class": "input", "autocomplete": "off"}),
    )
    instructions_text = forms.CharField(
        label=_("Instructions"),
        required=False,
        widget=forms.Textarea(attrs={"rows": 5, "class": "input"}),
        help_text=_("One step per line."),
    )
    tips_text = forms.CharField(
        label=_("Form tips"),
        required=False,
        widget=forms.Textarea(attrs={"rows": 4, "class": "input"}),
        help_text=_("One tip per line."),
    )
    gear = forms.MultipleChoiceField(
        label=_("Equipment"),
        required=False,
        choices=(),
        widget=forms.CheckboxSelectMultiple,
        help_text=_("What this exercise uses in the gym."),
    )
    secondary_muscles = forms.MultipleChoiceField(
        label=_("Secondary muscles"),
        required=False,
        choices=Muscle.choices,
        widget=forms.CheckboxSelectMultiple,
    )

    field_order = [
        "name",
        "description",
        "primary_muscle",
        "secondary_muscles",
        "gear",
        "equipment_type",
        "difficulty",
        "category",
        "instructions_text",
        "tips_text",
        "image",
    ]

    class Meta:
        model = Exercise
        fields = [
            "name",
            "description",
            "primary_muscle",
            "secondary_muscles",
            "equipment_type",
            "difficulty",
            "category",
            "image",
        ]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3, "class": "input"}),
            "primary_muscle": forms.Select(attrs={"class": "input"}),
            "equipment_type": forms.Select(attrs={"class": "input"}),
            "difficulty": forms.Select(attrs={"class": "input"}),
            "category": forms.Select(attrs={"class": "input"}),
            "image": forms.ClearableFileInput(attrs={"class": "input"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.floor = list(
            GymEquipment.objects.filter(is_available=True).order_by("name")
        )
        choices = [(str(item.pk), item.name) for item in self.floor]
        choices.append(("bodyweight", _("Bodyweight")))
        choices.append(("other", _("Other")))
        self.fields["gear"].choices = choices
        self.fields["equipment_type"].required = False
        if self.instance.pk:
            selected = [str(item.pk) for item in self.instance.equipment.all()]
            if (
                self.instance.equipment_type == "bodyweight"
                and "bodyweight" not in selected
            ):
                selected.append("bodyweight")
            if self.instance.equipment_type == "other":
                selected.append("other")
            self.fields["gear"].initial = selected

    def clean(self):
        cleaned = super().clean()
        selected = cleaned.get("gear") or []
        if selected:
            cleaned["equipment_type"] = exercise_type_for_gear(selected, self.floor)
        elif not cleaned.get("equipment_type"):
            cleaned["equipment_type"] = "bodyweight"
        return cleaned

    def apply_gear(self, exercise: Exercise) -> None:
        selected = self.cleaned_data.get("gear") or []
        ids = []
        for value in selected:
            if value.isdigit():
                ids.append(int(value))
        exercise.equipment.set(GymEquipment.objects.filter(pk__in=ids))
