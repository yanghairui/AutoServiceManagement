from django.contrib import admin

from .models import Driver, DriverStatusHistory


class DriverStatusHistoryInline(admin.TabularInline):
    model = DriverStatusHistory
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


@admin.register(Driver)
class DriverAdmin(admin.ModelAdmin):
    list_display = (
        "employee_no",
        "name",
        "phone",
        "employment_type",
        "hired_on",
        "license_expiry",
        "status",
    )

    list_filter = (
        "employment_type",
        "status",
        "gender",
    )

    search_fields = (
        "employee_no",
        "name",
        "phone",
        "license_number",
    )

    readonly_fields = (
        "employee_no",
        "created_at",
        "updated_at",
        "status",
    )

    fieldsets = (
        (
            "基本资料",
            {
                "fields": (
                    "employee_no",
                    "user",
                    "name",
                    "gender",
                    "phone",
                    "id_number",
                )
            },
        ),
        (
            "用工信息",
            {
                "fields": (
                    "employment_type",
                    "hired_on",
                    "status",
                )
            },
        ),
        (
            "驾驶证信息",
            {
                "fields": (
                    "license_number",
                    "license_class",
                    "license_expiry",
                )
            },
        ),
        (
            "紧急联系人及备注",
            {
                "fields": (
                    "emergency_contact",
                    "emergency_phone",
                    "notes",
                )
            },
        ),
        (
            "系统信息",
            {
                "fields": (
                    "created_at",
                    "updated_at",
                )
            },
        ),
    )

    inlines = [DriverStatusHistoryInline]

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(DriverStatusHistory)
class DriverStatusHistoryAdmin(admin.ModelAdmin):
    list_display = (
        "driver",
        "old_status",
        "new_status",
        "operator",
        "changed_at",
    )

    list_filter = (
        "old_status",
        "new_status",
        "changed_at",
    )

    search_fields = (
        "driver__name",
        "driver__employee_no",
        "operator__username",
    )

    readonly_fields = (
        "driver",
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
