from django import forms
from django.db.models import Q
from django.utils import timezone

from students.models import Student
from routes.models import Stop
from .models import (
    StudentTransportArrangement,
    TransportChangeRequest,
    TransportSchedule,
)


class TransportChangeRequestForm(forms.ModelForm):

    requested_schedule = forms.ModelChoiceField(
        label="申请调整后的班次",
        queryset=TransportSchedule.objects.none(),
        empty_label="请选择班次",
    )

    requested_stop = forms.ModelChoiceField(
        label="申请调整的站点",
        queryset=Stop.objects.none(),
        empty_label="请选择站点",
    )

    class Meta:
        model = TransportChangeRequest
        fields = [
            "student",
            "request_date",
            "direction",
            "requested_schedule",
            "requested_stop",
            "reason",
        ]
        widgets = {
            "student": forms.Select(attrs={"class": "form-input"}),
            "request_date": forms.DateInput(attrs={
                "class": "form-input",
                "type": "date",
                "min": timezone.localdate().isoformat(),
            }),
            "direction": forms.Select(attrs={"class": "form-input"}),
            "reason": forms.Textarea(attrs={
                "class": "form-input",
                "rows": 4,
                "placeholder": "请说明本次临时乘车变更的原因",
            }),
        }

    def __init__(self, *args, **kwargs):
        self.parent = kwargs.pop("parent")
        self.original_arrangement = None
        super().__init__(*args, **kwargs)

        self.fields["student"].queryset = (
            Student.objects.filter(
                parents=self.parent,
                status=Student.Status.ACTIVE,
            )
            .distinct()
            .order_by("student_no")
        )

        self.fields["requested_stop"].queryset = (
            Stop.objects.filter(status=Stop.Status.ACTIVE).order_by("name")
        )

        direction = (
            self.data.get("direction")
            or self.initial.get("direction")
        )

        schedules = TransportSchedule.objects.filter(is_active=True)

        if direction:
            schedules = schedules.filter(direction=direction)

        self.fields["requested_schedule"].queryset = schedules.order_by(
            "sort_order", "departure_time"
        )

    def clean(self):
        cleaned_data = super().clean()

        student = cleaned_data.get("student")
        request_date = cleaned_data.get("request_date")
        direction = cleaned_data.get("direction")
        schedule = cleaned_data.get("requested_schedule")
        stop = cleaned_data.get("requested_stop")
        reason = (cleaned_data.get("reason") or "").strip()

        if request_date and request_date < timezone.localdate():
            self.add_error("request_date", "不能申请过去日期的乘车变更。")

        if not reason:
            self.add_error("reason", "请填写本次变更原因。")

        if not all([student, request_date, direction, schedule, stop]):
            return cleaned_data

        if not Student.objects.filter(
            pk=student.pk,
            parents=self.parent,
            status=Student.Status.ACTIVE,
        ).exists():
            self.add_error("student", "只能为本人关联的在读学生提交申请。")
            return cleaned_data

        if schedule.direction != direction or not schedule.is_active:
            self.add_error("requested_schedule", "请选择当前方向已启用的班次。")

        weekday = request_date.weekday()

        arrangements = (
            StudentTransportArrangement.objects.filter(
                student=student,
                direction=direction,
                weekday=weekday,
                status=StudentTransportArrangement.Status.ACTIVE,
                effective_from__lte=request_date,
            )
            .filter(
                Q(effective_to__isnull=True)
                | Q(effective_to__gte=request_date)
            )
            .select_related(
                "route",
                "pickup_stop",
                "dropoff_stop",
                "schedule",
            )
        )

        arrangement = arrangements.first()

        if not arrangement:
            self.add_error(
                None,
                "该学生在申请日期和乘车方向没有有效的固定乘车安排，无法申请临时变更。",
            )
            return cleaned_data

        self.original_arrangement = arrangement

        if not arrangement.route.can_be_used:
            self.add_error(None, "原乘车路线当前不可用，暂时不能提交变更申请。")
            return cleaned_data

        route_sequences = {
            item.stop_id: item.sequence
            for item in arrangement.route.route_stops.select_related("stop").filter(
                stop__status=Stop.Status.ACTIVE
            )
        }

        if stop.pk not in route_sequences:
            self.add_error("requested_stop", "申请站点不属于原路线的有效站点。")
            return cleaned_data

        if direction == StudentTransportArrangement.Direction.MORNING:
            if route_sequences[stop.pk] >= route_sequences[arrangement.dropoff_stop_id]:
                self.add_error(
                    "requested_stop",
                    "上学申请的新上车站点必须位于原下车站点之前。",
                )

            same_stop = stop.pk == arrangement.pickup_stop_id

        elif direction == StudentTransportArrangement.Direction.AFTERNOON:
            # 放学方向允许选择原路线上的任意有效下车站点。
            same_stop = stop.pk == arrangement.dropoff_stop_id

        else:
            self.add_error("direction", "无效的乘车方向。")
            return cleaned_data

        same_schedule = schedule.pk == arrangement.schedule_id

        if same_stop and same_schedule:
            self.add_error(
                None,
                "申请的班次和站点与原安排完全相同，无需提交变更。",
            )

        duplicate = TransportChangeRequest.objects.filter(
            student=student,
            request_date=request_date,
            direction=direction,
            status__in=[
                TransportChangeRequest.Status.PENDING,
                TransportChangeRequest.Status.APPROVED,
            ],
        )

        if duplicate.exists():
            self.add_error(
                None,
                "该学生在此日期和乘车方向已有待审核或已通过的变更申请。",
            )

        return cleaned_data

    def save(self, commit=True):
        instance = super().save(commit=False)
        arrangement = self.original_arrangement
        schedule = self.cleaned_data["requested_schedule"]
        stop = self.cleaned_data["requested_stop"]

        instance.parent = self.parent
        instance.original_arrangement = arrangement
        instance.requested_schedule = schedule

        if instance.direction == StudentTransportArrangement.Direction.MORNING:
            instance.requested_pickup_stop = stop
            instance.requested_dropoff_stop = None
        else:
            instance.requested_pickup_stop = None
            instance.requested_dropoff_stop = stop

        instance.original_snapshot = {
            "arrangement_id": arrangement.pk,
            "route_id": arrangement.route_id,
            "route_name": arrangement.route.name,
            "schedule_id": arrangement.schedule_id,
            "schedule_time": (
                arrangement.schedule.departure_time.strftime("%H:%M")
                if arrangement.schedule_id else None
            ),
            "pickup_stop_id": arrangement.pickup_stop_id,
            "pickup_stop_name": arrangement.pickup_stop.name,
            "dropoff_stop_id": arrangement.dropoff_stop_id,
            "dropoff_stop_name": arrangement.dropoff_stop.name,
            "preferred_vehicle_id": arrangement.preferred_vehicle_id,
            "effective_from": arrangement.effective_from.isoformat(),
            "effective_to": (
                arrangement.effective_to.isoformat()
                if arrangement.effective_to else None
            ),
        }

        if commit:
            instance.save()

        return instance
