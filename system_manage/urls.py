from django.urls import path

from . import views

app_name = "system_manage"

urlpatterns = [
    path("backups/", views.backup_management_view, name="backup_management"),
    path("backups/create/", views.backup_create_view, name="backup_create"),
    path(
        "backups/download/<str:filename>/",
        views.backup_download_view,
        name="backup_download",
    ),
    path(
        "backups/restore/<str:filename>/",
        views.backup_restore_confirm_view,
        name="backup_restore_confirm",
    ),
    path("operation-logs/", views.operation_log_list_view, name="operation_log_list"),
    path("data-initialize/", views.demo_data_initialize_view, name="demo_data_initialize"),
    path("data-cleanup/preview/", views.demo_data_cleanup_preview_view, name="demo_data_cleanup_preview"),
    path("data-cleanup/confirm/", views.demo_data_cleanup_confirm_view, name="demo_data_cleanup_confirm"),
    path("data-cleanup/execute/", views.demo_data_cleanup_execute_confirm_view, name="demo_data_cleanup_execute"),
]
