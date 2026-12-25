from django.contrib.admin import AdminSite


class SystemAdminSite(AdminSite):
    site_header = "汽车服务管理系统"
    site_title = "系统管理后台"
    index_title = "系统管理"

    def has_permission(self, request):
        user = request.user

        return (
            user.is_authenticated
            and user.is_active
            and user.is_staff
            and (
                user.is_superuser
                or user.role == "admin"
            )
        )
