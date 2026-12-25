from django.contrib import admin

from .models import ParentNotification


@admin.register(ParentNotification)
class ParentNotificationAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "recipient",
        "parent",
        "student",
        "notification_type",
        "is_read",
        "created_at",
    )

    list_filter = (
        "notification_type",
        "is_read",
        "created_at",
    )

    search_fields = (
        "recipient__username",
        "parent__name",
        "student__name",
        "task__task_no",
        "message",
    )

    readonly_fields = (
        "recipient",
        "parent",
        "student",
        "task",
        "event",
        "notification_type",
        "title",
        "message",
        "created_at",
    )
