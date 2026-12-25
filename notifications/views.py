from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.decorators import role_required
from .models import ParentNotification


@login_required
@role_required("parent", "dispatcher", "admin")
def notification_list_view(request):
    notifications = ParentNotification.objects.select_related(
        "student", "task", "recipient"
    ).order_by("-created_at")

    if request.user.role == "parent":
        notifications = notifications.filter(recipient=request.user)
    elif request.user.role not in ("dispatcher", "admin"):
        from django.core.exceptions import PermissionDenied
        raise PermissionDenied("无权查看通知。")

    unread_count = notifications.filter(is_read=False).count()

    return render(
        request,
        "notifications/notification_list.html",
        {
            "notifications": notifications,
            "unread_count": unread_count,
        },
    )


@login_required
@role_required("parent")
@require_POST
def notification_mark_read_view(request, pk):
    notification = get_object_or_404(
        ParentNotification,
        pk=pk,
        recipient=request.user,
    )

    if not notification.is_read:
        notification.is_read = True
        notification.read_at = timezone.now()
        notification.save(update_fields=["is_read", "read_at"])

    messages.success(request, "通知已标记为已读。")
    return redirect("notifications:list")
