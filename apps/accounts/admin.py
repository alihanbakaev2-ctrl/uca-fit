"""Admin for users and profiles."""

from __future__ import annotations

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin
from django.utils.translation import gettext_lazy as _

from .models import Profile, User


class ProfileInline(admin.StackedInline):
    model = Profile
    can_delete = False
    extra = 0
    fields = (
        "full_name",
        "faculty",
        "avatar",
        "height_cm",
        "goal",
        "experience",
        "days_per_week",
        "session_length_min",
        "onboarding_completed",
    )


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    list_display = (
        "email",
        "is_gym_manager",
        "preferred_language",
        "is_staff",
        "is_active",
    )
    list_filter = (
        "is_gym_manager",
        "preferred_language",
        "is_staff",
        "is_superuser",
        "is_active",
    )
    search_fields = ("email", "username", "first_name", "last_name")
    ordering = ("email",)
    filter_horizontal = ("groups", "user_permissions")
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        (
            _("Personal info"),
            {
                "fields": (
                    "username",
                    "first_name",
                    "last_name",
                    "is_gym_manager",
                    "preferred_language",
                )
            },
        ),
        (
            _("Permissions"),
            {
                "fields": (
                    "is_active",
                    "is_staff",
                    "is_superuser",
                    "groups",
                    "user_permissions",
                )
            },
        ),
        (_("Important dates"), {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": (
                    "email",
                    "is_gym_manager",
                    "preferred_language",
                    "usable_password",
                    "password1",
                    "password2",
                ),
            },
        ),
    )

    def get_inlines(self, request, obj):
        if obj is None:
            return []
        return [ProfileInline]


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "full_name",
        "faculty",
        "goal",
        "experience",
        "days_per_week",
        "onboarding_completed",
    )
    list_filter = ("goal", "experience", "onboarding_completed", "faculty")
    search_fields = ("full_name", "faculty", "user__email", "user__username")
    autocomplete_fields = ("user",)
    list_select_related = ("user",)


"""
n, m = map(int, input().split())
c = [0] + list(map(int, input().split()))

p = list(range(n + 1))

def find(x):
    while p[x] != x:
        p[x] = p[p[x]]
        x = p[x]
    return x

for _ in range(m):
    x, y = map(int, input().split())
    x = find(x)
    y = find(y)
    if x != y:
        p[x] = y

mn = {}
for i in range(1, n + 1):
    r = find(i)
    if r not in mn or c[i] < mn[r]:
        mn[r] = c[i]

print(sum(mn.values()))
"""
