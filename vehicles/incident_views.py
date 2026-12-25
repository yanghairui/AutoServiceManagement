from django import forms
from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from accounts.decorators import role_required
from students.models import Student
from transport.models import TransportTask
from .models import VehicleIncident
from system_manage.audit import record_operation


def _safe_record_operation(**kwargs):
    """日志写入失败不能影响异常上报和处理。"""
    try:
        record_operation(**kwargs)
    except Exception:
        pass


class VehicleIncidentReportForm(forms.ModelForm):
    occurred_at = forms.DateTimeField(
        label="发生时间",
        input_formats=["%Y-%m-%dT%H:%M"],
        widget=forms.DateTimeInput(
            attrs={"class": "form-input", "type": "datetime-local"},
            format="%Y-%m-%dT%H:%M",
        ),
    )

    class Meta:
        model = VehicleIncident
        fields = [
            "incident_type",
            "student",
            "occurred_at",
            "location",
            "description",
        ]
        widgets = {
            "incident_type": forms.Select(attrs={"class": "form-input"}),
            "student": forms.Select(attrs={"class": "form-input"}),
            "location": forms.TextInput(attrs={
                "class": "form-input",
                "placeholder": "请输入异常发生地点",
            }),
            "description": forms.Textarea(attrs={
                "class": "form-input",
                "rows": 5,
                "placeholder": "请详细描述异常情况",
            }),
        }

    def __init__(self, *args, task=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["student"].required = False
        self.fields["student"].empty_label = "不涉及具体学生"

        if task is not None:
            student_ids = task.task_students.values_list(
                "student_id", flat=True
            )
            self.fields["student"].queryset = Student.objects.filter(
                pk__in=student_ids
            ).order_by("name")
        else:
            self.fields["student"].queryset = Student.objects.none()


class VehicleIncidentHandleForm(forms.ModelForm):
    class Meta:
        model = VehicleIncident
        fields = ["status", "handling_result"]
        widgets = {
            "status": forms.Select(attrs={"class": "form-input"}),
            "handling_result": forms.Textarea(attrs={
                "class": "form-input",
                "rows": 5,
                "placeholder": "填写调度处理意见和处理结果",
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["status"].choices = [
            (VehicleIncident.Status.PROCESSING, "处理中"),
            (VehicleIncident.Status.RESOLVED, "已处理"),
        ]

    def clean(self):
        cleaned = super().clean()
        if (
            cleaned.get("status") == VehicleIncident.Status.RESOLVED
            and not (cleaned.get("handling_result") or "").strip()
        ):
            self.add_error("handling_result", "标记为已处理时必须填写处理结果。")
        return cleaned


@role_required("driver")
def driver_incident_create_view(request, pk):
    task = get_object_or_404(
        TransportTask.objects.filter(
            driver__user=request.user,
            status=TransportTask.Status.IN_PROGRESS,
        ).select_related("vehicle", "driver"),
        pk=pk,
    )

    if request.method == "POST":
        form = VehicleIncidentReportForm(request.POST, task=task)
        if form.is_valid():
            incident = form.save(commit=False)
            incident.task = task
            incident.vehicle = task.vehicle
            incident.reporter = request.user
            incident.status = VehicleIncident.Status.PENDING
            incident.save()

            _safe_record_operation(
                request=request,
                module="车辆异常管理",
                action="create",
                object_type="VehicleIncident",
                object_id=incident.pk,
                object_repr=f"车辆异常ID：{incident.pk}",
                description=(
                    f"司机上报车辆异常，任务编号：{task.task_no}，"
                    f"车辆：{task.vehicle}，异常类型：{incident.incident_type}。"
                ),
                result="success",
            )

            messages.success(request, "异常已成功上报，请等待调度员处理。")
            return redirect("transport:driver_task_detail", pk=task.pk)
    else:
        form = VehicleIncidentReportForm(
            task=task,
            initial={
                "occurred_at": timezone.localtime().strftime("%Y-%m-%dT%H:%M")
            },
        )

    return render(
        request,
        "vehicles/incident_form.html",
        {"form": form, "task": task},
    )


@role_required("admin", "dispatcher")
def incident_list_view(request):
    incidents = VehicleIncident.objects.select_related(
        "vehicle", "task", "student", "reporter", "handled_by"
    )

    selected_status = request.GET.get("status", "")
    valid_statuses = dict(VehicleIncident.Status.choices)

    if selected_status in valid_statuses:
        incidents = incidents.filter(status=selected_status)
    else:
        selected_status = ""

    return render(
        request,
        "vehicles/incident_list.html",
        {
            "incidents": incidents,
            "selected_status": selected_status,
            "status_choices": VehicleIncident.Status.choices,
        },
    )


@role_required("admin", "dispatcher")
def incident_handle_view(request, pk):
    incident = get_object_or_404(
        VehicleIncident.objects.select_related(
            "vehicle", "task", "student", "reporter", "handled_by"
        ),
        pk=pk,
    )

    if incident.status == VehicleIncident.Status.RESOLVED:
        if request.method == "POST":
            messages.error(request, "该异常已经处理完成，不能再次修改。")
            return redirect("transport:incident_list")

        return render(
            request,
            "vehicles/incident_handle.html",
            {"incident": incident, "locked": True},
        )

    if request.method == "POST":
        form = VehicleIncidentHandleForm(request.POST, instance=incident)

        if form.is_valid():
            old_status = incident.status
            new_status = form.cleaned_data["status"]

            incident = form.save(commit=False)
            incident.handled_by = request.user

            if new_status == VehicleIncident.Status.RESOLVED:
                incident.handled_at = timezone.now()
            else:
                incident.handled_at = None

            incident.save()

            status_labels = dict(VehicleIncident.Status.choices)

            _safe_record_operation(
                request=request,
                module="车辆异常管理",
                action="update",
                object_type="VehicleIncident",
                object_id=incident.pk,
                object_repr=f"车辆异常ID：{incident.pk}",
                description=(
                    f"调度员处理车辆异常，状态由"
                    f"{status_labels.get(old_status, old_status)}"
                    f"变更为{status_labels.get(new_status, new_status)}。"
                    f"处理结果：{incident.handling_result[:300]}"
                ),
                result="success",
            )

            messages.success(request, "异常处理记录已保存。")
            return redirect("transport:incident_list")
    else:
        form = VehicleIncidentHandleForm(
            instance=incident,
            initial={"status": VehicleIncident.Status.PROCESSING},
        )

    return render(
        request,
        "vehicles/incident_handle.html",
        {"incident": incident, "form": form, "locked": False},
    )