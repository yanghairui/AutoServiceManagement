from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied


def role_required(*roles):
    """
    限制只有指定角色的登录用户才能访问。
    使用示例：
    @role_required("admin", "dispatcher")
    """

    def decorator(view_func):

        @login_required
        @wraps(view_func)
        def wrapper(request, *args, **kwargs):

            if request.user.role not in roles:
                raise PermissionDenied("你没有权限访问此页面。")

            return view_func(request, *args, **kwargs)

        return wrapper

    return decorator
