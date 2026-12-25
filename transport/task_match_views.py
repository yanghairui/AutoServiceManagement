from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, render, redirect
from django.utils import timezone
from django.db.models import Count

from accounts.decorators import role_required
from .models import TransportTask
from .services import preview_arrangement_matches, confirm_arrangement_matches
from system_manage.audit import record_operation


def _safe_record_operation(**kwargs):
    """日志写入失败不能影响自动匹配业务。"""
    try:
        record_operation(**kwargs)
    except Exception:
        pass


@login_required
@role_required("admin", "dispatcher")
def task_list_view(request):
    tasks = (
        TransportTask.objects
        .select_related("driver", "vehicle", "route", "schedule", "created_by")
        .order_by("-scheduled_start")
    )

    return render(
        request,
        "transport/task_list.html",
        {"tasks": tasks},
    )


@login_required
@role_required("admin", "dispatcher")
def task_arrangement_preview_view(request, pk):
    task = get_object_or_404(TransportTask, pk=pk)

    try:
        result = preview_arrangement_matches(task.pk)
    except ValidationError as exc:
        messages.error(request, "；".join(exc.messages))
        return render(
            request,
            "transport/task_arrangement_preview.html",
            {
                "task": task,
                "error": "；".join(exc.messages),
            },
        )

    return render(
        request,
        "transport/task_arrangement_preview.html",
        {
            "task": task,
            "result": result,
        },
    )


@login_required
@role_required("admin", "dispatcher")
@require_POST
def confirm_task_arrangement_view(request, pk):
    try:
        created_count = confirm_arrangement_matches(pk)

        _safe_record_operation(
            request=request,
            module="出车任务自动匹配",
            action="create",
            object_type="TransportTaskStudent",
            object_id=pk,
            object_repr=f"出车任务ID：{pk}",
            description=f"确认自动匹配，成功加入 {created_count} 名学生。",
            result="success",
        )

        messages.success(
            request,
            f"已成功将 {created_count} 名学生加入出车任务。"
        )
    except ValidationError as exc:
        _safe_record_operation(
            request=request,
            module="出车任务自动匹配",
            action="create",
            object_type="TransportTaskStudent",
            object_id=pk,
            object_repr=f"出车任务ID：{pk}",
            description=(
                "确认自动匹配失败："
                + "；".join(exc.messages)[:500]
            ),
            result="failure",
        )
        messages.error(request, "；".join(exc.messages))

    return redirect(
        "transport:task_arrangement_preview",
        pk=pk,
    )


@login_required
@role_required("admin", "dispatcher")
def task_detail_view(request, pk):
    """管理员和调度员查看出车任务详情。"""
    task = get_object_or_404(
        TransportTask.objects
        .select_related("driver", "vehicle", "route", "schedule")
        .prefetch_related(
            "task_students__student",
            "task_students__pickup_stop",
            "task_students__dropoff_stop",
            "task_students__events__stop",
            "task_students__events__operator",
        ),
        pk=pk,
    )

    task_students = (
        task.task_students
        .select_related("student", "pickup_stop", "dropoff_stop")
        .prefetch_related("events__stop", "events__operator")
        .order_by("student__student_no")
    )

    route_snapshot = (
        task.route_snapshot
        if isinstance(task.route_snapshot, dict)
        else {}
    )
    route_stops = route_snapshot.get("stops", [])
    if not isinstance(route_stops, list):
        route_stops = []

    try:
        route_stops = sorted(
            route_stops,
            key=lambda item: int(item.get("sequence", 0)),
        )
    except (AttributeError, TypeError, ValueError):
        route_stops = []

    return render(
        request,
        "transport/task_detail.html",
        {
            "task": task,
            "task_students": task_students,
            "route_snapshot": route_snapshot,
            "route_stops": route_stops,
        },
    )


@login_required
@role_required("admin", "dispatcher")
def today_task_list_view(request):
    """查看当天计划出车的任务，并支持按状态筛选。"""
    today = timezone.localdate()
    all_tasks = (
        TransportTask.objects
        .filter(scheduled_start__date=today)
        .select_related("driver", "vehicle", "route", "schedule")
        .order_by("scheduled_start")
    )

    status_summary = [
        {
            "value": value,
            "label": label,
            "count": all_tasks.filter(status=value).count(),
        }
        for value, label in TransportTask.Status.choices
    ]

    current_status = request.GET.get("status", "all")
    valid_statuses = [value for value, label in TransportTask.Status.choices]

    tasks = all_tasks
    if current_status in valid_statuses:
        tasks = tasks.filter(status=current_status)
    else:
        current_status = "all"

    return render(
        request,
        "transport/today_task_list.html",
        {
            "tasks": tasks,
            "today": today,
            "status_summary": status_summary,
            "total_count": all_tasks.count(),
            "current_status": current_status,
        },
    )


def pending_arrangement_task_list_view(request):
    """查看尚未安排任何学生的待出车任务。"""
    tasks = (
        TransportTask.objects
        .filter(status=TransportTask.Status.PENDING)
        .annotate(arranged_student_count=Count("task_students"))
        .filter(arranged_student_count=0)
        .select_related("driver", "vehicle", "route", "schedule")
        .order_by("scheduled_start")
    )
    return render(
        request,
        "transport/pending_arrangement_task_list.html",
        {"tasks": tasks},
    )
