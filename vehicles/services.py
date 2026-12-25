from django.core.exceptions import ValidationError
from django.db import transaction

from .models import Vehicle, VehicleStatusHistory


@transaction.atomic
def change_vehicle_status(vehicle_id, new_status, operator=None, notes=""):
    vehicle = Vehicle.objects.select_for_update().get(pk=vehicle_id)

    valid_statuses = Vehicle.Status.values
    if new_status not in valid_statuses:
        raise ValidationError("无效的车辆状态。")

    old_status = vehicle.status

    if old_status == new_status:
        raise ValidationError("车辆当前已经是该状态，无需重复变更。")

    vehicle.status = new_status
    vehicle.save(update_fields=["status", "updated_at"])

    VehicleStatusHistory.objects.create(
        vehicle=vehicle,
        old_status=old_status,
        new_status=new_status,
        operator=operator,
        notes=notes
    )

    return vehicle
