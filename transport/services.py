import uuid

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.db.models import Q

from drivers.models import Driver
from vehicles.models import Vehicle
from routes.models import Route, Stop
from students.models import Student
from notifications.services import create_parent_notifications

from .models import (
    TransportTask,
    TransportTaskStudent,
    TransportTaskStudentEvent,
    StudentTransportArrangement,
    TransportSchedule,
)


def build_route_snapshot(route, direction=None):
    """
    创建任务专属路线快照。
    上学按路线原始顺序行驶，放学按相反顺序行驶。
    不修改 Route 和 RouteStop 的规范路线数据。
    """
    route = Route.objects.select_related(
        "start_stop",
        "end_stop",
    ).get(pk=route.pk)

    route_stops = list(
        route.route_stops
        .select_related("stop")
        .order_by("sequence")
    )

    is_afternoon = direction == TransportTask.Direction.AFTERNOON

    if is_afternoon:
        route_stops.reverse()
        start_stop = route.end_stop
        start_stop_id = route.end_stop_id
        end_stop = route.start_stop
        end_stop_id = route.start_stop_id
    else:
        start_stop = route.start_stop
        start_stop_id = route.start_stop_id
        end_stop = route.end_stop
        end_stop_id = route.end_stop_id

    return {
        "route_code": route.route_code,
        "name": route.name,
        "start_stop": start_stop.name,
        "start_stop_id": start_stop_id,
        "end_stop": end_stop.name,
        "end_stop_id": end_stop_id,
        "estimated_minutes": route.estimated_minutes,
        "stops": [
            {
                "route_stop_id": item.pk,
                "stop_id": item.stop_id,
                "sequence": index,
                "name": item.stop.name,
                "address": item.stop.address,
                "latitude": (
                    str(item.stop.latitude)
                    if item.stop.latitude is not None
                    else None
                ),
                "longitude": (
                    str(item.stop.longitude)
                    if item.stop.longitude is not None
                    else None
                ),
                "estimated_arrival_minutes": item.estimated_arrival_minutes,
            }
            for index, item in enumerate(route_stops, start=1)
        ],
    }

@transaction.atomic
def create_transport_task(
    direction,
    driver_id,
    vehicle_id,
    route_id,
    scheduled_start,
    scheduled_end,
    schedule_id=None,
    operator=None,
    notes=""
):
    if scheduled_start >= scheduled_end:
        raise ValidationError("预计结束时间必须晚于计划出车时间。")

    schedule = None

    if direction == TransportTask.Direction.TEMPORARY:
        if schedule_id is not None:
            raise ValidationError("临时任务不能绑定固定乘车班次。")
    elif direction in (
        TransportTask.Direction.MORNING,
        TransportTask.Direction.AFTERNOON,
    ):
        if not schedule_id:
            raise ValidationError("上学和放学任务必须选择乘车班次。")

        try:
            schedule = TransportSchedule.objects.get(
                pk=schedule_id,
                is_active=True,
            )
        except TransportSchedule.DoesNotExist:
            raise ValidationError("所选乘车班次不存在或已经停用。")

        if schedule.direction != direction:
            raise ValidationError("所选班次与任务方向不一致。")

        local_start = timezone.localtime(scheduled_start)
        actual_time = local_start.time().replace(
            tzinfo=None, second=0, microsecond=0
        )
        if actual_time != schedule.departure_time:
            raise ValidationError(
                f"计划出车时间必须与班次时间一致：{schedule.departure_time.strftime('%H:%M')}。"
            )
    else:
        raise ValidationError("无效的出车任务方向。")

    driver = Driver.objects.select_for_update().get(pk=driver_id)
    vehicle = Vehicle.objects.select_for_update().get(pk=vehicle_id)
    route = Route.objects.select_related(
        "start_stop",
        "end_stop"
    ).get(pk=route_id)

    if not driver.can_be_scheduled:
        raise ValidationError("该司机当前状态异常或驾驶证已过期，不能安排出车。")

    if not vehicle.can_be_scheduled:
        raise ValidationError("该车辆当前不是正常状态，不能安排出车。")

    if not route.can_be_used:
        raise ValidationError("该路线或起终点站点已停用，不能安排出车。")

    if TransportTask.objects.filter(
        driver=driver,
        scheduled_start__lt=scheduled_end,
        scheduled_end__gt=scheduled_start,
    ).exclude(
        status=TransportTask.Status.CANCELLED
    ).exists():
        raise ValidationError("该司机在此时间段已有出车任务。")

    if TransportTask.objects.filter(
        vehicle=vehicle,
        scheduled_start__lt=scheduled_end,
        scheduled_end__gt=scheduled_start,
    ).exclude(
        status=TransportTask.Status.CANCELLED
    ).exists():
        raise ValidationError("该车辆在此时间段已有出车任务。")

    task = TransportTask.objects.create(
        task_no="TASK" + timezone.localtime().strftime("%Y%m%d") + uuid.uuid4().hex[:8].upper(),
        direction=direction,
        schedule=schedule,
        driver=driver,
        vehicle=vehicle,
        route=route,
        scheduled_start=scheduled_start,
        scheduled_end=scheduled_end,
        route_snapshot=build_route_snapshot(route, direction),
        created_by=operator,
        notes=notes,
    )

    return task


@transaction.atomic
def assign_student_to_task(
    task_id,
    student_id,
    pickup_stop_id,
    dropoff_stop_id
):
    task = TransportTask.objects.select_for_update().get(pk=task_id)

    if task.status != TransportTask.Status.PENDING:
        raise ValidationError("只有待出车任务可以调整学生名单。")

    student = Student.objects.get(pk=student_id)

    if student.status != Student.Status.ACTIVE:
        raise ValidationError("该学生当前不是正常在读状态，不能加入出车任务。")

    pickup = Stop.objects.get(pk=pickup_stop_id)
    dropoff = Stop.objects.get(pk=dropoff_stop_id)

    try:
        route_stops = {
            int(item["stop_id"]): int(item["sequence"])
            for item in task.route_snapshot.get("stops", [])
        }
    except (KeyError, TypeError, ValueError):
        raise ValidationError("任务路线快照异常，无法确认学生上下车顺序。")

    if pickup.pk not in route_stops or dropoff.pk not in route_stops:
        raise ValidationError("学生上下车站点必须属于当前任务路线快照。")

    if route_stops[pickup.pk] >= route_stops[dropoff.pk]:
        raise ValidationError("按照当前任务行驶方向，上车站点必须位于下车站点之前。")

    if task.task_students.filter(student=student).exists():
        raise ValidationError("该学生已经在此任务名单中。")

    if task.task_students.count() >= task.vehicle.capacity:
        raise ValidationError("当前任务人数已达到车辆核定载客人数。")

    return TransportTaskStudent.objects.create(
        task=task,
        student=student,
        pickup_stop=pickup,
        dropoff_stop=dropoff,
    )



def preview_arrangement_matches(task_id):
    """
    根据出车任务预览符合条件的长期乘车安排。
    本函数只读取数据，不修改正式任务学生名单。
    """
    task = (
        TransportTask.objects
        .select_related("route", "vehicle", "schedule")
        .get(pk=task_id)
    )

    if task.status != TransportTask.Status.PENDING:
        raise ValidationError("只有待出车任务可以进行学生名单匹配预览。")

    if task.direction == TransportTask.Direction.TEMPORARY:
        raise ValidationError("临时任务不支持自动匹配长期乘车安排。")

    if task.direction not in (
        TransportTask.Direction.MORNING,
        TransportTask.Direction.AFTERNOON,
    ):
        raise ValidationError("任务方向不正确，无法匹配长期乘车安排。")

    if not task.schedule_id:
        raise ValidationError("该任务尚未绑定乘车班次，无法自动匹配长期乘车安排。")

    route_stops = task.route_snapshot.get("stops", [])

    if len(route_stops) < 2:
        raise ValidationError("任务路线快照不完整，至少需要两个站点。")

    try:
        ordered_stops = sorted(
            route_stops,
            key=lambda item: int(item["sequence"]),
        )

        stop_sequences = {
            int(item["stop_id"]): int(item["sequence"])
            for item in ordered_stops
        }
    except (KeyError, TypeError, ValueError):
        raise ValidationError(
            "任务路线快照缺少有效的站点 ID 或站点顺序，无法自动匹配。"
        )

    if len(stop_sequences) != len(route_stops):
        raise ValidationError("任务路线快照存在重复或无效的站点 ID。")

    task_date = timezone.localtime(task.scheduled_start).date()
    weekday = task_date.weekday()

    direction_map = {
        TransportTask.Direction.MORNING:
            StudentTransportArrangement.Direction.MORNING,
        TransportTask.Direction.AFTERNOON:
            StudentTransportArrangement.Direction.AFTERNOON,
    }

    arrangement_direction = direction_map[task.direction]

    arrangements = (
        StudentTransportArrangement.objects
        .filter(
            direction=arrangement_direction,
            weekday=weekday,
            route_id=task.route_id,
            schedule_id=task.schedule_id,
            status=StudentTransportArrangement.Status.ACTIVE,
            effective_from__lte=task_date,
        )
        .filter(
            Q(effective_to__isnull=True)
            | Q(effective_to__gte=task_date)
        )
        .select_related(
            "student",
            "route",
            "pickup_stop",
            "dropoff_stop",
            "preferred_vehicle",
        )
        .order_by("student__student_no")
    )

    existing_records = list(
        task.task_students.select_related(
            "student",
            "pickup_stop",
            "dropoff_stop",
        )
    )

    existing_student_ids = {
        record.student_id for record in existing_records
    }
    candidate_student_ids = set()

    candidates = []
    skipped = []

    for arrangement in arrangements:
        student = arrangement.student

        if student.pk in existing_student_ids:
            continue

        if student.pk in candidate_student_ids:
            skipped.append({
                "student": student,
                "reason": "该学生已有一条符合条件的安排，不重复加入",
            })
            continue

        if student.status != Student.Status.ACTIVE:
            skipped.append({
                "student": student,
                "reason": "学生当前不是正常在读状态",
            })
            continue

        if (
            arrangement.preferred_vehicle_id
            and arrangement.preferred_vehicle_id != task.vehicle_id
        ):
            skipped.append({
                "student": student,
                "reason": "该安排指定的优先车辆与当前任务车辆不同",
            })
            continue

        pickup_id = arrangement.pickup_stop_id
        dropoff_id = arrangement.dropoff_stop_id

        if pickup_id not in stop_sequences:
            skipped.append({
                "student": student,
                "reason": "上车站点不在任务路线快照中",
            })
            continue

        if dropoff_id not in stop_sequences:
            skipped.append({
                "student": student,
                "reason": "下车站点不在任务路线快照中",
            })
            continue

        pickup_sequence = stop_sequences[pickup_id]
        dropoff_sequence = stop_sequences[dropoff_id]

        if pickup_sequence >= dropoff_sequence:
            skipped.append({
                "student": student,
                "reason": "上车站点必须位于下车站点之前",
            })
            continue

        candidates.append({
            "arrangement": arrangement,
            "student": student,
            "pickup_sequence": pickup_sequence,
            "dropoff_sequence": dropoff_sequence,
        })
        candidate_student_ids.add(student.pk)

    # 检查任务中已有学生的上下车站点和顺序仍然有效
    for record in existing_records:
        if (
            record.pickup_stop_id not in stop_sequences
            or record.dropoff_stop_id not in stop_sequences
        ):
            raise ValidationError(
                f"任务中已有学生 {record.student.name} 的上下车站点"
                "不在任务路线快照中，无法进行容量校验。"
            )

        if (
            stop_sequences[record.pickup_stop_id]
            >= stop_sequences[record.dropoff_stop_id]
        ):
            raise ValidationError(
                f"任务中已有学生 {record.student.name} 的上下车顺序异常。"
            )

    existing_student_count = len(existing_records)
    candidate_count = len(candidates)
    total_student_count = existing_student_count + candidate_count
    capacity = task.vehicle.capacity
    capacity_ok = total_student_count <= capacity
    remaining_seats = max(capacity - total_student_count, 0)

    return {
        "task": task,
        "task_date": task_date,
        "weekday_label": dict(
            StudentTransportArrangement.WEEKDAYS
        ).get(weekday, ""),
        "candidates": candidates,
        "skipped": skipped,
        "capacity": capacity,
        "capacity_ok": capacity_ok,
        "already_added": existing_records,
        "existing_student_count": existing_student_count,
        "candidate_count": candidate_count,
        "total_student_count": total_student_count,
        "remaining_seats": remaining_seats,
    }


def confirm_arrangement_matches(task_id):
    """
    重新执行自动匹配和容量校验，通过后一次性加入正式任务名单。
    """
    task = (
        TransportTask.objects
        .select_for_update()
        .get(pk=task_id)
    )

    if task.status != TransportTask.Status.PENDING:
        raise ValidationError("任务状态已发生变化，只有待出车任务可以确认名单。")

    result = preview_arrangement_matches(task.pk)

    if not result["candidates"]:
        raise ValidationError("没有符合条件的学生，无需确认。")

    if not result["capacity_ok"]:
        raise ValidationError("任务学生总人数超过车辆核定载客人数，不能确认加入。")

    records = []

    for item in result["candidates"]:
        arrangement = item["arrangement"]

        records.append(
            TransportTaskStudent(
                task=task,
                student=item["student"],
                pickup_stop=arrangement.pickup_stop,
                dropoff_stop=arrangement.dropoff_stop,
            )
        )

    TransportTaskStudent.objects.bulk_create(records)

    return len(records)


@transaction.atomic
def start_transport_task(task_id, driver_user):
    """
    司机本人登记开始出车。
    只能将待出车任务变更为执行中。
    """
    try:
        task = (
            TransportTask.objects
            .select_for_update()
            .select_related("driver", "vehicle")
            .get(pk=task_id, driver__user=driver_user)
        )
    except TransportTask.DoesNotExist:
        raise ValidationError("任务不存在，或您无权操作该任务。")

    if task.status != TransportTask.Status.PENDING:
        raise ValidationError("只有待出车任务可以登记开始出车。")

    if not task.driver.can_be_scheduled:
        raise ValidationError("您的司机档案状态异常或驾驶证已过期，不能出车。")

    if not task.vehicle.can_be_scheduled:
        raise ValidationError("当前车辆状态异常，不能出车。")

    task.actual_start = timezone.now()
    task.status = TransportTask.Status.IN_PROGRESS
    task.save(update_fields=["actual_start", "status", "updated_at"])

    return task


@transaction.atomic
def finish_transport_task(task_id, driver_user):
    """司机本人登记结束返程，并检查所有学生的上下车状态。"""
    try:
        task = (
            TransportTask.objects
            .select_for_update()
            .get(pk=task_id, driver__user=driver_user)
        )
    except TransportTask.DoesNotExist:
        raise ValidationError("任务不存在，或您无权操作该任务。")

    if task.status != TransportTask.Status.IN_PROGRESS:
        raise ValidationError("只有执行中的任务可以登记结束返程。")

    if not task.actual_start:
        raise ValidationError("该任务尚未登记实际出车时间，不能结束返程。")

    unresolved_boarding = list(
        task.task_students.filter(
            boarding_status__in=[
                TransportTaskStudent.BoardingStatus.PENDING,
                TransportTaskStudent.BoardingStatus.EXCEPTION,
            ]
        ).values_list("student__name", flat=True)
    )

    unresolved_alighting = list(
        task.task_students.filter(
            boarding_status=TransportTaskStudent.BoardingStatus.BOARDED,
        ).exclude(
            alighting_status=TransportTaskStudent.AlightingStatus.ALIGHTED,
        ).values_list("student__name", flat=True)
    )

    unresolved_names = list(dict.fromkeys(
        unresolved_boarding + unresolved_alighting
    ))

    if unresolved_names:
        raise ValidationError(
            "还有学生未完成上下车确认，不能结束任务："
            + "、".join(unresolved_names)
        )

    task.actual_end = timezone.now()
    task.status = TransportTask.Status.COMPLETED
    task.save(update_fields=["actual_end", "status", "updated_at"])

    return task


def _get_driver_task_student(task_id, record_id, driver_user):
    """锁定并验证司机本人任务中的学生记录。"""
    try:
        task = (
            TransportTask.objects
            .select_for_update()
            .get(pk=task_id, driver__user=driver_user)
        )
    except TransportTask.DoesNotExist:
        raise ValidationError("任务不存在，或您无权操作该任务。")

    if task.status != TransportTask.Status.IN_PROGRESS:
        raise ValidationError("只有执行中的任务可以登记学生上下车。")

    try:
        record = (
            TransportTaskStudent.objects
            .select_for_update()
            .select_related("student")
            .get(pk=record_id, task=task)
        )
    except TransportTaskStudent.DoesNotExist:
        raise ValidationError("该学生不属于当前出车任务。")

    return task, record


def _validate_task_snapshot_stop(task, stop_id):
    """确保操作站点存在于任务创建时保存的路线快照中。"""
    try:
        snapshot_stop_ids = {
            int(item["stop_id"])
            for item in task.route_snapshot.get("stops", [])
        }
    except (KeyError, TypeError, ValueError):
        raise ValidationError("任务路线快照异常，无法确认操作站点。")

    if stop_id not in snapshot_stop_ids:
        raise ValidationError("该站点不属于当前任务的路线快照。")


@transaction.atomic
def record_student_boarding(
    task_id,
    record_id,
    driver_user,
    stop_id,
    action,
    notes="",
):
    """在学生指定上车站点登记已上车或未乘车。"""
    task, record = _get_driver_task_student(
        task_id, record_id, driver_user
    )

    if stop_id != record.pickup_stop_id:
        raise ValidationError("只能在该学生指定的上车站点进行登记。")

    _validate_task_snapshot_stop(task, stop_id)

    if record.boarding_status != TransportTaskStudent.BoardingStatus.PENDING:
        raise ValidationError("该学生的上车状态已经登记，不能重复操作。")

    if action == "boarded":
        new_status = TransportTaskStudent.BoardingStatus.BOARDED
    elif action == "not_boarded":
        new_status = TransportTaskStudent.BoardingStatus.NOT_BOARDED
        if not notes.strip():
            raise ValidationError("登记学生未乘车时，必须填写原因。")
    else:
        raise ValidationError("无效的上车登记操作。")

    previous_status = record.boarding_status
    record.boarding_status = new_status
    record.notes = notes.strip()

    update_fields = ["boarding_status", "notes"]

    if action == "boarded":
        record.boarded_at = timezone.now()
        update_fields.append("boarded_at")

    record.save(update_fields=update_fields)

    event = TransportTaskStudentEvent.objects.create(
        task_student=record,
        stop_id=stop_id,
        action=action,
        previous_status=previous_status,
        new_status=new_status,
        operator=driver_user,
        notes=notes.strip(),
    )
    create_parent_notifications(event)

    return record


@transaction.atomic
def record_student_alighting(
    task_id,
    record_id,
    driver_user,
    stop_id,
    action,
    notes="",
):
    """在学生指定下车站点登记已下车或未下车。"""
    task, record = _get_driver_task_student(
        task_id, record_id, driver_user
    )

    if stop_id != record.dropoff_stop_id:
        raise ValidationError("只能在该学生指定的下车站点进行登记。")

    _validate_task_snapshot_stop(task, stop_id)

    if record.boarding_status != TransportTaskStudent.BoardingStatus.BOARDED:
        raise ValidationError("只有已经确认上车的学生才能登记下车。")

    if record.alighting_status != TransportTaskStudent.AlightingStatus.PENDING:
        raise ValidationError("该学生的下车状态已经登记，不能重复操作。")

    if action == "alighted":
        new_status = TransportTaskStudent.AlightingStatus.ALIGHTED
    elif action == "not_alighted":
        new_status = TransportTaskStudent.AlightingStatus.NOT_ALIGHTED
        if not notes.strip():
            raise ValidationError("登记学生未下车时，必须填写原因。")
    else:
        raise ValidationError("无效的下车登记操作。")

    previous_status = record.alighting_status
    record.alighting_status = new_status
    record.notes = notes.strip()

    update_fields = ["alighting_status", "notes"]

    if action == "alighted":
        record.alighted_at = timezone.now()
        update_fields.append("alighted_at")

    record.save(update_fields=update_fields)

    event = TransportTaskStudentEvent.objects.create(
        task_student=record,
        stop_id=stop_id,
        action=action,
        previous_status=previous_status,
        new_status=new_status,
        operator=driver_user,
        notes=notes.strip(),
    )
    create_parent_notifications(event)

    return record
