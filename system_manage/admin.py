from django.contrib import admin

from .models import OperationLog


@admin.register(OperationLog)
class OperationLogAdmin(admin.ModelAdmin):
    list_display = (
        "created_at",
        "actor",
        "module",
        "action",
        "object_repr",
        "result",
        "ip_address",
    )

    list_filter = (
        "module",
        "action",
        "result",
        "created_at",
    )

    search_fields = (
        "actor__username",
        "object_type",
        "object_id",
        "object_repr",
        "description",
        "ip_address",
    )

    ordering = ("-created_at",)

    readonly_fields = (
        "actor",
        "module",
        "action",
        "object_type",
        "object_id",
        "object_repr",
        "description",
        "result",
        "ip_address",
        "user_agent",
        "created_at",
    )

    date_hierarchy = "created_at"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
