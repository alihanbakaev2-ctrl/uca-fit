"""Who may publish official exercises, templates, and programs."""

from __future__ import annotations

from typing import Any

from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied


def can_write_official_content(user: Any) -> bool:
    """Gym managers and superusers may write official content."""

    if not getattr(user, "is_authenticated", False):
        return False
    if getattr(user, "is_superuser", False):
        return True
    return bool(getattr(user, "is_gym_manager", False))


class GymManagerRequiredMixin(LoginRequiredMixin):
    """Gym managers and superusers only. Signed-in members receive 403."""

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        if not can_write_official_content(request.user):
            raise PermissionDenied
        return super().dispatch(request, *args, **kwargs)


class OfficialContentAdminMixin:
    """Reject admin writes of official rows from anyone else."""

    def is_official_object(self, obj) -> bool:
        raise NotImplementedError

    def save_model(self, request, obj, form, change):
        self._require_official_writer(request, obj)
        super().save_model(request, obj, form, change)

    def delete_model(self, request, obj):
        self._require_official_writer(request, obj)
        super().delete_model(request, obj)

    def has_change_permission(self, request, obj=None):
        allowed = super().has_change_permission(request, obj)
        if not allowed or obj is None:
            return allowed
        if self.is_official_object(obj) and not can_write_official_content(
            request.user
        ):
            return False
        return True

    def has_delete_permission(self, request, obj=None):
        allowed = super().has_delete_permission(request, obj)
        if not allowed or obj is None:
            return allowed
        if self.is_official_object(obj) and not can_write_official_content(
            request.user
        ):
            return False
        return True

    def _require_official_writer(self, request, obj) -> None:
        if self.is_official_object(obj) and not can_write_official_content(
            request.user
        ):
            raise PermissionDenied("Only gym managers can write official content.")
