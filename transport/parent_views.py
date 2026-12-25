from django.core.paginator import Paginator
from django.db.models import Prefetch, Q
from django.shortcuts import render
from django.utils import timezone

from accounts.decorators import role_required
from .models import (
    StudentTransportArrangement,
    TransportTaskStudent,
    TransportTaskStudentEvent,
)


@role_required("parent")
def parent_arrangement_list_view(request):
    today = timezone.localdate()

    arrangements = (
        StudentTransportArrangement.objects
        .filter(
            student__parents__user=request.user,
            status=StudentTransportArrangement.Status.ACTIVE,
            effective_from__lte=today,
        )
        .filter(
            Q(effective_to__isnull=True)
            | Q(effective_to__gte=today)
        )
        .select_related(
            "student",
            "schedule",
            "route",
            "pickup_stop",
            "dropoff_stop",
        )
        .distinct()
        .order_by(
            "student__student_no",
            "weekday",
            "direction",
        )
    )

    return render(
        request,
        "transport/parent_arrangement_list.html",
        {
            "arrangements": arrangements,
            "today": today,
        },
    )


@role_required("parent")
def parent_history_list_view(request):
    historical_statuses = [
        "completed",
        "cancelled",
        "abnormal",
    ]

    records = (
        TransportTaskStudent.objects
        .filter(
            student__parents__user=request.user,
            task__status__in=historical_statuses,
        )
        .select_related(
            "student",
            "task",
            "task__route",
            "task__schedule",
            "pickup_stop",
            "dropoff_stop",
        )
        .prefetch_related(
            Prefetch(
                "events",
                queryset=TransportTaskStudentEvent.objects
                .select_related("stop")
                .order_by("occurred_at"),
            )
        )
        .distinct()
        .order_by("-task__scheduled_start", "student__student_no")
    )

    paginator = Paginator(records, 50)
    page_obj = paginator.get_page(request.GET.get("page"))

    return render(
        request,
        "transport/parent_history_list.html",
        {
            "page_obj": page_obj,
            "records": page_obj.object_list,
        },
    )
