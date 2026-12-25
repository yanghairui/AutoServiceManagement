from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.shortcuts import render, redirect, get_object_or_404
from django.http import JsonResponse
from django.views.decorators.http import require_POST
from datetime import date
from django.db.models import Q
from django.utils import timezone

from accounts.decorators import role_required
from students.models import ParentProfile, Student
from .models import (
    TransportChangeRequest,
    StudentTransportArrangement,
    TransportSchedule,
)
from .change_request_forms import TransportChangeRequestForm
from system_manage.audit import record_operation


def _safe_record_operation(**kwargs):
    try:
        record_operation(**kwargs)
    except Exception:
        pass


@login_required
@role_required("parent")
def parent_change_request_list_view(request):
    parent = get_object_or_404(
        ParentProfile,
        user=request.user,
    )

    requests = (
        TransportChangeRequest.objects
        .filter(parent=parent)
        .select_related(
            "student",
            "original_arrangement",
            "requested_pickup_stop",
            "requested_dropoff_stop",
            "requested_schedule",
            "reviewed_by",
        )
        .order_by("-created_at")
    )

    return render(
        request,
        "transport/parent_change_request_list.html",
        {
            "change_requests": requests,
        },
    )


@login_required
@role_required("parent")
def parent_change_request_create_view(request):
    parent = get_object_or_404(
        ParentProfile,
        user=request.user,
    )

    if request.method == "POST":
        form = TransportChangeRequestForm(
            request.POST,
            parent=parent,
        )

        if form.is_valid():
            try:
                with transaction.atomic():
                    change_request = form.save()
            except IntegrityError as exc:
                _safe_record_operation(
                    request=request,
                    module="临时乘车变更申请",
                    action="create",
                    object_type="TransportChangeRequest",
                    object_repr="申请提交失败",
                    description=f"家长 {parent.pk} 提交临时乘车变更申请失败：{exc}",
                    result="failure",
                )
                messages.error(
                    request,
                    "该日期和乘车方向已有有效申请，请刷新页面后查看。",
                )
            else:
                _safe_record_operation(
                    request=request,
                    module="临时乘车变更申请",
                    action="create",
                    object_type="TransportChangeRequest",
                    object_id=change_request.pk,
                    object_repr=f"申请 #{change_request.pk}",
                    description=(
                        f"家长提交临时乘车变更申请；"
                        f"学生：{change_request.student}；"
                        f"日期：{change_request.request_date}；"
                        f"方向：{change_request.get_direction_display()}"
                    ),
                    result="success",
                )
                messages.success(
                    request,
                    "临时乘车变更申请已提交，请等待调度员审核。",
                )
                return redirect("transport:parent_change_request_list")
    else:
        form = TransportChangeRequestForm(parent=parent)

    return render(
        request,
        "transport/parent_change_request_form.html",
        {
            "form": form,
        },
    )


@login_required
@role_required("parent")
def parent_change_request_options_view(request):
    """仅向家长返回其关联学生在指定日期的有效路线站点和开放班次。"""

    parent = get_object_or_404(ParentProfile, user=request.user)

    try:
        student_id = int(request.GET.get("student", ""))
        request_date = date.fromisoformat(request.GET.get("request_date", ""))
        direction = request.GET.get("direction", "")
    except (TypeError, ValueError):
        return JsonResponse(
            {"error": "请先正确选择学生、日期和乘车方向。"},
            status=400,
        )

    if direction not in ("morning", "afternoon"):
        return JsonResponse({"error": "乘车方向无效。"}, status=400)

    student = get_object_or_404(
        Student.objects.filter(
            parents=parent,
            status=Student.Status.ACTIVE,
        ),
        pk=student_id,
    )

    if request_date < timezone.localdate():
        return JsonResponse({"error": "不能查询过去日期的乘车安排。"}, status=400)

    arrangement = (
        StudentTransportArrangement.objects.filter(
            student=student,
            direction=direction,
            weekday=request_date.weekday(),
            status=StudentTransportArrangement.Status.ACTIVE,
            effective_from__lte=request_date,
        )
        .filter(
            Q(effective_to__isnull=True)
            | Q(effective_to__gte=request_date)
        )
        .select_related("route", "pickup_stop", "dropoff_stop")
        .first()
    )

    if not arrangement:
        return JsonResponse(
            {"error": "该学生在所选日期和方向没有有效的固定乘车安排。"},
            status=404,
        )

    if not arrangement.route.can_be_used:
        return JsonResponse({"error": "该学生的原乘车路线当前不可用。"}, status=400)

    stops = [
        {
            "id": item.stop_id,
            "name": item.stop.name,
            "sequence": item.sequence,
        }
        for item in arrangement.route.route_stops.select_related("stop")
        .filter(stop__status="active")
        .order_by("sequence")
    ]

    schedules = [
        {
            "id": item.pk,
            "time": item.departure_time.strftime("%H:%M"),
        }
        for item in TransportSchedule.objects.filter(
            direction=direction,
            is_active=True,
        ).order_by("sort_order", "departure_time")
    ]

    return JsonResponse({
        "direction": direction,
        "route_name": arrangement.route.name,
        "pickup_stop_id": arrangement.pickup_stop_id,
        "dropoff_stop_id": arrangement.dropoff_stop_id,
        "stops": stops,
        "schedules": schedules,
    })


@role_required("admin", "dispatcher")
def change_request_review_list_view(request):
    """管理员和调度员查看临时乘车变更申请。"""

    requests = (
        TransportChangeRequest.objects
        .select_related(
            "parent",
            "student",
            "original_arrangement",
            "requested_schedule",
            "requested_pickup_stop",
            "requested_dropoff_stop",
            "reviewed_by",
        )
        .order_by("status", "-created_at")
    )

    return render(
        request,
        "transport/change_request_review_list.html",
        {
            "change_requests": requests,
        },
    )


@role_required("admin", "dispatcher")
@require_POST
def change_request_review_action_view(request, pk):
    """处理临时乘车变更申请的审核结果。"""

    action = request.POST.get("action", "").strip()
    review_notes = request.POST.get("review_notes", "").strip()

    if action not in (
        TransportChangeRequest.Status.APPROVED,
        TransportChangeRequest.Status.REJECTED,
    ):
        _safe_record_operation(
            request=request,
            module="临时乘车变更审核",
            action="update",
            object_type="TransportChangeRequest",
            object_id=pk,
            object_repr=f"申请 #{pk}",
            description="审核失败：无效的审核操作。",
            result="failure",
        )
        messages.error(request, "无效的审核操作。")
        return redirect("transport:change_request_review_list")

    if action == TransportChangeRequest.Status.REJECTED and not review_notes:
        _safe_record_operation(
            request=request,
            module="临时乘车变更审核",
            action="update",
            object_type="TransportChangeRequest",
            object_id=pk,
            object_repr=f"申请 #{pk}",
            description="审核失败：拒绝申请时未填写审核意见。",
            result="failure",
        )
        messages.error(request, "拒绝申请时必须填写审核意见。")
        return redirect("transport:change_request_review_list")

    try:
        with transaction.atomic():
            change_request = get_object_or_404(
                TransportChangeRequest.objects.select_for_update(),
                pk=pk,
            )

            if change_request.status != TransportChangeRequest.Status.PENDING:
                _safe_record_operation(
                    request=request,
                    module="临时乘车变更审核",
                    action="update",
                    object_type="TransportChangeRequest",
                    object_id=change_request.pk,
                    object_repr=f"申请 #{change_request.pk}",
                    description=(
                        f"审核失败：申请当前状态为 "
                        f"{change_request.get_status_display()}，不能重复处理。"
                    ),
                    result="failure",
                )
                messages.warning(request, "该申请已经审核，不能重复处理。")
                return redirect("transport:change_request_review_list")

            change_request.status = action
            change_request.reviewed_by = request.user
            change_request.reviewed_at = timezone.now()
            change_request.review_notes = review_notes
            change_request.save(
                update_fields=[
                    "status",
                    "reviewed_by",
                    "reviewed_at",
                    "review_notes",
                    "updated_at",
                ]
            )

    except IntegrityError as exc:
        _safe_record_operation(
            request=request,
            module="临时乘车变更审核",
            action="update",
            object_type="TransportChangeRequest",
            object_id=pk,
            object_repr=f"申请 #{pk}",
            description=f"审核失败，数据库约束冲突：{exc}",
            result="failure",
        )
        messages.error(
            request,
            "审核未能完成，可能存在同一学生同一天同一方向的有效申请。",
        )
        return redirect("transport:change_request_review_list")

    _safe_record_operation(
        request=request,
        module="临时乘车变更审核",
        action="update",
        object_type="TransportChangeRequest",
        object_id=change_request.pk,
        object_repr=f"申请 #{change_request.pk}",
        description=(
            f"审核人：{request.user}；"
            f"审核结果：{change_request.get_status_display()}；"
            f"审核意见：{review_notes or '无'}"
        ),
        result="success",
    )

    if action == TransportChangeRequest.Status.APPROVED:
        messages.success(request, "申请已审核通过。")
    else:
        messages.success(request, "申请已拒绝。")

    return redirect("transport:change_request_review_list")
