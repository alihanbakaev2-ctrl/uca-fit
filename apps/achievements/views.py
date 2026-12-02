"""Achievement pages."""

from __future__ import annotations

from django.contrib.auth.mixins import LoginRequiredMixin
from django.views.generic import TemplateView

from core.mixins import HtmxTemplateMixin, NavMixin

from .models import Achievement, UserAchievement


class AchievementIndexView(
    LoginRequiredMixin, NavMixin, HtmxTemplateMixin, TemplateView
):
    template_name = "achievements/index.html"
    htmx_template_name = "achievements/partials/index_content.html"
    nav_item = "profile"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        earned = {
            row.achievement_id: row
            for row in UserAchievement.objects.filter(
                user=self.request.user
            ).select_related("achievement")
        }
        badges = []
        for achievement in Achievement.objects.all():
            award = earned.get(achievement.pk)
            badges.append({"achievement": achievement, "award": award})
        context["badges"] = badges
        context["earned_count"] = len(earned)
        return context
