from django.contrib import messages
from django.core.exceptions import ValidationError
from django.shortcuts import render, redirect

from accounts.decorators import role_required

from .forms import TransportTaskCreateForm
from .services import create_transport_task
from system_manage.audit import record_operation


def _safe_record_operation(**kwargs):
    """日志写入失败不能影响正常业务。"""
    try:
        record_operation(**kwargs)
    except Exception:
        pass


@role_required("admin", "dispatcher")
def create_task_view(request):
    if request.method == "POST":
        form = TransportTaskCreateForm(request.POST)

        if form.is_valid():
            try:
                task = create_transport_task(
                    direction=form.cleaned_data["direction"],
                    driver_id=form.cleaned_data["driver"].pk,
                    vehicle_id=form.cleaned_data["vehicle"].pk,
                    route_id=form.cleaned_data["route"].pk,
                    schedule_id=(
                        form.cleaned_data["schedule"].pk
                        if form.cleaned_data["schedule"]
                        else None
                    ),
                    scheduled_start=form.cleaned_data["scheduled_start"],
                    scheduled_end=form.cleaned_data["scheduled_end"],
                    operator=request.user,
                    notes=form.cleaned_data["notes"],
                )

                _safe_record_operation(
                    request=request,
                    module="出车任务",
                    action="create",
                    object_type="TransportTask",
                    object_id=task.pk,
                    object_repr=task.task_no,
                    description="管理员或调度员创建出车任务。",
                    result="success",
                )

                messages.success(
                    request,
                    f"出车任务创建成功，任务编号：{task.task_no}",
                )
                return redirect("transport:create_task")

            except ValidationError as exc:
                _safe_record_operation(
                    request=request,
                    module="出车任务",
                    action="create",
                    object_type="TransportTask",
                    description=(
                        "出车任务创建失败："
                        + "；".join(exc.messages)[:500]
                    ),
                    result="failure",
                )

                for error in exc.messages:
                    form.add_error(None, error)

    else:
        form = TransportTaskCreateForm()

    return render(
        request,
        "transport/create_task.html",
        {"form": form},
    )
