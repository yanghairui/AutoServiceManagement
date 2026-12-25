from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from accounts.models import User


DEMO_PASSWORD = "Test@123456"

DEMO_DATA_TARGETS = {
    "drivers": 10,
    "vehicles": 10,
    "stops": 31,
    "routes": 10,
    "route_stops": 40,
    "route_versions": 10,
    "students": 20,
    "parents": 20,
    "schedules": 6,
    "arrangements": 200,
    "tasks": 20,
    "task_students": 40,
    "task_events": 80,
    "parent_notifications": 80,
}

PROTECTED_ROLES = ("admin", "dispatcher")
DEMO_ROLES = ("driver", "student", "parent")


@transaction.atomic
def get_or_create_demo_user(username, role, **extra_fields):
    if role not in DEMO_ROLES:
        raise ValidationError("不允许创建该类型的演示账号。")

    if not username or not username.strip():
        raise ValidationError("演示账号用户名不能为空。")

    username = username.strip()
    user = User.objects.filter(username=username).first()

    if user:
        if user.role != role:
            raise ValidationError(
                f"账号 {username} 已存在，但角色不匹配，停止初始化。"
            )

        expected_fields = {
            **extra_fields,
            "is_active": True,
            "must_change_password": False,
        }

        for field, expected in expected_fields.items():
            actual = getattr(user, field, None)
            if actual != expected:
                raise ValidationError(
                    f"账号 {username} 的字段 {field} 与演示数据预期不一致，"
                    "停止初始化。"
                )

        return user, False

    user = User.objects.create_user(
        username=username,
        password=DEMO_PASSWORD,
        role=role,
        must_change_password=False,
        is_active=True,
        **extra_fields,
    )
    return user, True


def _first_model_choice(model, field_name, index=0):
    choices = [
        value
        for value, label in model._meta.get_field(field_name).choices
        if value not in ("", None)
    ]
    if len(choices) <= index:
        raise ValidationError(
            f"{model.__name__}.{field_name} 缺少可用选项。"
        )
    return choices[index]


@transaction.atomic
def initialize_demo_drivers_and_vehicles():
    from drivers.models import Driver
    from vehicles.models import Vehicle

    today = timezone.localdate()
    full_time = _first_model_choice(Driver, "employment_type", 0)
    part_time = _first_model_choice(Driver, "employment_type", 1)

    created_drivers = 0
    created_vehicles = 0

    for number in range(1, 11):
        username = f"driver{number:03d}"
        phone = f"136000000{number:02d}"
        driver_name = f"演示司机{number:03d}"

        user, _ = get_or_create_demo_user(
            username=username,
            role="driver",
            first_name=driver_name,
            phone=phone,
        )

        driver = Driver.objects.filter(user=user).first()

        if driver is None:
            Driver.objects.create(
                user=user,
                name=driver_name,
                phone=phone,
                employment_type=full_time if number <= 5 else part_time,
                hired_on=today,
                license_number=f"DEMO-LICENSE-{number:03d}",
                license_class="C1",
                license_expiry=today + timedelta(days=3650),
            )
            created_drivers += 1
        elif driver.name != driver_name:
            raise ValidationError(
                f"账号 {username} 已关联其他司机档案，停止初始化。"
            )

        plate = f"演示校车{number:03d}"
        vehicle = Vehicle.objects.filter(plate_number=plate).first()

        if vehicle is None:
            Vehicle.objects.create(
                plate_number=plate,
                brand_model="演示校车",
                vehicle_type=_first_model_choice(Vehicle, "vehicle_type"),
                capacity=19,
                notes="DEMO_INIT：系统演示专用车辆",
            )
            created_vehicles += 1
        elif "DEMO_INIT" not in (vehicle.notes or ""):
            raise ValidationError(
                f"车辆 {plate} 已存在且不是演示数据，停止初始化。"
            )

    return {
        "drivers_created": created_drivers,
        "vehicles_created": created_vehicles,
    }

@transaction.atomic
def initialize_demo_routes_and_stops():
    from routes.models import Stop, Route, RouteStop, RouteVersion

    created_stops = 0
    created_routes = 0
    created_route_stops = 0
    created_versions = 0

    stops = []

    for number in range(1, 32):
        address = f"DEMO_STOP_ADDRESS_{number:03d}"
        stop = Stop.objects.filter(address=address).first()

        if stop is None:
            stop = Stop.objects.create(
                name=f"演示站点{number:02d}",
                address=address,
                notes="DEMO_INIT：系统演示专用站点",
            )
            created_stops += 1
        elif "DEMO_INIT" not in (stop.notes or ""):
            raise ValidationError(
                f"站点地址 {address} 已被非演示数据占用。"
            )

        stops.append(stop)

    for number in range(1, 11):
        route_code = f"DEMO-R{number:03d}"
        route = Route.objects.filter(route_code=route_code).first()

        route_stops = stops[(number - 1) * 3:(number - 1) * 3 + 4]

        if len(route_stops) != 4:
            route_stops = [
                stops[(number - 1) % 31],
                stops[number % 31],
                stops[(number + 1) % 31],
                stops[(number + 2) % 31],
            ]

        if route is None:
            route = Route.objects.create(
                route_code=route_code,
                name=f"演示路线{number:02d}",
                route_type=_first_model_choice(Route, "route_type"),
                start_stop=route_stops[0],
                end_stop=route_stops[-1],
                estimated_minutes=60,
                notes="DEMO_INIT：系统演示专用路线",
            )
            created_routes += 1
        elif "DEMO_INIT" not in (route.notes or ""):
            raise ValidationError(
                f"路线编号 {route_code} 已被非演示数据占用。"
            )

        if route.start_stop_id != route_stops[0].id or route.end_stop_id != route_stops[-1].id:
            raise ValidationError(
                f"演示路线 {route_code} 的起终点与预期不一致。"
            )

        for sequence, stop in enumerate(route_stops, start=1):
            route_stop = RouteStop.objects.filter(
                route=route,
                sequence=sequence,
            ).first()

            if route_stop is None:
                if RouteStop.objects.filter(route=route, stop=stop).exists():
                    raise ValidationError(
                        f"路线 {route_code} 已存在冲突站点关系。"
                    )

                RouteStop.objects.create(
                    route=route,
                    stop=stop,
                    sequence=sequence,
                    estimated_arrival_minutes=(sequence - 1) * 15,
                )
                created_route_stops += 1
            elif route_stop.stop_id != stop.id:
                raise ValidationError(
                    f"路线 {route_code} 的第 {sequence} 站与预期不一致。"
                )

        if not RouteVersion.objects.filter(
            route=route,
            version_number=1,
        ).exists():
            snapshot = {
                "route_code": route.route_code,
                "name": route.name,
                "start_stop": route.start_stop.name,
                "end_stop": route.end_stop.name,
                "estimated_minutes": route.estimated_minutes,
                "stops": [
                    {
                        "stop_id": stop.id,
                        "sequence": sequence,
                        "name": stop.name,
                        "address": stop.address,
                    }
                    for sequence, stop in enumerate(route_stops, start=1)
                ],
            }

            RouteVersion.objects.create(
                route=route,
                version_number=1,
                snapshot=snapshot,
                change_notes="DEMO_INIT：演示路线初始版本",
            )
            created_versions += 1

    return {
        "stops_created": created_stops,
        "routes_created": created_routes,
        "route_stops_created": created_route_stops,
        "route_versions_created": created_versions,
    }

@transaction.atomic
def initialize_demo_schedules():
    from datetime import time
    from transport.models import TransportSchedule

    schedule_specs = [
        ("morning", time(7, 0), 1),
        ("morning", time(7, 30), 2),
        ("morning", time(8, 0), 3),
        ("afternoon", time(16, 0), 4),
        ("afternoon", time(16, 30), 5),
        ("afternoon", time(17, 0), 6),
    ]

    created = 0

    for direction, departure_time, sort_order in schedule_specs:
        schedule, was_created = TransportSchedule.objects.get_or_create(
            direction=direction,
            departure_time=departure_time,
            defaults={
                "is_active": True,
                "sort_order": sort_order,
            },
        )

        if not schedule.is_active:
            raise ValidationError(
                f"演示班次 {direction} {departure_time} 已存在但未启用，停止初始化。"
            )

        if was_created:
            created += 1

    return {"schedules_created": created}

def _required_demo_fields(model, excluded=None):
    """为模型必填字段生成演示数据，兼容模型中的实际字段定义。"""
    from datetime import date, datetime
    from decimal import Decimal
    from django.db import models

    values = {}
    excluded = set(excluded or ())

    for field in model._meta.concrete_fields:
        if (
            field.primary_key
            or field.name in excluded
            or field.name in values
            or field.auto_created
            or field.auto_now
            or field.auto_now_add
            or field.has_default()
            or field.null
            or field.blank
        ):
            continue

        if field.choices:
            values[field.name] = field.choices[0][0]
        elif isinstance(field, models.DateTimeField):
            values[field.name] = timezone.now()
        elif isinstance(field, models.DateField):
            values[field.name] = date.today()
        elif isinstance(field, models.BooleanField):
            values[field.name] = False
        elif isinstance(field, models.IntegerField):
            values[field.name] = 0
        elif isinstance(field, models.DecimalField):
            values[field.name] = Decimal("0")
        elif isinstance(field, models.CharField):
            if field.name in ("school", "school_name"):
                values[field.name] = "演示学校"
            elif field.name in ("class_name", "classroom"):
                values[field.name] = "演示一班"
            elif field.name in ("address",):
                values[field.name] = "演示地址"
            else:
                values[field.name] = "演示数据"

    return values


@transaction.atomic
def initialize_demo_students_and_parents():
    from students.models import Student, ParentProfile, StudentParent

    created_students = 0
    created_parents = 0
    created_relations = 0

    for number in range(1, 21):
        student_name = f"演示学生{number:03d}"
        parent_name = f"演示家长{number:03d}"
        parent_phone = f"137000000{number:02d}"

        student_matches = list(
            Student.objects.filter(name=student_name)[:2]
        )
        if len(student_matches) > 1:
            raise ValidationError(
                f"{student_name} 存在多份档案，停止初始化。"
            )

        if student_matches:
            student = student_matches[0]
            if student.user_id and student.user.role != "student":
                raise ValidationError(
                    f"{student_name} 已关联非学生账号，停止初始化。"
                )
        else:
            values = _required_demo_fields(
                Student,
                excluded={"user", "student_no", "name", "parents"},
            )
            student = Student.objects.create(
                name=student_name,
                **values,
            )
            created_students += 1

        student_user, _ = get_or_create_demo_user(
            username=student.student_no,
            role="student",
            first_name=student_name,
        )

        if student.user_id and student.user_id != student_user.id:
            raise ValidationError(
                f"{student_name} 已关联其他账号，停止初始化。"
            )
        if not student.user_id:
            student.user = student_user
            student.save(update_fields=["user"])

        parent_user, _ = get_or_create_demo_user(
            username=parent_phone,
            role="parent",
            first_name=parent_name,
            phone=parent_phone,
        )

        profile_matches = list(
            ParentProfile.objects.filter(phone=parent_phone)[:2]
        )
        if len(profile_matches) > 1:
            raise ValidationError(
                f"家长手机号 {parent_phone} 对应多份档案，停止初始化。"
            )

        if profile_matches:
            profile = profile_matches[0]
            if profile.user_id and profile.user_id != parent_user.id:
                raise ValidationError(
                    f"家长手机号 {parent_phone} 已关联其他账号，停止初始化。"
                )
            if profile.name != parent_name:
                raise ValidationError(
                    f"家长手机号 {parent_phone} 的姓名与演示资料不一致。"
                )
            if not profile.user_id:
                profile.user = parent_user
                profile.save(update_fields=["user"])
        else:
            values = _required_demo_fields(
                ParentProfile,
                excluded={"user", "name", "phone"},
            )
            profile = ParentProfile.objects.create(
                user=parent_user,
                name=parent_name,
                phone=parent_phone,
                **values,
            )
            created_parents += 1

        relation, relation_created = StudentParent.objects.get_or_create(
            student=student,
            parent=profile,
            defaults={
                "relationship": StudentParent._meta.get_field(
                    "relationship"
                ).choices[0][0],
                "is_primary": True,
            },
        )
        if relation_created:
            created_relations += 1

    return {
        "students_created": created_students,
        "parents_created": created_parents,
        "relations_created": created_relations,
    }

@transaction.atomic
def initialize_demo_arrangements():
    from students.models import Student
    from routes.models import Route, RouteStop
    from transport.models import (
        StudentTransportArrangement,
        TransportSchedule,
    )

    today = timezone.localdate()
    created = 0
    reused = 0

    schedules = {
        direction: list(
            TransportSchedule.objects.filter(
                direction=direction,
                is_active=True,
            ).order_by("departure_time")[:3]
        )
        for direction in ("morning", "afternoon")
    }

    if any(len(items) != 3 for items in schedules.values()):
        raise ValidationError("演示班次不完整，请先准备早晚各3个班次。")

    active_status = _first_model_choice(
        StudentTransportArrangement, "status"
    )

    for number in range(1, 21):
        name = f"演示学生{number:03d}"
        matches = list(Student.objects.filter(name=name)[:2])
        if len(matches) != 1:
            raise ValidationError(
                f"{name} 应有且仅有一份学生档案，当前找到{len(matches)}份。"
            )
        student = matches[0]

        route_number = ((number - 1) % 10) + 1
        route_code = f"DEMO-R{route_number:03d}"
        route = Route.objects.filter(route_code=route_code).first()
        if route is None:
            raise ValidationError(f"找不到演示路线：{route_code}")

        route_stops = list(
            RouteStop.objects.filter(route=route)
            .select_related("stop").order_by("sequence")
        )
        if len(route_stops) != 4:
            raise ValidationError(f"演示路线 {route_code} 站点数量不正确。")

        for weekday in range(5):
            for direction in ("morning", "afternoon"):
                ordered = (
                    route_stops
                    if direction == "morning"
                    else list(reversed(route_stops))
                )
                pickup = ordered[0].stop
                dropoff = ordered[-1].stop

                # 同一路线的两名学生使用同一班次。
                schedule = schedules[direction][(route_number - 1) % 3]

                candidates = StudentTransportArrangement.objects.filter(
                    student=student,
                    direction=direction,
                    weekday=weekday,
                    route=route,
                    pickup_stop=pickup,
                    dropoff_stop=dropoff,
                    schedule=schedule,
                    effective_from__lte=today,
                    effective_to__isnull=True,
                )

                count = candidates.count()
                if count > 1:
                    raise ValidationError(
                        f"{name} 的 {direction} 星期{weekday} 固定安排重复，停止初始化。"
                    )

                if count == 1:
                    arrangement = candidates.first()
                    if arrangement.status != active_status:
                        raise ValidationError(
                            f"{name} 的固定乘车安排未启用，停止初始化。"
                        )
                    reused += 1
                    continue

                StudentTransportArrangement.objects.create(
                    student=student,
                    direction=direction,
                    weekday=weekday,
                    route=route,
                    pickup_stop=pickup,
                    dropoff_stop=dropoff,
                    schedule=schedule,
                    effective_from=today,
                    status=active_status,
                )
                created += 1

    return {
        "arrangements_created": created,
        "arrangements_reused": reused,
    }

@transaction.atomic
def initialize_demo_tasks():
    from datetime import datetime, timedelta

    from drivers.models import Driver
    from vehicles.models import Vehicle
    from routes.models import Route
    from transport.models import TransportSchedule, TransportTask
    from transport.services import create_transport_task

    schedules = {
        direction: list(
            TransportSchedule.objects.filter(
                direction=direction,
                is_active=True,
            ).order_by("departure_time")[:3]
        )
        for direction in ("morning", "afternoon")
    }

    if any(len(items) != 3 for items in schedules.values()):
        raise ValidationError("早晚班次不完整，无法创建演示出车任务。")

    today = timezone.localdate()
    workdays = []
    current_day = today

    while len(workdays) < 10:
        if current_day.weekday() < 5:
            workdays.append(current_day)
        current_day += timedelta(days=1)

    created = 0
    reused = 0

    for day_index, service_date in enumerate(workdays):
        number = day_index + 1
        route_code = f"DEMO-R{number:03d}"
        username = f"driver{number:03d}"
        plate = f"演示校车{number:03d}"

        route = Route.objects.filter(route_code=route_code).first()
        driver = Driver.objects.filter(user__username=username).first()
        vehicle = Vehicle.objects.filter(plate_number=plate).first()

        if not route or not driver or not vehicle:
            raise ValidationError(
                f"第 {number} 组演示司机、车辆或路线不完整。"
            )

        for direction in ("morning", "afternoon"):
            schedule = schedules[direction][(number - 1) % 3]
            departure = datetime.combine(
                service_date,
                schedule.departure_time,
            )
            scheduled_start = timezone.make_aware(departure)
            scheduled_end = scheduled_start + timedelta(
                minutes=route.estimated_minutes
            )

            marker = f"DEMO_INIT_TASK_{service_date:%Y%m%d}_{direction}_{number:03d}"

            existing = TransportTask.objects.filter(notes=marker).first()

            if existing:
                if (
                    existing.driver_id != driver.id
                    or existing.vehicle_id != vehicle.id
                    or existing.route_id != route.id
                    or existing.schedule_id != schedule.id
                    or existing.direction != direction
                ):
                    raise ValidationError(
                        f"演示任务标识 {marker} 已存在，但关联信息不一致。"
                    )
                reused += 1
                continue

            create_transport_task(
                direction=direction,
                driver_id=driver.id,
                vehicle_id=vehicle.id,
                route_id=route.id,
                scheduled_start=scheduled_start,
                scheduled_end=scheduled_end,
                schedule_id=schedule.id,
                notes=marker,
            )
            created += 1

    return {
        "tasks_created": created,
        "tasks_reused": reused,
    }

@transaction.atomic
def initialize_demo_task_students():
    from students.models import Student
    from transport.models import TransportTask
    from transport.services import assign_student_to_task

    tasks = list(
        TransportTask.objects.filter(
            notes__startswith="DEMO_INIT_TASK_"
        ).select_related("route").order_by("scheduled_start")
    )

    if len(tasks) != 20:
        raise ValidationError(
            f"演示出车任务应为20个，当前找到{len(tasks)}个。"
        )

    students_by_number = {}
    for number in range(1, 21):
        name = f"演示学生{number:03d}"
        matches = list(Student.objects.filter(name=name)[:2])
        if len(matches) != 1:
            raise ValidationError(
                f"{name} 应有且仅有一份学生档案，当前找到{len(matches)}份。"
            )
        students_by_number[number] = matches[0]

    created = 0
    reused = 0

    for task in tasks:
        try:
            group_number = int(task.notes.rsplit("_", 1)[1])
        except (ValueError, IndexError):
            raise ValidationError(f"任务标识格式错误：{task.notes}")

        if not 1 <= group_number <= 10:
            raise ValidationError(f"任务分组编号异常：{task.notes}")

        expected_route = f"DEMO-R{group_number:03d}"
        if task.route.route_code != expected_route:
            raise ValidationError(
                f"任务 {task.task_no} 路线与分组不一致。"
            )

        students = [
            students_by_number[group_number],
            students_by_number[group_number + 10],
        ]

        stops = task.route_snapshot.get("stops", [])
        if len(stops) < 2:
            raise ValidationError(f"任务 {task.task_no} 路线快照不完整。")

        pickup_id = stops[0].get("stop_id")
        dropoff_id = stops[-1].get("stop_id")
        if not pickup_id or not dropoff_id:
            raise ValidationError(f"任务 {task.task_no} 上下车站点不完整。")

        existing_ids = set(
            task.task_students.values_list("student_id", flat=True)
        )
        expected_ids = {student.id for student in students}

        if not existing_ids.issubset(expected_ids):
            raise ValidationError(
                f"任务 {task.task_no} 已存在不属于本路线分组的学生。"
            )

        for student in students:
            if student.id in existing_ids:
                reused += 1
                continue

            assign_student_to_task(
                task_id=task.id,
                student_id=student.id,
                pickup_stop_id=pickup_id,
                dropoff_stop_id=dropoff_id,
            )
            created += 1

    return {
        "task_students_created": created,
        "task_students_reused": reused,
    }

def _find_choice(model, field_name, keywords):
    field = model._meta.get_field(field_name)
    for value, label in field.choices:
        text = f"{value} {label}".lower()
        if any(word.lower() in text for word in keywords):
            return value
    raise ValidationError(
        f"无法从 {model.__name__}.{field_name} 的选项中识别对应状态。"
    )


@transaction.atomic
def initialize_demo_task_events_and_notifications():
    """通过正式业务服务完成演示任务的上下车流程。"""
    from transport.models import (
        TransportTask,
        TransportTaskStudent,
        TransportTaskStudentEvent,
    )
    from transport.services import (
        start_transport_task,
        record_student_boarding,
        record_student_alighting,
        finish_transport_task,
    )
    from notifications.models import ParentNotification
    from notifications.services import create_parent_notifications

    tasks = list(
        TransportTask.objects.filter(
            notes__startswith="DEMO_INIT_TASK_"
        ).select_related("driver__user", "vehicle").order_by("scheduled_start")
    )

    if len(tasks) != 20:
        raise ValidationError(
            f"演示出车任务应为20个，当前找到{len(tasks)}个。"
        )

    events_before = TransportTaskStudentEvent.objects.filter(
        task_student__task__notes__startswith="DEMO_INIT_TASK_"
    ).count()

    notifications_before = ParentNotification.objects.filter(
        task__notes__startswith="DEMO_INIT_TASK_"
    ).count()

    for task in tasks:
        task.refresh_from_db()

        if task.status == TransportTask.Status.PENDING:
            start_transport_task(task.id, task.driver.user)
            task.refresh_from_db()

        if task.status not in (
            TransportTask.Status.IN_PROGRESS,
            TransportTask.Status.COMPLETED,
        ):
            raise ValidationError(
                f"演示任务 {task.task_no} 状态异常，无法生成上下车记录。"
            )

        records = list(
            task.task_students.select_related(
                "student", "pickup_stop", "dropoff_stop"
            ).order_by("id")
        )

        if len(records) != 2:
            raise ValidationError(
                f"演示任务 {task.task_no} 应安排2名学生，当前为{len(records)}名。"
            )

        for record in records:
            record.refresh_from_db()

            boarding_event = TransportTaskStudentEvent.objects.filter(
                task_student=record,
                action="boarded",
            ).first()

            if record.boarding_status == TransportTaskStudent.BoardingStatus.PENDING:
                if task.status != TransportTask.Status.IN_PROGRESS:
                    raise ValidationError(
                        f"已完成任务 {task.task_no} 存在未登记上车的学生。"
                    )

                record_student_boarding(
                    task_id=task.id,
                    record_id=record.id,
                    driver_user=task.driver.user,
                    stop_id=record.pickup_stop_id,
                    action="boarded",
                    notes="演示数据：正常上车",
                )

            elif record.boarding_status == TransportTaskStudent.BoardingStatus.BOARDED:
                if boarding_event is None:
                    raise ValidationError(
                        f"学生 {record.student.name} 已上车但缺少上车事件。"
                    )
                create_parent_notifications(boarding_event)

            else:
                raise ValidationError(
                    f"学生 {record.student.name} 上车状态不符合演示数据要求。"
                )

            record.refresh_from_db()

            alighting_event = TransportTaskStudentEvent.objects.filter(
                task_student=record,
                action="alighted",
            ).first()

            if record.alighting_status == TransportTaskStudent.AlightingStatus.PENDING:
                if task.status != TransportTask.Status.IN_PROGRESS:
                    raise ValidationError(
                        f"已完成任务 {task.task_no} 存在未登记下车的学生。"
                    )

                record_student_alighting(
                    task_id=task.id,
                    record_id=record.id,
                    driver_user=task.driver.user,
                    stop_id=record.dropoff_stop_id,
                    action="alighted",
                    notes="演示数据：正常下车",
                )

            elif record.alighting_status == TransportTaskStudent.AlightingStatus.ALIGHTED:
                if alighting_event is None:
                    raise ValidationError(
                        f"学生 {record.student.name} 已下车但缺少下车事件。"
                    )
                create_parent_notifications(alighting_event)

            else:
                raise ValidationError(
                    f"学生 {record.student.name} 下车状态不符合演示数据要求。"
                )

        task.refresh_from_db()

        if task.status == TransportTask.Status.IN_PROGRESS:
            finish_transport_task(task.id, task.driver.user)

    events_after = TransportTaskStudentEvent.objects.filter(
        task_student__task__notes__startswith="DEMO_INIT_TASK_"
    ).count()

    notifications_after = ParentNotification.objects.filter(
        task__notes__startswith="DEMO_INIT_TASK_"
    ).count()

    return {
        "events_created": events_after - events_before,
        "events_total": events_after,
        "notifications_created": notifications_after - notifications_before,
        "notifications_total": notifications_after,
    }



@transaction.atomic
def initialize_demo_data():
    """
    统一演示数据初始化入口。

    所有步骤在同一事务中执行，任一步骤失败则整体回滚。
    本函数只有被明确调用时才会写入数据库。
    """
    results = {}

    results.update(initialize_demo_drivers_and_vehicles())
    results.update(initialize_demo_routes_and_stops())
    results.update(initialize_demo_schedules())
    results.update(initialize_demo_students_and_parents())
    results.update(initialize_demo_arrangements())
    results.update(initialize_demo_tasks())
    results.update(initialize_demo_task_students())
    results.update(
        initialize_demo_task_events_and_notifications()
    )

    return results


def initialize_blank():
    """
    空白初始化说明。

    数据库结构由 Django migrations 建立。
    此操作不创建模拟业务数据，也不删除或重置任何现有数据。
    """
    return {
        "message": "数据库基础结构由 Django migrations 管理。",
        "business_data_created": False,
        "existing_data_deleted": False,
    }

