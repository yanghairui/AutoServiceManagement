from django.contrib import admin

from .models import (
    StudentTransportArrangement,
    TransportTask,
    TransportTaskStudent,
)


@admin.register(StudentTransportArrangement)
class StudentTransportArrangementAdmin(admin.ModelAdmin):
    list_display = (
        "student",
        "direction",
        "weekday",
        "route",
        "pickup_stop",
        "dropoff_stop",
        "preferred_vehicle",
        "status",
    )
    list_filter = ("direction", "weekday", "status")
    search_fields = (
        "student__name",
        "student__student_no",
        "route__name",
        "route__route_code",
    )
    list_select_related = (
        "student",
        "route",
        "pickup_stop",
        "dropoff_stop",
        "preferred_vehicle",
    )



    def has_delete_permission(self, request, obj=None):
        return False
@admin.register(TransportTask)
class TransportTaskAdmin(admin.ModelAdmin):
    list_display = (
        "task_no",
        "direction",
        "driver",
        "vehicle",
        "route",
        "scheduled_start",
        "scheduled_end",
        "status",
    )
    list_filter = ("direction", "status")
    search_fields = (
        "task_no",
        "driver__name",
        "vehicle__plate_number",
        "route__name",
    )
    list_select_related = ("driver", "vehicle", "route")
    ordering = ("-scheduled_start",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(TransportTaskStudent)
class TransportTaskStudentAdmin(admin.ModelAdmin):
    list_display = (
        "task",
        "student",
        "pickup_stop",
        "dropoff_stop",
        "boarding_status",
        "alighting_status",
    )
    list_filter = ("boarding_status", "alighting_status")
    search_fields = (
        "task__task_no",
        "student__name",
        "student__student_no",
    )
    list_select_related = ("task", "student", "pickup_stop", "dropoff_stop")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
