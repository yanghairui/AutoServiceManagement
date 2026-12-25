import sqlite3

from django.contrib.auth import get_user_model

from drivers.models import Driver, DriverStatusHistory
from students.models import Student, ParentProfile, StudentParent
from vehicles.models import (
    Vehicle,
    VehicleMaintenance,
    VehicleIncident,
    VehicleStatusHistory,
)
from routes.models import Stop, Route, RouteStop, RouteVersion
from transport.models import (
    TransportSchedule,
    StudentTransportArrangement,
    TransportTask,
    TransportTaskStudent,
    TransportTaskStudentEvent,
    TransportChangeRequest,
)
from notifications.models import ParentNotification


BUSINESS_MODELS = [
    ("家长通知", ParentNotification),
    ("临时乘车变更申请", TransportChangeRequest),
    ("上下车事件", TransportTaskStudentEvent),
    ("任务学生记录", TransportTaskStudent),
    ("车辆异常记录", VehicleIncident),
    ("固定乘车安排", StudentTransportArrangement),
    ("出车任务", TransportTask),
    ("车辆维修记录", VehicleMaintenance),
    ("车辆状态历史", VehicleStatusHistory),
    ("司机状态历史", DriverStatusHistory),
    ("路线版本", RouteVersion),
    ("路线站点", RouteStop),
    ("学生家长关联", StudentParent),
    ("路线", Route),
    ("司机档案", Driver),
    ("学生档案", Student),
    ("家长档案", ParentProfile),
    ("车辆", Vehicle),
    ("站点", Stop),
    ("发车班次", TransportSchedule),
]

PROTECTED_ROLES = ("admin", "dispatcher")
BUSINESS_USER_ROLES = ("driver", "student", "parent")


def build_cleanup_preview():
    User = get_user_model()

    business_data = [
        {
            "name": name,
            "model": model.__name__,
            "count": model.objects.count(),
        }
        for name, model in BUSINESS_MODELS
    ]

    from django.db.models import Count

    role_counts = list(
        User.objects.values("role")
        .annotate(total=Count("id"))
        .order_by("role")
    )

    protected_users = list(
        User.objects.filter(role__in=PROTECTED_ROLES)
        .order_by("role", "username")
        .values(
            "username",
            "role",
            "is_superuser",
            "is_staff",
            "is_active",
        )
    )

    business_users = list(
        User.objects.filter(role__in=BUSINESS_USER_ROLES)
        .order_by("role", "username")
        .values("username", "role", "is_active")
    )

    other_users = list(
        User.objects.exclude(
            role__in=PROTECTED_ROLES + BUSINESS_USER_ROLES
        )
        .order_by("role", "username")
        .values("username", "role", "is_active")
    )

    return {
        "business_data": business_data,
        "total_business_records": sum(
            item["count"] for item in business_data
        ),
        "role_counts": role_counts,
        "protected_users": protected_users,
        "business_users": business_users,
        "other_users": other_users,
    }


from django.db import transaction

from .database_utils import create_database_backup


def build_cleanup_snapshot(preview=None):
    """
    生成清理前快照，用于防止预览后数据发生变化。
    """
    if preview is None:
        preview = build_cleanup_preview()

    return {
        "business_data": [
            (
                model.__name__,
                model.objects.count(),
                tuple(model.objects.order_by("pk").values_list("pk", flat=True)),
            )
            for name, model in BUSINESS_MODELS
        ],
        "role_counts": [
            (item["role"], item["total"])
            for item in preview["role_counts"]
        ],
        "protected_users": [
            (
                item["username"],
                item["role"],
                item["is_superuser"],
                item["is_staff"],
                item["is_active"],
            )
            for item in preview["protected_users"]
        ],
        "business_users": [
            (item["username"], item["role"], item["is_active"])
            for item in preview["business_users"]
        ],
        "other_users": [
            (item["username"], item["role"], item["is_active"])
            for item in preview["other_users"]
        ],
    }


def execute_business_data_cleanup(expected_snapshot, confirmation):
    """
    清理业务数据。

    安全要求：
    1. 必须提供指定确认文字。
    2. 必须提供清理前预览快照。
    3. 发现其他角色账号时拒绝执行。
    4. 先创建数据库备份并验证。
    5. 在数据库事务中执行全部删除。
    6. 保留管理员、调度员和操作日志。
    """

    if confirmation != "CLEANUP BUSINESS DATA":
        raise ValueError("清理确认文字不正确，未执行任何删除。")

    if not isinstance(expected_snapshot, dict):
        raise ValueError("缺少有效的清理前数据快照。")

    User = get_user_model()

    # 第一关：检查当前数据与用户确认的预览是否一致。
    before_preview = build_cleanup_preview()
    before_snapshot = build_cleanup_snapshot(before_preview)

    if before_snapshot != expected_snapshot:
        raise RuntimeError(
            "当前数据库与清理预览不一致，已取消清理。请重新执行数据预览。"
        )

    if before_preview["other_users"]:
        raise RuntimeError(
            "发现未纳入清理范围的其他角色账号，已取消清理。"
        )

    # 第二关：备份必须成功，才允许继续。
    backup_path = create_database_backup()

    if not backup_path.is_file() or backup_path.stat().st_size <= 0:
        raise RuntimeError("数据库备份文件无效，已取消清理。")

    # 直接检查备份数据库，确保备份内容与管理员确认的快照完全一致。
    _validate_cleanup_backup(backup_path, expected_snapshot)

    # 第三关：事务内再次检查，避免备份期间数据发生变化。
    deletion_summary = []

    with transaction.atomic():
        current_preview = build_cleanup_preview()
        current_snapshot = build_cleanup_snapshot(current_preview)

        if current_snapshot != expected_snapshot:
            raise RuntimeError(
                "备份期间数据库数据发生变化，已取消清理并回滚。"
            )

        if current_preview["other_users"]:
            raise RuntimeError(
                "发现其他角色账号，已取消清理并回滚。"
            )

        # 按外键依赖顺序删除业务数据。
        for name, model in BUSINESS_MODELS:
            count = model.objects.count()

            if count:
                model.objects.all().delete()

            deletion_summary.append({
                "name": name,
                "count": count,
            })

        # 最后删除普通业务账号。
        # admin 和 dispatcher 角色不会进入此查询。
        deleted_user_count, _ = User.objects.filter(
            role__in=BUSINESS_USER_ROLES
        ).delete()

    return {
        "backup_path": backup_path,
        "deletion_summary": deletion_summary,
        "deleted_user_count": deleted_user_count,
        "protected_users": before_preview["protected_users"],
    }


def _validate_cleanup_backup(backup_path, expected_snapshot):
    """
    直接读取备份数据库，核对完整性、外键和清理范围快照。
    只读检查，不修改备份文件。
    """
    backup_path = backup_path.resolve()

    if not backup_path.is_file() or backup_path.stat().st_size <= 0:
        raise RuntimeError("清理备份文件不存在或为空。")

    User = get_user_model()
    connection = sqlite3.connect(str(backup_path))

    try:
        integrity = connection.execute(
            "PRAGMA integrity_check"
        ).fetchone()

        if not integrity or integrity[0] != "ok":
            raise RuntimeError(
                f"清理备份完整性检查失败：{integrity}"
            )

        foreign_key_errors = connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()

        if foreign_key_errors:
            raise RuntimeError(
                f"清理备份存在外键问题：{foreign_key_errors[:10]}"
            )

        backup_business_data = []

        for name, model in BUSINESS_MODELS:
            table = model._meta.db_table
            pk_column = model._meta.pk.column

            rows = connection.execute(
                f'SELECT "{pk_column}" FROM "{table}" ORDER BY "{pk_column}"'
            ).fetchall()

            ids = tuple(row[0] for row in rows)

            backup_business_data.append(
                (model.__name__, len(ids), ids)
            )

        user_table = User._meta.db_table

        columns = [
            User._meta.get_field(field_name).column
            for field_name in (
                "username",
                "role",
                "is_superuser",
                "is_staff",
                "is_active",
            )
        ]

        quoted_columns = ", ".join(
            f'"{column}"' for column in columns
        )

        user_rows = connection.execute(
            f'SELECT {quoted_columns} FROM "{user_table}" '
            'ORDER BY "role", "username"'
        ).fetchall()

        role_totals = {}
        protected_users = []
        business_users = []
        other_users = []

        for username, role, is_superuser, is_staff, is_active in user_rows:
            role_totals[role] = role_totals.get(role, 0) + 1

            if role in PROTECTED_ROLES:
                protected_users.append((
                    username,
                    role,
                    bool(is_superuser),
                    bool(is_staff),
                    bool(is_active),
                ))
            elif role in BUSINESS_USER_ROLES:
                business_users.append((
                    username,
                    role,
                    bool(is_active),
                ))
            else:
                other_users.append((
                    username,
                    role,
                    bool(is_active),
                ))

        backup_snapshot = {
            "business_data": backup_business_data,
            "role_counts": sorted(role_totals.items()),
            "protected_users": protected_users,
            "business_users": business_users,
            "other_users": other_users,
        }

        if backup_snapshot != expected_snapshot:
            raise RuntimeError(
                "备份数据库内容与清理确认快照不一致，已拒绝清理。"
            )

    finally:
        connection.close()
