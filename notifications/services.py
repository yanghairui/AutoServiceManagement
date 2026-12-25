from django.utils import timezone

from .models import ParentNotification


def create_parent_notifications(event):
    """为学生有效关联家长创建上下车通知，同一事件和家长不重复创建。"""

    configs = {
        "boarded": (
            ParentNotification.NotificationType.BOARDING,
            "学生已上车",
            "确认上车",
        ),
        "alighted": (
            ParentNotification.NotificationType.ALIGHTING,
            "学生已下车",
            "确认下车",
        ),
    }

    config = configs.get(event.action)
    if config is None:
        return 0

    notification_type, title, action_text = config
    record = event.task_student
    student = record.student
    task = record.task
    event_time = timezone.localtime(event.occurred_at)

    message = (
        f"{student.name} 已于 "
        f"{event_time.strftime('%Y-%m-%d %H:%M:%S')} "
        f"在 {event.stop.name} {action_text}。"
        f"出车任务编号：{task.task_no}。"
    )

    created_count = 0

    for parent in student.parents.select_related("user").all():
        user = parent.user

        if user is None or not user.is_active or user.role != "parent":
            continue

        _, created = ParentNotification.objects.get_or_create(
            event=event,
            parent=parent,
            defaults={
                "student": student,
                "task": task,
                "notification_type": notification_type,
                "title": title,
                "message": message,
            },
        )

        if created:
            created_count += 1

    return created_count
