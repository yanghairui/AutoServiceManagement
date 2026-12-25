from django.contrib import admin

from .models import Stop, Route, RouteStop, RouteVersion
from .services import record_route_version


@admin.register(Stop)
class StopAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "address",
        "latitude",
        "longitude",
        "status",
    )
    list_filter = ("status",)
    search_fields = ("name", "address")
    readonly_fields = ("created_at", "updated_at")
    ordering = ("name",)

    def has_delete_permission(self, request, obj=None):
        return False


class RouteStopInline(admin.TabularInline):
    model = RouteStop
    can_delete = False
    extra = 1
    autocomplete_fields = ("stop",)
    fields = (
        "sequence",
        "stop",
        "estimated_arrival_minutes",
        "notes",
    )


class RouteVersionInline(admin.TabularInline):
    model = RouteVersion
    extra = 0
    can_delete = False
    fields = (
        "version_number",
        "change_notes",
        "created_by",
        "created_at",
    )
    readonly_fields = fields
    show_change_link = True

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Route)
class RouteAdmin(admin.ModelAdmin):
    list_display = (
        "route_code",
        "name",
        "route_type",
        "start_stop",
        "end_stop",
        "estimated_minutes",
        "status",
    )
    list_filter = ("route_type", "status")
    search_fields = (
        "route_code",
        "name",
        "start_stop__name",
        "end_stop__name",
    )
    autocomplete_fields = ("start_stop", "end_stop")
    readonly_fields = (
        "route_code",
        "created_at",
        "updated_at",
    )
    fieldsets = (
        ("路线基本信息", {
            "fields": (
                "route_code",
                "name",
                "route_type",
                "start_stop",
                "end_stop",
                "estimated_minutes",
                "status",
            )
        }),
        ("其他信息", {
            "fields": ("notes", "created_at", "updated_at")
        }),
    )
    inlines = [RouteStopInline, RouteVersionInline]

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)

        record_route_version(
            route=form.instance,
            operator=request.user,
            change_notes="后台保存路线档案及站点信息"
        )

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(RouteStop)
class RouteStopAdmin(admin.ModelAdmin):
    list_display = (
        "route",
        "sequence",
        "stop",
        "estimated_arrival_minutes",
    )
    list_filter = ("route",)
    search_fields = (
        "route__name",
        "stop__name",
        "stop__address",
    )
    autocomplete_fields = ("route", "stop")

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(RouteVersion)
class RouteVersionAdmin(admin.ModelAdmin):
    list_display = (
        "route",
        "version_number",
        "change_notes",
        "created_by",
        "created_at",
    )
    list_filter = ("created_at",)
    search_fields = ("route__name", "route__route_code", "change_notes")
    readonly_fields = (
        "route",
        "version_number",
        "snapshot",
        "change_notes",
        "created_by",
        "created_at",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
