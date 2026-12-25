from django.contrib import messages
from django.shortcuts import render, redirect, get_object_or_404
from django.db.models import Q
from django.views.decorators.http import require_POST

from accounts.decorators import role_required
from .models import StudentTransportArrangement
from .arrangement_forms import StudentTransportArrangementForm
from system_manage.audit import record_operation


def _safe_record_operation(**kwargs):
    """日志写入失败不能影响乘车安排业务。"""
    try:
        record_operation(**kwargs)
    except Exception:
        pass


@role_required("admin", "dispatcher")
def arrangement_list_view(request):
    arrangements = (
        StudentTransportArrangement.objects
        .select_related(
            "student",
            "route",
            "pickup_stop",
            "dropoff_stop",
            "preferred_vehicle",
            "schedule",
        )
        .order_by(
            "student__student_no",
            "weekday",
            "direction",
        )
    )

    keyword = request.GET.get("q", "").strip()

    if keyword:
        arrangements = arrangements.filter(
            Q(student__name__icontains=keyword)
            | Q(student__student_no__icontains=keyword)
            | Q(route__name__icontains=keyword)
        )

    return render(
        request,
        "transport/arrangement_list.html",
        {
            "arrangements": arrangements,
            "keyword": keyword,
        },
    )


@role_required("admin", "dispatcher")
def arrangement_create_view(request):
    if request.method == "POST":
        form = StudentTransportArrangementForm(request.POST)

        if form.is_valid():
            arrangement = form.save()

            _safe_record_operation(
                request=request,
                module="固定乘车安排",
                action="create",
                object_type="StudentTransportArrangement",
                object_id=arrangement.pk,
                object_repr=f"学生：{arrangement.student}，安排ID：{arrangement.pk}",
                description="创建学生固定乘车安排。",
                result="success",
            )

            messages.success(request, "学生固定乘车安排创建成功。")
            return redirect("transport:arrangement_list")
    else:
        form = StudentTransportArrangementForm()

    return render(
        request,
        "transport/arrangement_form.html",
        {
            "form": form,
            "page_title": "新增学生固定乘车安排",
            "submit_text": "保存乘车安排",
        },
    )


@role_required("admin", "dispatcher")
def arrangement_edit_view(request, pk):
    arrangement = get_object_or_404(
        StudentTransportArrangement,
        pk=pk,
    )

    if request.method == "POST":
        form = StudentTransportArrangementForm(
            request.POST,
            instance=arrangement,
        )

        if form.is_valid():
            arrangement = form.save()

            _safe_record_operation(
                request=request,
                module="固定乘车安排",
                action="update",
                object_type="StudentTransportArrangement",
                object_id=arrangement.pk,
                object_repr=f"学生：{arrangement.student}，安排ID：{arrangement.pk}",
                description="修改学生固定乘车安排。",
                result="success",
            )

            messages.success(request, "学生固定乘车安排修改成功。")
            return redirect("transport:arrangement_list")
    else:
        form = StudentTransportArrangementForm(instance=arrangement)

    return render(
        request,
        "transport/arrangement_form.html",
        {
            "form": form,
            "page_title": "编辑学生固定乘车安排",
            "submit_text": "保存修改",
            "arrangement": arrangement,
        },
    )


@role_required("admin", "dispatcher")
@require_POST
def arrangement_deactivate_view(request, pk):
    arrangement = get_object_or_404(
        StudentTransportArrangement,
        pk=pk,
    )

    if arrangement.status == StudentTransportArrangement.Status.ACTIVE:
        arrangement.status = StudentTransportArrangement.Status.INACTIVE
        arrangement.save(update_fields=["status", "updated_at"])

        _safe_record_operation(
            request=request,
            module="固定乘车安排",
            action="update",
            object_type="StudentTransportArrangement",
            object_id=arrangement.pk,
            object_repr=f"学生：{arrangement.student}，安排ID：{arrangement.pk}",
            description="停用学生固定乘车安排。",
            result="success",
        )

        messages.success(request, "该学生固定乘车安排已停用。")
    else:
        messages.info(request, "该乘车安排已经处于停用状态。")

    return redirect("transport:arrangement_list")
