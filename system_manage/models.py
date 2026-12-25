from django.conf import settings
from django.db import models


class OperationLog(models.Model):
    ACTION_CHOICES = [
        ("create", "新增"),
        ("update", "修改"),
        ("delete", "删除"),
        ("review", "审核"),
        ("login", "登录"),
        ("logout", "退出登录"),
        ("backup", "创建备份"),
        ("download", "下载备份"),
        ("restore", "恢复数据库"),
        ("other", "其他"),
    ]

    RESULT_CHOICES = [
        ("success", "成功"),
        ("failure", "失败"),
    ]

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="operation_logs",
        verbose_name="操作人员",
    )

    module = models.CharField(
        max_length=50,
        verbose_name="操作模块",
        db_index=True,
    )

    action = models.CharField(
        max_length=30,
        choices=ACTION_CHOICES,
        default="other",
        verbose_name="操作类型",
        db_index=True,
    )

    object_type = models.CharField(
        max_length=100,
        blank=True,
        verbose_name="对象类型",
    )

    object_id = models.CharField(
        max_length=100,
        blank=True,
        verbose_name="对象编号",
    )

    object_repr = models.CharField(
        max_length=200,
        blank=True,
        verbose_name="操作对象",
    )

    description = models.TextField(
        blank=True,
        verbose_name="操作说明",
    )

    result = models.CharField(
        max_length=20,
        choices=RESULT_CHOICES,
        default="success",
        verbose_name="执行结果",
        db_index=True,
    )

    ip_address = models.GenericIPAddressField(
        null=True,
        blank=True,
        verbose_name="IP地址",
    )

    user_agent = models.CharField(
        max_length=300,
        blank=True,
        verbose_name="客户端信息",
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
        db_index=True,
        verbose_name="操作时间",
    )

    class Meta:
        verbose_name = "操作日志"
        verbose_name_plural = "操作日志"
        ordering = ["-created_at"]

    def __str__(self):
        username = self.actor.username if self.actor else "未知用户"
        return f"{username} - {self.get_action_display()} - {self.module}"
