"""Forms for joining a challenge."""

from __future__ import annotations

from django import forms
from django.utils.translation import gettext_lazy as _

from .models import ChallengeParticipant


class ChallengeJoinForm(forms.ModelForm):
    class Meta:
        model = ChallengeParticipant
        fields = ["display_name", "show_on_leaderboard"]

    def clean(self):
        cleaned = super().clean()
        name = (cleaned.get("display_name") or "").strip()
        cleaned["display_name"] = name
        if cleaned.get("show_on_leaderboard") and not name:
            self.add_error(
                "display_name",
                _("Add a display name to appear on the leaderboard."),
            )
        return cleaned
