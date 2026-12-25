
from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):

    class Role(models.TextChoices):
        ADMIN = "admin", "系统管理员"
        DISPATCHER = "dispatcher", "调度员"
        HR = "hr", "人事管理员"
        STUDENT = "student", "学生"
        PARENT = "parent", "家长"
        SERVICE = "service", "服务人员"
        DRIVER = "driver", "司机"

    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.STUDENT,
        verbose_name="用户角色",
    )

    phone = models.CharField(
        max_length=20,
        blank=True,
        verbose_name="联系电话",
    )

    must_change_password = models.BooleanField(
        default=False,
        verbose_name="首次登录必须修改密码",
    )

    class Meta:
        verbose_name = "用户"
        verbose_name_plural = "用户"

    def save(self, *args, **kwargs):
        if self.is_superuser:
            self.role = self.Role.ADMIN

        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.username}（{self.get_role_display()}）"
    