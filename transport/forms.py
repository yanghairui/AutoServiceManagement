from django import forms
from django.utils import timezone

from drivers.models import Driver
from vehicles.models import Vehicle
from routes.models import Route

from .models import TransportTask, TransportSchedule


class ScheduleSelect(forms.Select):
    def __init__(self, *args, schedule_directions=None, **kwargs):
        self.schedule_directions = schedule_directions or {}
        super().__init__(*args, **kwargs)

    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        option = super().create_option(
            name, value, label, selected, index, subindex=subindex, attrs=attrs
        )
        schedule_id = str(value) if value else ""
        direction = self.schedule_directions.get(schedule_id)
        if direction:
            option["attrs"]["data-direction"] = direction
        return option


class TransportTaskCreateForm(forms.Form):
    direction = forms.ChoiceField(
        label="出车方向",
        choices=TransportTask.Direction.choices,
        widget=forms.Select(attrs={"class": "form-input", "id": "id_direction"}),
    )

    schedule = forms.ModelChoiceField(
        label="乘车班次",
        queryset=TransportSchedule.objects.none(),
        required=False,
        empty_label="请选择乘车班次",
        widget=forms.Select(attrs={"class": "form-input", "id": "id_schedule"}),
    )

    driver = forms.ModelChoiceField(
        label="执行司机",
        queryset=Driver.objects.none(),
        widget=forms.Select(attrs={"class": "form-input"}),
    )

    vehicle = forms.ModelChoiceField(
        label="执行车辆",
        queryset=Vehicle.objects.none(),
        widget=forms.Select(attrs={"class": "form-input"}),
    )

    route = forms.ModelChoiceField(
        label="执行路线",
        queryset=Route.objects.none(),
        widget=forms.Select(attrs={"class": "form-input"}),
    )

    scheduled_start = forms.DateTimeField(
        label="计划出车时间",
        input_formats=["%Y-%m-%dT%H:%M"],
        widget=forms.DateTimeInput(
            format="%Y-%m-%dT%H:%M",
            attrs={"class": "form-input", "type": "datetime-local"},
        ),
    )

    scheduled_end = forms.DateTimeField(
        label="预计结束时间",
        input_formats=["%Y-%m-%dT%H:%M"],
        widget=forms.DateTimeInput(
            format="%Y-%m-%dT%H:%M",
            attrs={"class": "form-input", "type": "datetime-local"},
        ),
    )

    notes = forms.CharField(
        label="备注",
        required=False,
        widget=forms.Textarea(
            attrs={
                "class": "form-input",
                "rows": 4,
                "placeholder": "可填写本次出车的特殊说明",
            }
        ),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        today = timezone.localdate()

        self.fields["driver"].queryset = Driver.objects.filter(
            status=Driver.Status.ACTIVE,
            license_expiry__gte=today,
        ).order_by("name")

        self.fields["vehicle"].queryset = Vehicle.objects.filter(
            status=Vehicle.Status.NORMAL,
        ).order_by("plate_number")

        self.fields["route"].queryset = Route.objects.filter(
            status=Route.Status.ACTIVE,
        ).order_by("name")

        schedules = TransportSchedule.objects.filter(
            is_active=True,
        ).order_by("direction", "sort_order", "departure_time")

        self.fields["schedule"].queryset = schedules
        self.fields["schedule"].widget = ScheduleSelect(
            attrs={"class": "form-input", "id": "id_schedule"},
            schedule_directions={
                str(item.pk): item.direction for item in schedules
            },
        )
        self.fields["schedule"].widget.choices = self.fields["schedule"].choices

    def clean(self):
        cleaned_data = super().clean()

        direction = cleaned_data.get("direction")
        schedule = cleaned_data.get("schedule")
        start = cleaned_data.get("scheduled_start")
        end = cleaned_data.get("scheduled_end")

        if start and end and start >= end:
            self.add_error("scheduled_end", "预计结束时间必须晚于计划出车时间。")

        if direction == TransportTask.Direction.TEMPORARY:
            if schedule:
                self.add_error("schedule", "临时任务不需要选择固定班次。")
        elif direction in (
            TransportTask.Direction.MORNING,
            TransportTask.Direction.AFTERNOON,
        ):
            if not schedule:
                self.add_error("schedule", "上学和放学任务必须选择乘车班次。")
            else:
                if schedule.direction != direction:
                    self.add_error("schedule", "所选班次与出车方向不一致。")

                if not schedule.is_active:
                    self.add_error("schedule", "所选班次已停用。")

                if start:
                    local_start = timezone.localtime(start)
                    actual_time = local_start.time().replace(
                        tzinfo=None, second=0, microsecond=0
                    )
                    if actual_time != schedule.departure_time:
                        self.add_error(
                            "scheduled_start",
                            f"计划出车时间必须与所选班次一致：{schedule.departure_time.strftime('%H:%M')}。",
                        )

        return cleaned_data
