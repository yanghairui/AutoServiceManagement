import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


def generate_employee_no():
    return f"DRV{uuid.uuid4().hex[:10].upper()}"


class Driver(models.Model):

    class Gender(models.TextChoices):
        MALE = "male", "男"
        FEMALE = "female", "女"

    class EmploymentType(models.TextChoices):
        FULL_TIME = "full_time", "全职"
        PART_TIME = "part_time", "兼职"

    class Status(models.TextChoices):
        ACTIVE = "active", "在职"
        SUSPENDED = "suspended", "停职"
        DISMISSED = "dismissed", "已解聘"
        RETIRED = "retired", "已退休"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="driver_profile",
        verbose_name="关联登录账号",
    )

    employee_no = models.CharField(
        max_length=20,
        unique=True,
        default=generate_employee_no,
        editable=False,
        verbose_name="司机工号",
    )

    name = models.CharField(max_length=50, verbose_name="姓名")

    gender = models.CharField(
        max_length=10,
        choices=Gender.choices,
        blank=True,
        verbose_name="性别",
    )

    phone = models.CharField(max_length=20, verbose_name="联系电话")

    id_number = models.CharField(
        max_length=30,
        blank=True,
        verbose_name="身份证件号码",
    )

    employment_type = models.CharField(
        max_length=20,
        choices=EmploymentType.choices,
        verbose_name="用工类型",
    )

    hired_on = models.DateField(verbose_name="入职日期")

    license_number = models.CharField(
        max_length=50,
        verbose_name="驾驶证号码",
    )

    license_class = models.CharField(
        max_length=30,
        verbose_name="准驾车型",
    )

    license_expiry = models.DateField(
        verbose_name="驾驶证有效期至",
    )

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.ACTIVE,
        verbose_name="人事状态",
    )

    emergency_contact = models.CharField(
        max_length=50,
        blank=True,
        verbose_name="紧急联系人",
    )

    emergency_phone = models.CharField(
        max_length=20,
        blank=True,
        verbose_name="紧急联系电话",
    )

    notes = models.TextField(blank=True, verbose_name="备注")

    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="创建时间",
    )

    updated_at = models.DateTimeField(
        auto_now=True,
        verbose_name="最后修改时间",
    )

    class Meta:
        verbose_name = "司机档案"
        verbose_name_plural = "司机档案"
        ordering = ["employee_no"]

    def clean(self):
        super().clean()

        if self.user and self.user.role != "driver":
            raise ValidationError({
                "user": "关联账号的角色必须是司机。"
            })

    @property
    def can_be_scheduled(self):
        from django.utils import timezone

        return (
            self.status == self.Status.ACTIVE
            and self.license_expiry >= timezone.localdate()
        )

    @property
    def license_is_expired(self):
        from django.utils import timezone

        return self.license_expiry < timezone.localdate()

    def __str__(self):
        return f"{self.employee_no} - {self.name}"


class DriverStatusHistory(models.Model):

    driver = models.ForeignKey(
        Driver,
        on_delete=models.PROTECT,
        related_name="status_history",
        verbose_name="司机",
    )

    old_status = models.CharField(
        max_length=20,
        choices=Driver.Status.choices,
        blank=True,
        verbose_name="变更前状态",
    )

    new_status = models.CharField(
        max_length=20,
        choices=Driver.Status.choices,
        verbose_name="变更后状态",
    )

    operator = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="driver_status_changes",
        verbose_name="操作人员",
    )

    changed_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="变更时间",
    )

    notes = models.TextField(blank=True, verbose_name="变更说明")

    class Meta:
        verbose_name = "司机人事变动记录"
        verbose_name_plural = "司机人事变动记录"
        ordering = ["-changed_at"]

    def __str__(self):
        return (
            f"{self.driver.name}："
            f"{self.get_old_status_display() or '新建'} → "
            f"{self.get_new_status_display()}"
        )
