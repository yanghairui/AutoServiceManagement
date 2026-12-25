import uuid

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models


def generate_route_code():
    return "RT" + uuid.uuid4().hex[:10].upper()


class Stop(models.Model):

    class Status(models.TextChoices):
        ACTIVE = "active", "启用"
        INACTIVE = "inactive", "停用"

    name = models.CharField("站点名称", max_length=100)
    address = models.CharField("详细地址", max_length=255)
    latitude = models.DecimalField(
        "纬度",
        max_digits=10,
        decimal_places=7,
        null=True,
        blank=True
    )
    longitude = models.DecimalField(
        "经度",
        max_digits=10,
        decimal_places=7,
        null=True,
        blank=True
    )
    status = models.CharField(
        "站点状态",
        max_length=20,
        choices=Status.choices,
        default=Status.ACTIVE
    )
    notes = models.TextField("备注", blank=True)
    created_at = models.DateTimeField("创建时间", auto_now_add=True)
    updated_at = models.DateTimeField("更新时间", auto_now=True)

    class Meta:
        verbose_name = "站点档案"
        verbose_name_plural = "站点档案"
        ordering = ["name"]

    def __str__(self):
        return self.name


class Route(models.Model):

    class RouteType(models.TextChoices):
        DAILY = "daily", "日常路线"
        TEMPORARY = "temporary", "临时路线"

    class Status(models.TextChoices):
        ACTIVE = "active", "启用"
        INACTIVE = "inactive", "停用"

    route_code = models.CharField(
        "路线编号",
        max_length=20,
        unique=True,
        default=generate_route_code,
        editable=False
    )
    name = models.CharField("路线名称", max_length=100)
    route_type = models.CharField(
        "路线类型",
        max_length=20,
        choices=RouteType.choices,
        default=RouteType.DAILY
    )
    start_stop = models.ForeignKey(
        Stop,
        on_delete=models.PROTECT,
        related_name="starting_routes",
        verbose_name="起点"
    )
    end_stop = models.ForeignKey(
        Stop,
        on_delete=models.PROTECT,
        related_name="ending_routes",
        verbose_name="终点"
    )
    estimated_minutes = models.PositiveIntegerField(
        "预计运行时间（分钟）",
        validators=[MinValueValidator(1)]
    )
    status = models.CharField(
        "路线状态",
        max_length=20,
        choices=Status.choices,
        default=Status.ACTIVE
    )
    notes = models.TextField("备注", blank=True)
    created_at = models.DateTimeField("创建时间", auto_now_add=True)
    updated_at = models.DateTimeField("更新时间", auto_now=True)

    class Meta:
        verbose_name = "路线档案"
        verbose_name_plural = "路线档案"
        ordering = ["route_code"]

    def __str__(self):
        return f"{self.route_code} - {self.name}"

    @property
    def can_be_used(self):
        if (
            self.status != self.Status.ACTIVE
            or self.start_stop.status != Stop.Status.ACTIVE
            or self.end_stop.status != Stop.Status.ACTIVE
        ):
            return False

        route_stops = self.route_stops.select_related("stop")
        if route_stops.count() < 2:
            return False

        return all(
            item.stop.status == Stop.Status.ACTIVE
            for item in route_stops
        )


class RouteStop(models.Model):
    route = models.ForeignKey(
        Route,
        on_delete=models.CASCADE,
        related_name="route_stops",
        verbose_name="所属路线"
    )
    stop = models.ForeignKey(
        Stop,
        on_delete=models.PROTECT,
        related_name="route_appearances",
        verbose_name="站点"
    )
    sequence = models.PositiveIntegerField(
        "站点顺序",
        validators=[MinValueValidator(1)]
    )
    estimated_arrival_minutes = models.PositiveIntegerField(
        "从起点出发预计到达分钟数",
        null=True,
        blank=True
    )
    notes = models.CharField("备注", max_length=255, blank=True)

    class Meta:
        verbose_name = "路线站点"
        verbose_name_plural = "路线站点"
        ordering = ["sequence"]
        constraints = [
            models.UniqueConstraint(
                fields=["route", "sequence"],
                name="unique_route_stop_sequence"
            ),
            models.UniqueConstraint(
                fields=["route", "stop"],
                name="unique_route_stop_stop"
            )
        ]

    def __str__(self):
        return f"{self.route.name} - {self.sequence}. {self.stop.name}"


class RouteVersion(models.Model):
    route = models.ForeignKey(
        Route,
        on_delete=models.PROTECT,
        related_name="versions",
        verbose_name="所属路线"
    )
    version_number = models.PositiveIntegerField("版本号")
    snapshot = models.JSONField("路线快照")
    change_notes = models.CharField(
        "变更说明",
        max_length=255,
        blank=True
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_route_versions",
        verbose_name="操作人"
    )
    created_at = models.DateTimeField("版本创建时间", auto_now_add=True)

    class Meta:
        verbose_name = "路线版本历史"
        verbose_name_plural = "路线版本历史"
        ordering = ["-version_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["route", "version_number"],
                name="unique_route_version_number"
            )
        ]

    def __str__(self):
        return f"{self.route.name} - V{self.version_number}"
