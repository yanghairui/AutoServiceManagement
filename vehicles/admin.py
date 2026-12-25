from django.contrib import admin

from .models import (
    Vehicle,
    VehicleMaintenance,
    VehicleIncident,
    VehicleStatusHistory,
)


class VehicleMaintenanceInline(admin.TabularInline):
    model = VehicleMaintenance
    extra = 0
    can_delete = False
    fields = (
        "maintenance_date",
        "reason",
        "cost",
        "result",
        "created_by",
        "created_at",
    )
    readonly_fields = ("created_at",)


class VehicleIncidentInline(admin.TabularInline):
    model = VehicleIncident
    extra = 0
    can_delete = False
    fields = (
        "incident_type",
        "task",
        "student",
        "occurred_at",
        "location",
        "description",
        "handling_result",
        "status",
        "reporter",
        "handled_by",
        "handled_at",
        "created_at",
    )

    def get_readonly_fields(self, request, obj=None):
        return tuple(field.name for field in self.model._meta.fields)

    def has_add_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class VehicleStatusHistoryInline(admin.TabularInline):
    model = VehicleStatusHistory
    extra = 0
    can_delete = False
    fields = (
        "old_status",
        "new_status",
        "operator",
        "changed_at",
        "notes",
    )
    readonly_fields = fields

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Vehicle)
class VehicleAdmin(admin.ModelAdmin):
    list_display = (
        "plate_number",
        "brand_model",
        "vehicle_type",
        "capacity",
        "status",
        "purchased_on",
    )
    list_filter = ("status", "vehicle_type")
    search_fields = ("plate_number", "brand_model")
    ordering = ("plate_number",)

    readonly_fields = ("status", "created_at", "updated_at")

    fieldsets = (
        ("车辆基本信息", {
            "fields": (
                "plate_number",
                "brand_model",
                "vehicle_type",
                "capacity",
                "purchased_on",
                "status",
            )
        }),
        ("其他信息", {
            "fields": ("notes", "created_at", "updated_at")
        }),
    )

    inlines = [
        VehicleMaintenanceInline,
        VehicleIncidentInline,
        VehicleStatusHistoryInline,
    ]

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(VehicleMaintenance)
class VehicleMaintenanceAdmin(admin.ModelAdmin):
    def has_delete_permission(self, request, obj=None):
        return False

    list_display = (
        "vehicle",
        "maintenance_date",
        "cost",
        "created_by",
    )
    list_filter = ("maintenance_date",)
    search_fields = ("vehicle__plate_number", "reason", "result")
    autocomplete_fields = ("vehicle",)
    readonly_fields = ("created_at",)


@admin.register(VehicleIncident)
class VehicleIncidentAdmin(admin.ModelAdmin):
    list_display = (
        "vehicle",
        "incident_type",
        "occurred_at",
        "status",
        "reporter",
        "handled_by",
    )
    list_filter = ("incident_type", "status")
    search_fields = ("vehicle__plate_number", "description", "location")
    autocomplete_fields = ("vehicle",)

    def get_readonly_fields(self, request, obj=None):
        return tuple(field.name for field in self.model._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(VehicleStatusHistory)
class VehicleStatusHistoryAdmin(admin.ModelAdmin):
    list_display = (
        "vehicle",
        "old_status",
        "new_status",
        "operator",
        "changed_at",
    )
    list_filter = ("old_status", "new_status")
    search_fields = ("vehicle__plate_number", "notes")
    readonly_fields = (
        "vehicle",
        "old_status",
        "new_status",
        "operator",
        "changed_at",
        "notes",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
