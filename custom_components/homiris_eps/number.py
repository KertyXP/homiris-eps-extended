"""Number platform for configuring EPS / Homiris polling rates."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    DOMAIN,
    MAX_EQUIPMENT_POLLING_INTERVAL_MIN,
    MAX_POLLING_INTERVAL_MIN,
    MIN_EQUIPMENT_POLLING_INTERVAL_MIN,
    MIN_POLLING_INTERVAL_MIN,
)
from .coordinator import EPSDataUpdateCoordinator
from .entity import EPSHubEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the EPS polling interval number entities."""
    coordinator: EPSDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        [
            EPSPollingIntervalNumber(coordinator),
            EPSEquipmentPollingIntervalNumber(coordinator),
        ]
    )


class EPSPollingIntervalNumber(EPSHubEntity, NumberEntity):
    """Configurable alarm polling interval in minutes (minimum 2 minutes)."""

    _attr_translation_key = "polling_interval"
    _attr_icon = "mdi:timer-cog-outline"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_mode = NumberMode.BOX
    _attr_native_min_value = float(MIN_POLLING_INTERVAL_MIN)
    _attr_native_max_value = float(MAX_POLLING_INTERVAL_MIN)
    _attr_native_step = 1.0
    _attr_native_unit_of_measurement = UnitOfTime.MINUTES

    def __init__(self, coordinator: EPSDataUpdateCoordinator) -> None:
        """Initialize the alarm polling interval entity."""
        super().__init__(coordinator, "polling_interval")

    @property
    def native_value(self) -> float:
        """Return the active alarm polling interval in minutes."""
        return float(self.coordinator.polling_interval_minutes)

    async def async_set_native_value(self, value: float) -> None:
        """Update the coordinator alarm polling interval."""
        await self.coordinator.async_set_polling_interval(value)


class EPSEquipmentPollingIntervalNumber(EPSHubEntity, NumberEntity):
    """Configurable equipment polling interval in minutes (minimum 15 minutes)."""

    _attr_translation_key = "equipment_polling_interval"
    _attr_icon = "mdi:timer-refresh-outline"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_mode = NumberMode.BOX
    _attr_native_min_value = float(MIN_EQUIPMENT_POLLING_INTERVAL_MIN)
    _attr_native_max_value = float(MAX_EQUIPMENT_POLLING_INTERVAL_MIN)
    _attr_native_step = 1.0
    _attr_native_unit_of_measurement = UnitOfTime.MINUTES

    def __init__(self, coordinator: EPSDataUpdateCoordinator) -> None:
        """Initialize the equipment polling interval entity."""
        super().__init__(coordinator, "equipment_polling_interval")

    @property
    def native_value(self) -> float:
        """Return the active equipment polling interval in minutes."""
        return float(self.coordinator.equipment_polling_interval_minutes)

    async def async_set_native_value(self, value: float) -> None:
        """Update the coordinator equipment polling interval."""
        await self.coordinator.async_set_equipment_polling_interval(value)
