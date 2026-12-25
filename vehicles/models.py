from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models


class Vehicle(models.Model):

    class Status(models.TextChoices):
        NORMAL = "normal", "正常"
        MAINTENANCE = "maintenance", "维修中"
        DISABLED = "disabled", "停用"

    plate_number = models.CharField("车牌号码", max_length=20, unique=True)
    brand_model = models.CharField("品牌型号", max_length=100)
    vehicle_type = models.CharField("车辆类型", max_length=50)
    capacity = models.PositiveIntegerField(
        "核定载客人数",
        validators=[MinValueValidator(1)]
    )
    purchased_on = models.DateField("购买日期", null=True, blank=True)
    status = models.CharField(
        "车辆状态",
        max_length=20,
        choices=Status.choices,
        default=Status.NORMAL
    )
    notes = models.TextField("备注", blank=True)

    created_at = models.DateTimeField("创建时间", auto_now_add=True)
    updated_at = models.DateTimeField("更新时间", auto_now=True)

    class Meta:
        verbose_name = "车辆档案"
        verbose_name_plural = "车辆档案"
        ordering = ["plate_number"]

    def __str__(self):
        return f"{self.plate_number} - {self.brand_model}"

    @property
    def can_be_scheduled(self):
        return self.status == self.Status.NORMAL


class VehicleMaintenance(models.Model):
    vehicle = models.ForeignKey(
        Vehicle,
        on_delete=models.PROTECT,
        related_name="maintenance_records",
        verbose_name="车辆"
    )
    maintenance_date = models.DateField("维修日期")
    reason = models.TextField("维修原因")
    cost = models.DecimalField(
        "维修费用",
        max_digits=10,
        decimal_places=2,
        default=0,
        validators=[MinValueValidator(0)]
    )
    result = models.TextField("维修结果", blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="vehicle_maintenance_records",
        verbose_name="登记人"
    )
    created_at = models.DateTimeField("记录时间", auto_now_add=True)

    class Meta:
        verbose_name = "车辆维修记录"
        verbose_name_plural = "车辆维修记录"
        ordering = ["-maintenance_date", "-created_at"]

    def __str__(self):
        return f"{self.vehicle.plate_number} - {self.maintenance_date}"


class VehicleIncident(models.Model):

    class IncidentType(models.TextChoices):
        BREAKDOWN = "breakdown", "车辆故障"
        ACCIDENT = "accident", "交通事故"
        STUDENT_ABSENT = "student_absent", "学生未到站"
        STUDENT_UNWELL = "student_unwell", "学生身体不适"
        STUDENT_SAFETY = "student_safety", "学生安全异常"
        TRAFFIC_DELAY = "traffic_delay", "交通延误"
        TEMPORARY_CHANGE = "temporary_change", "临时换车"
        OTHER = "other", "其他异常"

    class Status(models.TextChoices):
        PENDING = "pending", "待处理"
        PROCESSING = "processing", "处理中"
        RESOLVED = "resolved", "已处理"

    vehicle = models.ForeignKey(
        Vehicle,
        on_delete=models.PROTECT,
        related_name="incident_records",
        verbose_name="关联车辆"
    )
    task = models.ForeignKey(
        "transport.TransportTask",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="vehicle_incidents",
        verbose_name="关联出车任务",
    )
    student = models.ForeignKey(
        "students.Student",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="transport_incidents",
        verbose_name="涉及学生",
    )
    incident_type = models.CharField(
        "异常类型",
        max_length=30,
        choices=IncidentType.choices
    )
    occurred_at = models.DateTimeField("发生时间")
    location = models.CharField("发生地点", max_length=200, blank=True)
    description = models.TextField("异常情况")
    handling_result = models.TextField("处理结果", blank=True)
    status = models.CharField(
        "处理状态",
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING
    )
    reporter = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reported_vehicle_incidents",
        verbose_name="报告人"
    )
    handled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="handled_vehicle_incidents",
        verbose_name="处理人"
    )
    handled_at = models.DateTimeField("处理时间", null=True, blank=True)
    created_at = models.DateTimeField("登记时间", auto_now_add=True)

    class Meta:
        verbose_name = "车辆异常记录"
        verbose_name_plural = "车辆异常记录"
        ordering = ["-occurred_at"]

    def __str__(self):
        return f"{self.vehicle.plate_number} - {self.get_incident_type_display()}"


class VehicleStatusHistory(models.Model):
    vehicle = models.ForeignKey(
        Vehicle,
        on_delete=models.PROTECT,
        related_name="status_history",
        verbose_name="车辆"
    )
    old_status = models.CharField(
        "原状态",
        max_length=20,
        choices=Vehicle.Status.choices
    )
    new_status = models.CharField(
        "新状态",
        max_length=20,
        choices=Vehicle.Status.choices
    )
    operator = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="vehicle_status_changes",
        verbose_name="操作人"
    )
    changed_at = models.DateTimeField("变更时间", auto_now_add=True)
    notes = models.TextField("变更原因", blank=True)

    class Meta:
        verbose_name = "车辆状态变更记录"
        verbose_name_plural = "车辆状态变更记录"
        ordering = ["-changed_at"]

    def __str__(self):
        return f"{self.vehicle.plate_number}：{self.get_old_status_display()} → {self.get_new_status_display()}"
