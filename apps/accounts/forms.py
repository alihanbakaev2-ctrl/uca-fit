"""Onboarding wizard forms."""

from __future__ import annotations

from allauth.account.forms import SignupForm
from django import forms
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from core.choices import ExperienceLevel, Goal

from .models import Profile

_INPUT = {"class": "input"}


class CampusSignupForm(SignupForm):
    """Signup requires an unticked privacy acknowledgement."""

    privacy_notice = forms.BooleanField(
        label=_("I have read the privacy notice"),
        required=True,
    )
    field_order = ["email", "password1", "password2", "privacy_notice"]

    def save(self, request):
        user = super().save(request)
        profile = user.profile
        profile.privacy_accepted_at = timezone.now()
        profile.save(update_fields=["privacy_accepted_at"])
        return user


class DeleteAccountForm(forms.Form):
    password = forms.CharField(
        label=_("Password"),
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
    )

    def __init__(self, user, *args, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean_password(self):
        password = self.cleaned_data["password"]
        if not self.user.check_password(password):
            raise forms.ValidationError(_("That password is not correct."))
        return password


class OnboardingNameForm(forms.ModelForm):
    full_name = forms.CharField(
        label=_("Name"),
        max_length=150,
        widget=forms.TextInput(attrs={**_INPUT, "autocomplete": "name"}),
    )
    faculty = forms.CharField(
        label=_("Faculty / Department"),
        max_length=120,
        required=False,
        widget=forms.TextInput(attrs={**_INPUT, "autocomplete": "organization"}),
    )

    class Meta:
        model = Profile
        fields = ("full_name", "faculty")


class OnboardingGoalForm(forms.Form):
    goal = forms.ChoiceField(label=_("Goal"), choices=Goal.choices)


class OnboardingExperienceForm(forms.Form):
    experience = forms.ChoiceField(
        label=_("Experience"), choices=ExperienceLevel.choices
    )


class OnboardingScheduleForm(forms.Form):
    days_per_week = forms.TypedChoiceField(
        label=_("Days per week"),
        choices=[(day, str(day)) for day in range(2, 7)],
        coerce=int,
    )
    session_length_min = forms.TypedChoiceField(
        label=_("Session length"),
        choices=[
            (30, _("30 min")),
            (45, _("45 min")),
            (60, _("60 min")),
            (90, _("90 min")),
        ],
        coerce=int,
    )


class OnboardingBodyForm(forms.Form):
    height_cm = forms.IntegerField(
        label=_("Height (cm)"),
        required=False,
        min_value=50,
        max_value=260,
        widget=forms.NumberInput(attrs={**_INPUT, "inputmode": "numeric"}),
    )
    weight_kg = forms.DecimalField(
        label=_("Current weight (kg)"),
        required=False,
        min_value=30,
        max_value=300,
        decimal_places=2,
        max_digits=5,
        widget=forms.NumberInput(
            attrs={**_INPUT, "inputmode": "decimal", "step": "0.1"}
        ),
    )
