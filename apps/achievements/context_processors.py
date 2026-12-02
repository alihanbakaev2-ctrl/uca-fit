"""Surface badges unlocked on the latest finished workout."""

from __future__ import annotations

from django.core.cache import cache

from achievements.services import award_cache_key


def new_achievements(request):
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        return {"new_achievements": []}
    awards = cache.get(award_cache_key(user.pk)) or []
    if awards and not getattr(request, "htmx", False):
        cache.delete(award_cache_key(user.pk))
    return {"new_achievements": awards}
