"""Admin for the campus gym."""

from __future__ import annotations

from django.contrib import admin

from .models import CheckIn, GymEquipment, GymSettings, PlateInventory


@admin.register(GymSettings)
class GymSettingsAdmin(admin.ModelAdmin):
    list_display = ("name", "location", "capacity", "timezone")

    def has_add_permission(self, request):
        return not GymSettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(GymEquipment)
class GymEquipmentAdmin(admin.ModelAdmin):
    list_display = ("name", "equipment_type", "quantity", "is_available")
    list_filter = ("equipment_type", "is_available")
    search_fields = ("name", "notes")


@admin.register(PlateInventory)
class PlateInventoryAdmin(admin.ModelAdmin):
    list_display = ("weight_kg", "count")
    ordering = ("-weight_kg",)


@admin.register(CheckIn)
class CheckInAdmin(admin.ModelAdmin):
    list_display = ("user", "checked_in_at", "checked_out_at")
    list_filter = ("checked_in_at",)
    search_fields = ("user__email",)
    autocomplete_fields = ("user",)
    list_select_related = ("user",)
    date_hierarchy = "checked_in_at"
