from datetime import datetime
import json
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.core.paginator import Paginator
from django.http import FileResponse, Http404
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.decorators import role_required
from .audit import record_operation
from .database_utils import (
    create_database_backup,
    get_valid_backup_path,
    restore_database_backup,
)
from .models import OperationLog
from .demo_data_cleanup import (
    build_cleanup_preview,
    build_cleanup_snapshot,
    execute_business_data_cleanup,
)
from .demo_data_initialize import (
    DEMO_DATA_TARGETS,
    initialize_blank,
    initialize_demo_data,
)


def _safe_record_operation(**kwargs):
    """
    操作日志写入失败不能影响主要业务操作。
    特别是数据库恢复后，旧数据库可能没有操作日志表。
    """
    try:
        record_operation(**kwargs)
    except Exception:
        # 不向用户暴露日志表或数据库内部错误。
        # 主要业务操作的结果仍由原业务流程决定。
        pass


def get_backup_files():
    backup_dir = Path(settings.BASE_DIR) / "backups"

    if not backup_dir.exists():
        return []

    files = []

    for path in sorted(
        backup_dir.glob("autoservice_*.sqlite3"),
        key=lambda item: item.stat().st_mtime,
        reverse=True,
    ):
        if not path.is_file():
            continue

        stat = path.stat()

        files.append({
            "filename": path.name,
            "size": f"{stat.st_size / (1024 * 1024):.2f} MB",
            "created_at": datetime.fromtimestamp(
                stat.st_mtime,
                tz=timezone.get_current_timezone(),
            ),
        })

    return files


@role_required("admin")
def backup_management_view(request):
    return render(
        request,
        "system_manage/backup_management.html",
        {"backup_files": get_backup_files()},
    )


@role_required("admin")
@require_POST
def backup_create_view(request):
    try:
        backup_path = create_database_backup()

        _safe_record_operation(
            request=request,
            module="数据备份",
            action="backup",
            object_type="DatabaseBackup",
            object_repr=backup_path.name,
            description="管理员创建数据库备份。",
            result="success",
        )

        messages.success(
            request,
            f"数据库备份成功：{backup_path.name}",
        )

    except Exception:
        _safe_record_operation(
            request=request,
            module="数据备份",
            action="backup",
            object_type="DatabaseBackup",
            description="管理员创建数据库备份失败。",
            result="failure",
        )

        messages.error(
            request,
            "数据库备份失败，请检查服务器日志和磁盘空间。",
        )

    return redirect("system_manage:backup_management")


@role_required("admin")
def backup_download_view(request, filename):
    try:
        backup_path = get_valid_backup_path(filename)
    except (FileNotFoundError, ValueError):
        raise Http404("备份文件不存在")

    _safe_record_operation(
        request=request,
        module="数据备份",
        action="download",
        object_type="DatabaseBackup",
        object_repr=backup_path.name,
        description="管理员下载数据库备份。",
    )

    return FileResponse(
        open(backup_path, "rb"),
        as_attachment=True,
        filename=backup_path.name,
    )


@role_required("admin")
def backup_restore_confirm_view(request, filename):
    try:
        backup_path = get_valid_backup_path(filename)
    except (FileNotFoundError, ValueError):
        raise Http404("备份文件不存在")

    if request.method == "POST":
        confirmation = request.POST.get(
            "confirmation", ""
        ).strip()

        if confirmation != "RESTORE":
            messages.error(
                request,
                "确认文字不正确，数据库没有恢复。",
            )

            return redirect(
                "system_manage:backup_restore_confirm",
                filename=filename,
            )

        try:
            safety_backup = restore_database_backup(filename)

        except Exception as exc:
            _safe_record_operation(
                request=request,
                module="数据恢复",
                action="restore",
                object_type="DatabaseBackup",
                object_repr=filename,
                description=f"管理员执行数据库恢复失败：{str(exc)[:500]}",
                result="failure",
            )

            messages.error(
                request,
                "数据库恢复未完成。请保留 backups 目录中的所有备份文件，并查看服务器日志。",
            )

            return redirect(
                "system_manage:backup_management"
            )

        # 恢复成功与否已经由 restore_database_backup 决定。
        # 日志写入失败不再改变恢复结果。
        _safe_record_operation(
            request=request,
            module="数据恢复",
            action="restore",
            object_type="DatabaseBackup",
            object_repr=filename,
            description=(
                "管理员恢复数据库。"
                f"恢复前安全备份：{safety_backup.name}"
            ),
            result="success",
        )

        messages.success(
            request,
            (
                "数据库恢复完成。"
                "恢复前的数据库已自动备份为："
                f"{safety_backup.name}"
            ),
        )

        return redirect(
            "system_manage:backup_management"
        )

    return render(
        request,
        "system_manage/backup_restore_confirm.html",
        {"backup_filename": backup_path.name},
    )


@role_required("admin")
def operation_log_list_view(request):
    logs = OperationLog.objects.select_related(
        "actor"
    ).all()

    username = request.GET.get("username", "").strip()
    module = request.GET.get("module", "").strip()
    action = request.GET.get("action", "").strip()
    result = request.GET.get("result", "").strip()

    if username:
        logs = logs.filter(
            actor__username__icontains=username
        )

    if module:
        logs = logs.filter(module=module)

    if action:
        logs = logs.filter(action=action)

    if result:
        logs = logs.filter(result=result)

    paginator = Paginator(logs, 30)
    page_obj = paginator.get_page(
        request.GET.get("page")
    )

    return render(
        request,
        "system_manage/operation_log_list.html",
        {
            "page_obj": page_obj,
            "username": username,
            "selected_module": module,
            "selected_action": action,
            "selected_result": result,
            "modules": (
                OperationLog.objects.order_by()
                .values_list("module", flat=True)
                .distinct()
            ),
            "action_choices": OperationLog.ACTION_CHOICES,
            "result_choices": OperationLog.RESULT_CHOICES,
        },
    )


@role_required("admin")
def demo_data_initialize_view(request):
    """管理员统一初始化入口。演示数据写入必须经过明确确认。"""
    if request.method == "POST":
        mode = request.POST.get("mode", "").strip()

        if mode == "blank":
            result = initialize_blank()
            messages.info(request, result["message"])
            _safe_record_operation(
                request=request,
                module="演示数据初始化",
                action="initialize_blank",
                object_type="Database",
                object_repr="空白初始化",
                description="管理员查看空白初始化说明；未创建或删除业务数据。",
                result="success",
            )
            return redirect("system_manage:demo_data_initialize")

        if mode != "demo":
            messages.error(request, "请选择有效的初始化方式。")
            return redirect("system_manage:demo_data_initialize")

        confirmation = request.POST.get("confirmation", "").strip()
        if confirmation != "INITIALIZE DEMO DATA":
            messages.error(request, "确认文字不正确，未执行演示数据初始化。")
            return redirect("system_manage:demo_data_initialize")

        backup_path = None
        try:
            backup_path = create_database_backup()
            result = initialize_demo_data()
        except Exception as exc:
            backup_text = (
                f"数据库备份文件：{backup_path.name}。"
                if backup_path else "数据库备份未完成。"
            )
            _safe_record_operation(
                request=request,
                module="演示数据初始化",
                action="initialize_demo",
                object_type="DemoData",
                object_repr="演示数据",
                description=f"演示数据初始化失败：{str(exc)[:400]}；{backup_text}",
                result="failure",
            )
            messages.error(
                request,
                f"演示数据初始化未完成：{str(exc)[:250]}。{backup_text}",
            )
            return redirect("system_manage:demo_data_initialize")

        summary = "；".join(
            f"{key}：{value}"
            for key, value in result.items()
        )
        _safe_record_operation(
            request=request,
            module="演示数据初始化",
            action="initialize_demo",
            object_type="DemoData",
            object_repr="演示数据",
            description=(
                f"管理员完成演示数据初始化。{summary}；"
                f"初始化前备份：{backup_path.name}"
            ),
            result="success",
        )
        messages.success(
            request,
            f"演示数据初始化完成。备份文件：{backup_path.name}。{summary}",
        )
        return redirect("system_manage:demo_data_initialize")

    return render(
        request,
        "system_manage/demo_data_initialize.html",
        {"targets": DEMO_DATA_TARGETS},
    )


# 清理确认快照保存在当前管理员自己的 Session 中。
_CLEANUP_CONFIRM_SESSION_KEY = "demo_data_cleanup_confirmation"
_CLEANUP_CONFIRM_TTL_SECONDS = 15 * 60


def _get_cleanup_snapshot_json():
    """
    使用标准 JSON 生成稳定快照。
    tuple 和 list 在 JSON 中都会转换为数组，
    避免 Django Session 序列化后类型变化导致误判。
    """
    return json.dumps(
        build_cleanup_snapshot(),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )


def _validate_cleanup_confirmation_snapshot(request, require_confirmed=False):
    """
    检查快照是否存在、是否属于当前管理员、是否过期，
    以及数据库当前状态是否与预览时完全一致。
    """
    state = request.session.get(
        _CLEANUP_CONFIRM_SESSION_KEY
    )

    if not isinstance(state, dict):
        return False, "没有找到有效的预览快照，请重新打开清理预览页面。"

    if str(state.get("user_id")) != str(request.user.pk):
        return False, "管理员身份与预览快照不一致，请重新打开清理预览页面。"

    try:
        created_at = float(state.get("created_at"))
    except (TypeError, ValueError):
        return False, "预览快照时间无效，请重新打开清理预览页面。"

    current_timestamp = timezone.now().timestamp()
    age = current_timestamp - created_at

    if age < 0 or age > _CLEANUP_CONFIRM_TTL_SECONDS:
        return False, "预览快照已过期（有效期15分钟），请重新核对清理范围。"

    try:
        current_snapshot = _get_cleanup_snapshot_json()
    except Exception:
        return False, "无法重新读取当前数据，请返回清理预览页面重试。"

    if current_snapshot != state.get("snapshot_json"):
        return False, "预览后数据库数据发生变化，请重新核对清理范围。"

    if require_confirmed:
        confirmed_at = state.get("confirmed_at")

        if str(state.get("confirmed_user_id")) != str(request.user.pk):
            return False, "尚未完成当前管理员的二次确认，请重新核对清理范围。"

        try:
            confirmed_at = float(confirmed_at)
        except (TypeError, ValueError):
            return False, "未找到有效的二次确认记录，请重新完成确认。"

        if confirmed_at < created_at or confirmed_at > current_timestamp:
            return False, "二次确认时间无效，请重新完成确认。"

        if current_timestamp - confirmed_at > _CLEANUP_CONFIRM_TTL_SECONDS:
            return False, "二次确认已过期，请重新核对清理范围。"

    return True, ""


@role_required("admin")
def demo_data_cleanup_preview_view(request):
    """
    只读展示业务数据清理范围，并为当前管理员生成15分钟有效的快照。
    不执行任何删除。
    """
    preview = build_cleanup_preview()
    snapshot_json = _get_cleanup_snapshot_json()

    request.session[_CLEANUP_CONFIRM_SESSION_KEY] = {
        "user_id": request.user.pk,
        "created_at": timezone.now().timestamp(),
        "snapshot_json": snapshot_json,
    }

    return render(
        request,
        "system_manage/demo_data_cleanup_preview.html",
        {
            "preview": preview,
            "snapshot_expires_minutes": 15,
        },
    )


@role_required("admin")
def demo_data_cleanup_confirm_view(request):
    """
    清理二次确认页面。
    必须通过管理员身份、快照有效期和数据库完整快照校验。
    本页面只验证清理范围，不执行任何删除。
    """
    valid, error_message = _validate_cleanup_confirmation_snapshot(
        request
    )

    if not valid:
        request.session.pop(
            _CLEANUP_CONFIRM_SESSION_KEY,
            None,
        )
        messages.error(request, error_message)
        return redirect(
            "system_manage:demo_data_cleanup_preview"
        )

    preview = build_cleanup_preview()
    confirmed = False

    if request.method == "POST":
        confirmation = request.POST.get(
            "confirmation", ""
        ).strip()

        if confirmation == "CONFIRM CLEANUP SCOPE":
            state = request.session.get(_CLEANUP_CONFIRM_SESSION_KEY, {})
            state["confirmed_at"] = timezone.now().timestamp()
            state["confirmed_user_id"] = request.user.pk
            request.session[_CLEANUP_CONFIRM_SESSION_KEY] = state
            request.session.modified = True

            confirmed = True
            messages.success(
                request,
                "清理范围二次确认完成。本次没有执行数据删除。",
            )
        else:
            messages.error(
                request,
                "确认文字不正确，请检查后重新输入。本次没有执行数据删除。",
            )

    return render(
        request,
        "system_manage/demo_data_cleanup_confirm.html",
        {
            "preview": preview,
            "confirmed": confirmed,
            "snapshot_expires_minutes": 15,
        },
    )


@role_required("admin")
def demo_data_cleanup_execute_confirm_view(request):
    """
    正式清理执行入口。
    GET 只展示确认页面；只有 POST 且通过全部校验后才执行清理。
    """
    valid, error_message = _validate_cleanup_confirmation_snapshot(
        request,
        require_confirmed=True,
    )

    if not valid:
        request.session.pop(_CLEANUP_CONFIRM_SESSION_KEY, None)
        messages.error(request, error_message)
        return redirect("system_manage:demo_data_cleanup_preview")

    preview = build_cleanup_preview()

    if request.method == "POST":
        confirmation = request.POST.get("confirmation", "").strip()

        if confirmation != "CLEANUP BUSINESS DATA":
            messages.error(
                request,
                "正式执行确认文字不正确，本次没有执行数据删除。",
            )
            return render(
                request,
                "system_manage/demo_data_cleanup_execute.html",
                {"preview": preview},
            )

        if preview["other_users"]:
            request.session.pop(_CLEANUP_CONFIRM_SESSION_KEY, None)
            messages.error(
                request,
                "发现清理范围之外的账号，已取消执行。请重新核对数据。",
            )
            return redirect("system_manage:demo_data_cleanup_preview")

        state = request.session.get(_CLEANUP_CONFIRM_SESSION_KEY, {})
        expected_snapshot = build_cleanup_snapshot(preview)

        current_snapshot_json = json.dumps(
            expected_snapshot,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )

        if current_snapshot_json != state.get("snapshot_json"):
            request.session.pop(_CLEANUP_CONFIRM_SESSION_KEY, None)
            messages.error(
                request,
                "正式执行前数据发生变化，已取消清理。请重新核对。",
            )
            return redirect("system_manage:demo_data_cleanup_preview")

        try:
            result = execute_business_data_cleanup(
                expected_snapshot=expected_snapshot,
                confirmation="CLEANUP BUSINESS DATA",
            )

        except Exception as exc:
            request.session.pop(_CLEANUP_CONFIRM_SESSION_KEY, None)

            _safe_record_operation(
                request=request,
                module="演示数据清理",
                action="cleanup",
                object_type="BusinessData",
                object_repr="演示业务数据",
                description=f"管理员执行演示数据清理失败：{str(exc)[:500]}",
                result="failure",
            )

            messages.error(
                request,
                f"清理未完成：{str(exc)[:300]}",
            )
            return redirect("system_manage:demo_data_cleanup_preview")

        request.session.pop(_CLEANUP_CONFIRM_SESSION_KEY, None)

        deleted_records = sum(
            item["count"] for item in result["deletion_summary"]
        )

        _safe_record_operation(
            request=request,
            module="演示数据清理",
            action="cleanup",
            object_type="BusinessData",
            object_repr="演示业务数据",
            description=(
                f"管理员完成演示数据清理。业务记录：{deleted_records}条；"
                f"普通账号：{result['deleted_user_count']}个；"
                f"安全备份：{result['backup_path'].name}"
            ),
            result="success",
        )

        return render(
            request,
            "system_manage/demo_data_cleanup_result.html",
            {
                "result": result,
                "deleted_records": deleted_records,
            },
        )

    return render(
        request,
        "system_manage/demo_data_cleanup_execute.html",
        {"preview": preview},
    )

