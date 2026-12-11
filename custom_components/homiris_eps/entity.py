"""Base entity classes for the EPS / Homiris integration."""

from __future__ import annotations

from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .coordinator import EPSDataUpdateCoordinator
from .models import EPSEquipment


class EPSHubEntity(CoordinatorEntity[EPSDataUpdateCoordinator]):
    """Base entity attached to the main EPS / Homiris hub device."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: EPSDataUpdateCoordinator, key: str) -> None:
        """Initialize a hub entity."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.site.site_id}_{key}"
        self._attr_device_info = coordinator.hub_device_info


class EPSEquipmentEntity(CoordinatorEntity[EPSDataUpdateCoordinator]):
    """Base entity attached to a discovered EPS / Homiris equipment device."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: EPSDataUpdateCoordinator,
        equipment: EPSEquipment,
        key: str,
    ) -> None:
        """Initialize an equipment entity."""
        super().__init__(coordinator)
        self._device_id = equipment.device_id
        self._attr_unique_id = (
            f"{coordinator.site.site_id}_eq_{equipment.device_id}_{key}"
        )
        self._attr_device_info = coordinator.equipment_device_info(equipment)

    @property
    def equipment(self) -> EPSEquipment | None:
        """Return the latest equipment snapshot from the coordinator."""
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.equipments.get(self._device_id)

    @property
    def available(self) -> bool:
        """Return whether the equipment is still present in coordinator data."""
        return super().available and self.equipment is not None
