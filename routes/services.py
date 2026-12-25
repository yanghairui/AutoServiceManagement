from django.db import transaction
from django.db.models import Max

from .models import RouteVersion


@transaction.atomic
def record_route_version(route, operator=None, change_notes=""):
    """
    保存路线当前状态的完整快照。
    每次后台保存路线及其站点后，生成一个新版本。
    """
    route = (
        route.__class__.objects
        .select_for_update()
        .select_related("start_stop", "end_stop")
        .get(pk=route.pk)
    )

    stops = route.route_stops.select_related("stop").order_by("sequence")

    snapshot = {
        "route_code": route.route_code,
        "name": route.name,
        "route_type": route.route_type,
        "route_type_display": route.get_route_type_display(),
        "start_stop": {
            "id": route.start_stop_id,
            "name": route.start_stop.name,
            "address": route.start_stop.address,
        },
        "end_stop": {
            "id": route.end_stop_id,
            "name": route.end_stop.name,
            "address": route.end_stop.address,
        },
        "estimated_minutes": route.estimated_minutes,
        "status": route.status,
        "status_display": route.get_status_display(),
        "notes": route.notes,
        "stops": [
            {
                "sequence": item.sequence,
                "stop_id": item.stop_id,
                "stop_name": item.stop.name,
                "address": item.stop.address,
                "latitude": str(item.stop.latitude) if item.stop.latitude is not None else None,
                "longitude": str(item.stop.longitude) if item.stop.longitude is not None else None,
                "estimated_arrival_minutes": item.estimated_arrival_minutes,
                "notes": item.notes,
            }
            for item in stops
        ],
    }

    latest = route.versions.aggregate(
        latest_number=Max("version_number")
    )["latest_number"] or 0

    return RouteVersion.objects.create(
        route=route,
        version_number=latest + 1,
        snapshot=snapshot,
        change_notes=change_notes,
        created_by=operator,
    )
