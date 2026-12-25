from django.contrib import messages
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.decorators import role_required
from .models import TransportTask
from .services import (
    start_transport_task,
    finish_transport_task,
    record_student_boarding,
    record_student_alighting,
)
from system_manage.audit import record_operation


def _safe_record_operation(**kwargs):
    """日志写入失败不能影响司机业务操作。"""
    try:
        record_operation(**kwargs)
    except Exception:
        pass


@role_required("driver")
def driver_task_list_view(request):
    """司机只能查看分配给自己的出车任务。"""
    tasks = (
        TransportTask.objects
        .filter(driver__user=request.user)
        .select_related("driver", "vehicle", "route")
        .order_by("-scheduled_start")
    )

    return render(
        request,
        "transport/driver_task_list.html",
        {"tasks": tasks},
    )


@role_required("driver")
def driver_task_detail_view(request, pk):
    """司机只能查看分配给自己的任务详情。"""
    task = get_object_or_404(
        TransportTask.objects
        .filter(driver__user=request.user)
        .select_related("driver", "vehicle", "route"),
        pk=pk,
    )

    task_students = list(
        task.task_students
        .select_related("student", "pickup_stop", "dropoff_stop")
        .prefetch_related("events")
        .order_by("student__student_no")
    )

    route_stops = sorted(
        task.route_snapshot.get("stops", []),
        key=lambda item: int(item.get("sequence", 0)),
    )

    stop_actions = []

    for stop in route_stops:
        stop_id = int(stop["stop_id"])

        pickup_records = [
            item for item in task_students
            if item.pickup_stop_id == stop_id
        ]

        dropoff_records = [
            item for item in task_students
            if item.dropoff_stop_id == stop_id
        ]

        stop_actions.append({
            "stop": stop,
            "pickup_records": pickup_records,
            "dropoff_records": dropoff_records,
        })

    return render(
        request,
        "transport/driver_task_detail.html",
        {
            "task": task,
            "task_students": task_students,
            "route_stops": route_stops,
            "stop_actions": stop_actions,
        },
    )


@role_required("driver")
@require_POST
def driver_start_task_view(request, pk):
    """司机登记开始出车。"""
    try:
        task = start_transport_task(pk, request.user)

        _safe_record_operation(
            request=request,
            module="司机出车任务",
            action="update",
            object_type="TransportTask",
            object_id=pk,
            object_repr=f"出车任务ID：{pk}",
            description="司机登记开始出车，任务进入执行中状态。",
            result="success",
        )

        messages.success(request, "出车登记成功，任务已进入执行中状态。")
    except ValidationError as exc:
        _safe_record_operation(
            request=request,
            module="司机出车任务",
            action="update",
            object_type="TransportTask",
            object_id=pk,
            object_repr=f"出车任务ID：{pk}",
            description="司机开始出车失败：" + "；".join(exc.messages)[:500],
            result="failure",
        )
        messages.error(request, " ".join(exc.messages))

    return redirect("transport:driver_task_detail", pk=pk)


@role_required("driver")
@require_POST
def driver_finish_task_view(request, pk):
    """司机登记结束返程。"""
    try:
        task = finish_transport_task(pk, request.user)

        _safe_record_operation(
            request=request,
            module="司机出车任务",
            action="update",
            object_type="TransportTask",
            object_id=pk,
            object_repr=f"出车任务ID：{pk}",
            description="司机登记结束返程，任务已完成。",
            result="success",
        )

        messages.success(request, "返程登记成功，任务已完成。")
    except ValidationError as exc:
        _safe_record_operation(
            request=request,
            module="司机出车任务",
            action="update",
            object_type="TransportTask",
            object_id=pk,
            object_repr=f"出车任务ID：{pk}",
            description="司机结束返程失败：" + "；".join(exc.messages)[:500],
            result="failure",
        )
        messages.error(request, " ".join(exc.messages))

    return redirect("transport:driver_task_detail", pk=pk)


def _handle_student_action(request, pk, record_id, operation):
    """统一处理司机逐站登记学生上下车。"""
    try:
        stop_id = int(request.POST.get("stop_id", ""))
        action = request.POST.get("action", "").strip()
        notes = request.POST.get("notes", "").strip()

        if operation == "boarding":
            record_student_boarding(
                task_id=pk,
                record_id=record_id,
                driver_user=request.user,
                stop_id=stop_id,
                action=action,
                notes=notes,
            )

            _safe_record_operation(
                request=request,
                module="学生上下车登记",
                action="update",
                object_type="TransportTaskStudent",
                object_id=record_id,
                object_repr=f"任务ID：{pk}，学生记录ID：{record_id}",
                description=(
                    f"司机登记学生上车情况，站点ID：{stop_id}，"
                    f"登记动作：{action}。"
                ),
                result="success",
            )

            messages.success(request, "学生上车状态登记成功。")

        elif operation == "alighting":
            record_student_alighting(
                task_id=pk,
                record_id=record_id,
                driver_user=request.user,
                stop_id=stop_id,
                action=action,
                notes=notes,
            )

            _safe_record_operation(
                request=request,
                module="学生上下车登记",
                action="update",
                object_type="TransportTaskStudent",
                object_id=record_id,
                object_repr=f"任务ID：{pk}，学生记录ID：{record_id}",
                description=(
                    f"司机登记学生下车情况，站点ID：{stop_id}，"
                    f"登记动作：{action}。"
                ),
                result="success",
            )

            messages.success(request, "学生下车状态登记成功。")

    except ValueError:
        _safe_record_operation(
            request=request,
            module="学生上下车登记",
            action="update",
            object_type="TransportTaskStudent",
            object_id=record_id,
            object_repr=f"任务ID：{pk}，学生记录ID：{record_id}",
            description="学生上下车登记失败：操作站点参数无效。",
            result="failure",
        )
        messages.error(request, "操作站点参数无效，请刷新页面后重试。")
    except ValidationError as exc:
        _safe_record_operation(
            request=request,
            module="学生上下车登记",
            action="update",
            object_type="TransportTaskStudent",
            object_id=record_id,
            object_repr=f"任务ID：{pk}，学生记录ID：{record_id}",
            description=(
                "学生"
                + ("上车" if operation == "boarding" else "下车")
                + "登记失败："
                + "；".join(exc.messages)[:500]
            ),
            result="failure",
        )
        messages.error(request, " ".join(exc.messages))

    return redirect("transport:driver_task_detail", pk=pk)


@role_required("driver")
@require_POST
def driver_student_boarding_view(request, pk, record_id):
    """司机在指定站点登记学生上车情况。"""
    return _handle_student_action(
        request, pk, record_id, "boarding"
    )


@role_required("driver")
@require_POST
def driver_student_alighting_view(request, pk, record_id):
    """司机在指定站点登记学生下车情况。"""
    return _handle_student_action(
        request, pk, record_id, "alighting"
    )
