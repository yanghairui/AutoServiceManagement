from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User


@admin.register(User)
class CustomUserAdmin(UserAdmin):

    list_display = (
        "id",
        "username",
        "phone",
        "role",
        "is_active",
        "is_staff",
        "date_joined",
    )

    list_filter = (
        "role",
        "is_active",
        "is_staff",
    )

    search_fields = (
        "username",
        "phone",
        "email",
    )

    fieldsets = UserAdmin.fieldsets + (
        (
            "汽车服务系统信息",
            {
                "fields": (
                    "role",
                    "phone",
                    "must_change_password",
                )
            },
        ),
    )

    add_fieldsets = UserAdmin.add_fieldsets + (
        (
            "汽车服务系统信息",
            {
                "fields": (
                    "role",
                    "phone",
                    "must_change_password",
                )
            },
        ),
    )

    def has_delete_permission(self, request, obj=None):
        if obj is not None:
            if obj.is_superuser:
                return False

            if obj.role in (
                User.Role.ADMIN,
                User.Role.DISPATCHER,
            ):
                return False

        return super().has_delete_permission(request, obj)

    def delete_model(self, request, obj):
        if obj.is_superuser:
            return

        if obj.role in (
            User.Role.ADMIN,
            User.Role.DISPATCHER,
        ):
            return

        super().delete_model(request, obj)

    def delete_queryset(self, request, queryset):
        protected_roles = (
            User.Role.ADMIN,
            User.Role.DISPATCHER,
        )

        queryset.exclude(
            is_superuser=True,
        ).exclude(
            role__in=protected_roles,
        ).delete()
