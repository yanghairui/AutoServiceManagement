from django.urls import path

from . import views
from . import task_match_views
from . import arrangement_views
from . import driver_views
from vehicles import incident_views
from . import change_request_views
from . import parent_views

app_name = "transport"

urlpatterns = [
    path("tasks/create/", views.create_task_view, name="create_task"),

    path(
        "arrangements/",
        arrangement_views.arrangement_list_view,
        name="arrangement_list",
    ),
    path(
        "arrangements/create/",
        arrangement_views.arrangement_create_view,
        name="arrangement_create",
    ),
    path(
        "arrangements/<int:pk>/edit/",
        arrangement_views.arrangement_edit_view,
        name="arrangement_edit",
    ),
    path(
        "arrangements/<int:pk>/deactivate/",
        arrangement_views.arrangement_deactivate_view,
        name="arrangement_deactivate",
    ),

    path(
        "tasks/today/",
        task_match_views.today_task_list_view,
        name="today_task_list",
    ),
    path(
        "tasks/pending-arrangement/",
        task_match_views.pending_arrangement_task_list_view,
        name="pending_arrangement_task_list",
    ),
    path("tasks/", task_match_views.task_list_view, name="task_list"),
    path(
        "tasks/<int:pk>/",
        task_match_views.task_detail_view,
        name="task_detail",
    ),
    path(
        "tasks/<int:pk>/arrangement-confirm/",
        task_match_views.confirm_task_arrangement_view,
        name="confirm_task_arrangement",
    ),
    path(
        "tasks/<int:pk>/arrangement-preview/",
        task_match_views.task_arrangement_preview_view,
        name="task_arrangement_preview",
    ),

    path(
        "driver/tasks/",
        driver_views.driver_task_list_view,
        name="driver_task_list",
    ),
    path(
        "driver/tasks/<int:pk>/",
        driver_views.driver_task_detail_view,
        name="driver_task_detail",
    ),
    path(
        "driver/tasks/<int:pk>/start/",
        driver_views.driver_start_task_view,
        name="driver_start_task",
    ),
    path(
        "driver/tasks/<int:pk>/finish/",
        driver_views.driver_finish_task_view,
        name="driver_finish_task",
    ),
    path(
        "driver/tasks/<int:pk>/students/<int:record_id>/boarding/",
        driver_views.driver_student_boarding_view,
        name="driver_student_boarding",
    ),
    path(
        "driver/tasks/<int:pk>/students/<int:record_id>/alighting/",
        driver_views.driver_student_alighting_view,
        name="driver_student_alighting",
    ),

    path(
        "change-requests/review/",
        change_request_views.change_request_review_list_view,
        name="change_request_review_list",
    ),
    path(
        "change-requests/<int:pk>/review/",
        change_request_views.change_request_review_action_view,
        name="change_request_review_action",
    ),
    path(
        "parent/change-requests/",
        change_request_views.parent_change_request_list_view,
        name="parent_change_request_list",
    ),
    path(
        "parent/change-requests/create/",
        change_request_views.parent_change_request_create_view,
        name="parent_change_request_create",
    ),
    path(
        "parent/change-requests/options/",
        change_request_views.parent_change_request_options_view,
        name="parent_change_request_options",
    ),
    path(
        "parent/arrangements/",
        parent_views.parent_arrangement_list_view,
        name="parent_arrangement_list",
    ),
    path(
        "parent/history/",
        parent_views.parent_history_list_view,
        name="parent_history_list",
    ),

    path(
        "driver/tasks/<int:pk>/incidents/create/",
        incident_views.driver_incident_create_view,
        name="driver_incident_create",
    ),
    path(
        "incidents/",
        incident_views.incident_list_view,
        name="incident_list",
    ),
    path(
        "incidents/<int:pk>/handle/",
        incident_views.incident_handle_view,
        name="incident_handle",
    ),]
