from django.conf import settings
from django.db import models


class ParentNotification(models.Model):

    class NotificationType(models.TextChoices):
        BOARDING = "boarding", "学生已上车"
        ALIGHTING = "alighting", "学生已下车"

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="parent_notifications",
        verbose_name="接收家长账号",
    )

    parent = models.ForeignKey(
        "students.ParentProfile",
        on_delete=models.PROTECT,
        related_name="notifications",
        verbose_name="家长档案",
    )

    student = models.ForeignKey(
        "students.Student",
        on_delete=models.PROTECT,
        related_name="parent_notifications",
        verbose_name="学生",
    )

    task = models.ForeignKey(
        "transport.TransportTask",
        on_delete=models.PROTECT,
        related_name="parent_notifications",
        verbose_name="出车任务",
    )

    event = models.ForeignKey(
        "transport.TransportTaskStudentEvent",
        on_delete=models.PROTECT,
        related_name="parent_notifications",
        verbose_name="上下车事件",
    )

    notification_type = models.CharField(
        max_length=20,
        choices=NotificationType.choices,
        verbose_name="通知类型",
    )

    title = models.CharField(
        max_length=100,
        verbose_name="通知标题",
    )

    message = models.TextField(
        verbose_name="通知内容",
    )

    is_read = models.BooleanField(
        default=False,
        verbose_name="是否已读",
    )

    read_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="阅读时间",
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="通知时间",
    )

    class Meta:
        verbose_name = "家长乘车通知"
        verbose_name_plural = "家长乘车通知"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["event", "recipient"],
                name="unique_parent_notification_event_recipient",
            )
        ]

    def __str__(self):
        return f"{self.title} - {self.recipient}"
