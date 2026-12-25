from django.contrib import admin
from django.urls import path, include

from .admin_site import SystemAdminSite
from accounts.home_views import home_view


admin.site.__class__ = SystemAdminSite


urlpatterns = [
    path("", home_view, name="home"),
    path("admin/", admin.site.urls),
    path("", include("accounts.urls")),
    path("transport/", include("transport.urls")),
    path("notifications/", include("notifications.urls")),
    path("system/", include("system_manage.urls")),
]
