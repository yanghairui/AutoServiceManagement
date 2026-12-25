from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models




class TransportSchedule(models.Model):
    """系统统一维护的上学、放学发车班次。"""

    class Direction(models.TextChoices):
        MORNING = "morning", "上学"
        AFTERNOON = "afternoon", "放学"

    direction = models.CharField(
        "乘车方向",
        max_length=20,
        choices=Direction.choices,
    )
    departure_time = models.TimeField("计划发车时间")
    is_active = models.BooleanField("是否启用", default=True)
    sort_order = models.PositiveSmallIntegerField("排序", default=0)
    created_at = models.DateTimeField("创建时间", auto_now_add=True)

    class Meta:
        verbose_name = "乘车发车班次"
        verbose_name_plural = "乘车发车班次"
        ordering = ["direction", "sort_order", "departure_time"]
        constraints = [
            models.UniqueConstraint(
                fields=["direction", "departure_time"],
                name="unique_transport_schedule_direction_time",
            )
        ]

    def __str__(self):
        return self.departure_time.strftime("%H:%M")


class StudentTransportArrangement(models.Model):

    class Direction(models.TextChoices):
        MORNING = "morning", "上学"
        AFTERNOON = "afternoon", "放学"

    class Status(models.TextChoices):
        ACTIVE = "active", "启用"
        INACTIVE = "inactive", "停用"

    WEEKDAYS = [
        (0, "星期一"),
        (1, "星期二"),
        (2, "星期三"),
        (3, "星期四"),
        (4, "星期五"),
        (5, "星期六"),
        (6, "星期日"),
    ]

    schedule = models.ForeignKey(
        "transport.TransportSchedule",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="arrangements",
        verbose_name="乘车班次",
    )

    student = models.ForeignKey(
        "students.Student",
        on_delete=models.PROTECT,
        related_name="transport_arrangements",
        verbose_name="学生"
    )
    direction = models.CharField(
        "乘车方向",
        max_length=20,
        choices=Direction.choices
    )
    weekday = models.PositiveSmallIntegerField(
        "星期",
        choices=WEEKDAYS
    )
    route = models.ForeignKey(
        "routes.Route",
        on_delete=models.PROTECT,
        related_name="student_arrangements",
        verbose_name="乘车路线"
    )
    pickup_stop = models.ForeignKey(
        "routes.Stop",
        on_delete=models.PROTECT,
        related_name="student_pickup_arrangements",
        verbose_name="上车站点"
    )
    dropoff_stop = models.ForeignKey(
        "routes.Stop",
        on_delete=models.PROTECT,
        related_name="student_dropoff_arrangements",
        verbose_name="下车站点"
    )
    preferred_vehicle = models.ForeignKey(
        "vehicles.Vehicle",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="preferred_student_arrangements",
        verbose_name="优先安排车辆"
    )
    effective_from = models.DateField("生效日期")
    effective_to = models.DateField(
        "结束日期",
        null=True,
        blank=True
    )
    status = models.CharField(
        "安排状态",
        max_length=20,
        choices=Status.choices,
        default=Status.ACTIVE
    )
    notes = models.TextField("备注", blank=True)
    created_at = models.DateTimeField("创建时间", auto_now_add=True)
    updated_at = models.DateTimeField("更新时间", auto_now=True)

    class Meta:
        verbose_name = "学生固定乘车安排"
        verbose_name_plural = "学生固定乘车安排"
        ordering = ["student", "weekday", "direction"]

    def __str__(self):
        return f"{self.student.name} - {self.get_direction_display()} - {self.get_weekday_display()}"


class TransportTask(models.Model):

    class Direction(models.TextChoices):
        MORNING = "morning", "上学"
        AFTERNOON = "afternoon", "放学"
        TEMPORARY = "temporary", "临时任务"

    class Status(models.TextChoices):
        PENDING = "pending", "待出车"
        IN_PROGRESS = "in_progress", "执行中"
        COMPLETED = "completed", "已完成"
        CANCELLED = "cancelled", "已取消"
        ABNORMAL = "abnormal", "异常结束"

    task_no = models.CharField(
        "任务编号",
        max_length=40,
        unique=True,
        editable=False
    )
    direction = models.CharField(
        "任务方向",
        max_length=20,
        choices=Direction.choices
    )
    schedule = models.ForeignKey(
        "transport.TransportSchedule",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="tasks",
        verbose_name="对应发车班次",
    )

    driver = models.ForeignKey(
        "drivers.Driver",
        on_delete=models.PROTECT,
        related_name="transport_tasks",
        verbose_name="执行司机"
    )
    vehicle = models.ForeignKey(
        "vehicles.Vehicle",
        on_delete=models.PROTECT,
        related_name="transport_tasks",
        verbose_name="执行车辆"
    )
    route = models.ForeignKey(
        "routes.Route",
        on_delete=models.PROTECT,
        related_name="transport_tasks",
        verbose_name="执行路线"
    )
    scheduled_start = models.DateTimeField("计划出车时间")
    scheduled_end = models.DateTimeField("预计结束时间")
    actual_start = models.DateTimeField(
        "实际出车时间",
        null=True,
        blank=True
    )
    actual_end = models.DateTimeField(
        "实际返回时间",
        null=True,
        blank=True
    )
    status = models.CharField(
        "任务状态",
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING
    )
    route_snapshot = models.JSONField(
        "路线快照",
        default=dict,
        blank=True
    )
    notes = models.TextField("备注", blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_transport_tasks",
        verbose_name="创建人"
    )
    created_at = models.DateTimeField("创建时间", auto_now_add=True)
    updated_at = models.DateTimeField("更新时间", auto_now=True)

    class Meta:
        verbose_name = "出车任务"
        verbose_name_plural = "出车任务"
        ordering = ["-scheduled_start"]

    def __str__(self):
        return self.task_no

    @property
    def student_count(self):
        return self.task_students.count()


class TransportTaskStudent(models.Model):

    class BoardingStatus(models.TextChoices):
        PENDING = "pending", "待上车"
        BOARDED = "boarded", "已上车"
        NOT_BOARDED = "not_boarded", "未乘车"
        EXCEPTION = "exception", "异常待处理"

    class AlightingStatus(models.TextChoices):
        PENDING = "pending", "待下车"
        ALIGHTED = "alighted", "已下车"
        NOT_ALIGHTED = "not_alighted", "未下车"
        EXCEPTION = "exception", "异常待处理"

    task = models.ForeignKey(
        TransportTask,
        on_delete=models.PROTECT,
        related_name="task_students",
        verbose_name="出车任务"
    )
    student = models.ForeignKey(
        "students.Student",
        on_delete=models.PROTECT,
        related_name="transport_task_records",
        verbose_name="学生"
    )
    pickup_stop = models.ForeignKey(
        "routes.Stop",
        on_delete=models.PROTECT,
        related_name="task_student_pickups",
        verbose_name="上车站点"
    )
    dropoff_stop = models.ForeignKey(
        "routes.Stop",
        on_delete=models.PROTECT,
        related_name="task_student_dropoffs",
        verbose_name="下车站点"
    )
    boarding_status = models.CharField(
        "上车状态",
        max_length=20,
        choices=BoardingStatus.choices,
        default=BoardingStatus.PENDING
    )
    alighting_status = models.CharField(
        "下车状态",
        max_length=20,
        choices=AlightingStatus.choices,
        default=AlightingStatus.PENDING
    )
    boarded_at = models.DateTimeField("实际上车时间", null=True, blank=True)
    alighted_at = models.DateTimeField("实际下车时间", null=True, blank=True)
    notes = models.TextField("备注", blank=True)
    created_at = models.DateTimeField("加入任务时间", auto_now_add=True)

    class Meta:
        verbose_name = "任务学生名单"
        verbose_name_plural = "任务学生名单"
        ordering = ["student__student_no"]
        constraints = [
            models.UniqueConstraint(
                fields=["task", "student"],
                name="unique_student_per_transport_task"
            )
        ]

    def __str__(self):
        return f"{self.task.task_no} - {self.student.name}"


class TransportTaskStudentEvent(models.Model):
    """学生上下车操作历史记录。"""

    class Action(models.TextChoices):
        BOARDED = "boarded", "确认已上车"
        NOT_BOARDED = "not_boarded", "登记未乘车"
        ALIGHTED = "alighted", "确认已下车"
        NOT_ALIGHTED = "not_alighted", "登记未下车"

    task_student = models.ForeignKey(
        TransportTaskStudent,
        on_delete=models.PROTECT,
        related_name="events",
        verbose_name="任务学生记录",
    )

    stop = models.ForeignKey(
        "routes.Stop",
        on_delete=models.PROTECT,
        related_name="transport_student_events",
        verbose_name="操作站点",
    )

    action = models.CharField(
        "操作类型",
        max_length=20,
        choices=Action.choices,
    )

    previous_status = models.CharField(
        "操作前状态",
        max_length=20,
    )

    new_status = models.CharField(
        "操作后状态",
        max_length=20,
    )

    operator = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="transport_student_events",
        verbose_name="操作人",
    )

    notes = models.TextField("情况说明", blank=True)

    occurred_at = models.DateTimeField(
        "操作时间",
        auto_now_add=True,
    )

    class Meta:
        verbose_name = "学生上下车操作记录"
        verbose_name_plural = "学生上下车操作记录"
        ordering = ["-occurred_at"]

    def __str__(self):
        return (
            f"{self.task_student.task.task_no} - "
            f"{self.task_student.student.name} - "
            f"{self.get_action_display()}"
        )

class TransportChangeRequest(models.Model):

    class Status(models.TextChoices):
        PENDING = "pending", "待审核"
        APPROVED = "approved", "已通过"
        REJECTED = "rejected", "已拒绝"

    parent = models.ForeignKey(
        "students.ParentProfile",
        on_delete=models.PROTECT,
        related_name="transport_change_requests",
        verbose_name="申请家长",
    )

    student = models.ForeignKey(
        "students.Student",
        on_delete=models.PROTECT,
        related_name="transport_change_requests",
        verbose_name="申请学生",
    )

    original_arrangement = models.ForeignKey(
        StudentTransportArrangement,
        on_delete=models.PROTECT,
        related_name="change_requests",
        verbose_name="原乘车安排",
    )

    request_date = models.DateField(
        "变更日期",
    )

    direction = models.CharField(
        "乘车方向",
        max_length=20,
        choices=StudentTransportArrangement.Direction.choices,
    )

    original_snapshot = models.JSONField(
        "原安排快照",
        default=dict,
        blank=True,
    )

    requested_schedule = models.ForeignKey(
        "transport.TransportSchedule",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="change_requests",
        verbose_name="申请调整后的班次",
    )

    requested_pickup_stop = models.ForeignKey(
        "routes.Stop",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="requested_pickup_changes",
        verbose_name="申请上车站点",
    )

    requested_dropoff_stop = models.ForeignKey(
        "routes.Stop",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="requested_dropoff_changes",
        verbose_name="申请下车站点",
    )

    reason = models.TextField(
        "变更原因",
    )

    status = models.CharField(
        "审核状态",
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )

    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_transport_change_requests",
        verbose_name="审核人员",
    )

    reviewed_at = models.DateTimeField(
        "审核时间",
        null=True,
        blank=True,
    )

    review_notes = models.TextField(
        "审核意见",
        blank=True,
    )

    applied_task_student = models.OneToOneField(
        "transport.TransportTaskStudent",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="change_request",
        verbose_name="实际应用的任务学生记录",
    )

    applied_at = models.DateTimeField(
        "应用时间",
        null=True,
        blank=True,
    )

    created_at = models.DateTimeField(
        "申请时间",
        auto_now_add=True,
    )

    updated_at = models.DateTimeField(
        "更新时间",
        auto_now=True,
    )

    class Meta:
        verbose_name = "临时乘车变更申请"
        verbose_name_plural = "临时乘车变更申请"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["student", "request_date", "direction"],
                condition=models.Q(status__in=["pending", "approved"]),
                name="uniq_change_student_day_dir",
            ),
        ]

    def __str__(self):
        return (
            f"{self.student.name} - "
            f"{self.request_date} - "
            f"{self.get_direction_display()} - "
            f"{self.get_status_display()}"
        )
