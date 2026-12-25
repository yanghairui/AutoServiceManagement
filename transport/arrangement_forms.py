from django import forms
from django.db.models import Q
from django.utils import timezone

from students.models import Student
from vehicles.models import Vehicle
from routes.models import Route, Stop
from .models import StudentTransportArrangement, TransportSchedule


class ScheduleSelect(forms.Select):
    """为班次选项附加方向，供前端筛选。"""

    def __init__(self, *args, schedule_directions=None, **kwargs):
        self.schedule_directions = schedule_directions or {}
        super().__init__(*args, **kwargs)

    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        option = super().create_option(
            name, value, label, selected, index, subindex, attrs
        )
        schedule_id = str(value) if value else ""
        direction = self.schedule_directions.get(schedule_id)

        if direction:
            option["attrs"]["data-direction"] = direction

        return option


class StudentTransportArrangementForm(forms.ModelForm):
    class Meta:
        model = StudentTransportArrangement
        fields = [
            "student",
            "direction",
            "schedule",
            "weekday",
            "route",
            "pickup_stop",
            "dropoff_stop",
            "preferred_vehicle",
            "effective_from",
            "effective_to",
            "status",
            "notes",
        ]
        widgets = {
            "student": forms.Select(attrs={"class": "form-input"}),
            "direction": forms.Select(attrs={"class": "form-input", "id": "id_direction"}),
            "weekday": forms.Select(attrs={"class": "form-input"}),
            "route": forms.Select(attrs={"class": "form-input"}),
            "pickup_stop": forms.Select(attrs={"class": "form-input"}),
            "dropoff_stop": forms.Select(attrs={"class": "form-input"}),
            "preferred_vehicle": forms.Select(attrs={"class": "form-input"}),
            "effective_from": forms.DateInput(
                attrs={"class": "form-input", "type": "date"}
            ),
            "effective_to": forms.DateInput(
                attrs={"class": "form-input", "type": "date"}
            ),
            "status": forms.Select(attrs={"class": "form-input"}),
            "notes": forms.Textarea(
                attrs={
                    "class": "form-input",
                    "rows": 3,
                    "placeholder": "可填写特殊乘车说明",
                }
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields["student"].queryset = Student.objects.filter(
            status=Student.Status.ACTIVE
        ).order_by("student_no")

        self.fields["route"].queryset = Route.objects.filter(
            status=Route.Status.ACTIVE
        ).select_related("start_stop", "end_stop").order_by("name")

        self.fields["pickup_stop"].queryset = Stop.objects.filter(
            status=Stop.Status.ACTIVE
        ).order_by("name")

        self.fields["dropoff_stop"].queryset = Stop.objects.filter(
            status=Stop.Status.ACTIVE
        ).order_by("name")

        self.fields["preferred_vehicle"].queryset = Vehicle.objects.filter(
            status=Vehicle.Status.NORMAL
        ).order_by("plate_number")

        schedules = TransportSchedule.objects.filter(
            is_active=True
        ).order_by("direction", "sort_order", "departure_time")

        self.fields["schedule"].queryset = schedules
        self.fields["schedule"].required = True
        self.fields["schedule"].widget = ScheduleSelect(
            attrs={"class": "form-input", "id": "id_schedule"},
            schedule_directions={
                str(item.pk): item.direction for item in schedules
            },
        )
        self.fields["schedule"].widget.choices = self.fields["schedule"].choices

        self.fields["preferred_vehicle"].required = False
        self.fields["effective_to"].required = False

    def clean(self):
        cleaned_data = super().clean()

        student = cleaned_data.get("student")
        direction = cleaned_data.get("direction")
        schedule = cleaned_data.get("schedule")
        weekday = cleaned_data.get("weekday")
        route = cleaned_data.get("route")
        pickup = cleaned_data.get("pickup_stop")
        dropoff = cleaned_data.get("dropoff_stop")
        vehicle = cleaned_data.get("preferred_vehicle")
        effective_from = cleaned_data.get("effective_from")
        effective_to = cleaned_data.get("effective_to")
        status = cleaned_data.get("status")

        if schedule and direction and schedule.direction != direction:
            self.add_error("schedule", "所选班次与乘车方向不匹配。")

        if schedule and not schedule.is_active:
            self.add_error("schedule", "所选班次已停用，请重新选择。")

        if effective_from and effective_to and effective_to < effective_from:
            self.add_error("effective_to", "结束日期不能早于生效日期。")

        if route and not route.can_be_used:
            self.add_error("route", "该路线或路线起终点站点已停用。")

        if route and pickup and dropoff:
            route_sequences = {
                item.stop_id: item.sequence
                for item in route.route_stops.all()
            }

            if pickup.pk not in route_sequences:
                self.add_error("pickup_stop", "上车站点不属于所选路线。")

            if dropoff.pk not in route_sequences:
                self.add_error("dropoff_stop", "下车站点不属于所选路线。")

            if (
                pickup.pk in route_sequences
                and dropoff.pk in route_sequences
            ):
                pickup_sequence = route_sequences[pickup.pk]
                dropoff_sequence = route_sequences[dropoff.pk]

                if (
                    direction == StudentTransportArrangement.Direction.MORNING
                    and pickup_sequence >= dropoff_sequence
                ):
                    self.add_error(
                        "dropoff_stop",
                        "上学方向：下车站点必须位于上车站点之后。"
                    )

                elif (
                    direction == StudentTransportArrangement.Direction.AFTERNOON
                    and pickup_sequence <= dropoff_sequence
                ):
                    self.add_error(
                        "dropoff_stop",
                        "放学方向：下车站点必须位于上车站点之前。"
                    )

        if vehicle and vehicle.status != Vehicle.Status.NORMAL:
            self.add_error("preferred_vehicle", "优先车辆当前不是正常状态。")

        if (
            student
            and direction
            and weekday is not None
            and effective_from
            and status == StudentTransportArrangement.Status.ACTIVE
            and (not effective_to or effective_to >= effective_from)
        ):
            conflicts = StudentTransportArrangement.objects.filter(
                student=student,
                direction=direction,
                weekday=weekday,
                status=StudentTransportArrangement.Status.ACTIVE,
                effective_from__lte=effective_to or timezone.datetime.max.date(),
            ).filter(
                Q(effective_to__isnull=True)
                | Q(effective_to__gte=effective_from)
            )

            if self.instance.pk:
                conflicts = conflicts.exclude(pk=self.instance.pk)

            if conflicts.exists():
                self.add_error(
                    None,
                    "该学生在相同星期和乘车方向已有有效期重叠的固定乘车安排。",
                )

        return cleaned_data
