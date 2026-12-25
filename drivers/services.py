from django.core.exceptions import ValidationError
from django.db import transaction

from .models import Driver, DriverStatusHistory


@transaction.atomic
def change_driver_status(driver_id, new_status, operator, notes=""):
    """
    统一办理司机人事状态变更。
    所有状态变更必须经过此函数，确保保留历史记录。
    """

    driver = Driver.objects.select_for_update().get(pk=driver_id)

    valid_statuses = {
        value for value, label in Driver.Status.choices
    }

    if new_status not in valid_statuses:
        raise ValidationError("无效的司机人事状态。")

    old_status = driver.status

    if old_status == new_status:
        raise ValidationError("司机当前已经处于该状态。")

    terminal_statuses = {
        Driver.Status.DISMISSED,
        Driver.Status.RETIRED,
    }

    if old_status in terminal_statuses:
        raise ValidationError(
            "已解聘或已退休的司机不能直接恢复，请建立新的司机档案。"
        )

    allowed_transitions = {
        Driver.Status.ACTIVE: {
            Driver.Status.SUSPENDED,
            Driver.Status.DISMISSED,
            Driver.Status.RETIRED,
        },
        Driver.Status.SUSPENDED: {
            Driver.Status.ACTIVE,
            Driver.Status.DISMISSED,
            Driver.Status.RETIRED,
        },
    }

    if new_status not in allowed_transitions.get(old_status, set()):
        raise ValidationError("不允许进行此次人事状态变更。")

    driver.status = new_status
    driver.save(update_fields=["status", "updated_at"])

    DriverStatusHistory.objects.create(
        driver=driver,
        old_status=old_status,
        new_status=new_status,
        operator=operator,
        notes=notes,
    )

    return driver
