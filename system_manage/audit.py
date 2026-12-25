from django.contrib.auth import get_user_model

from .models import OperationLog


def record_operation(
    request=None,
    actor=None,
    module="系统",
    action="other",
    object_type="",
    object_id="",
    object_repr="",
    description="",
    result="success",
):
    ip_address = None
    user_agent = ""

    if request is not None:
        # 不直接信任客户端提交的 X-Forwarded-For。
        # 后续部署时，如配置可信反向代理，再单独处理代理 IP。
        ip_address = request.META.get("REMOTE_ADDR") or None

        user_agent = request.META.get(
            "HTTP_USER_AGENT", ""
        )[:300]

        if actor is None and request.user.is_authenticated:
            actor = request.user

    if actor is not None:
        User = get_user_model()

        if not User.objects.filter(pk=actor.pk).exists():
            actor = None

    return OperationLog.objects.create(
        actor=actor,
        module=module,
        action=action,
        object_type=object_type,
        object_id=str(object_id or ""),
        object_repr=object_repr,
        description=description,
        result=result,
        ip_address=ip_address,
        user_agent=user_agent,
    )
