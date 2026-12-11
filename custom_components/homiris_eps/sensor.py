"""Sensor platform for the EPS / Homiris hub and discovered equipments."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory, UnitOfTemperature
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    DEVICE_TYPE_ICONS,
    DOMAIN,
    SYNC_NOTICE_DETAIL,
)
from .coordinator import EPSDataUpdateCoordinator
from .entity import EPSEquipmentEntity, EPSHubEntity
from .models import EPSData, EPSEquipment


@dataclass(frozen=True, kw_only=True)
class EPSHubSensorDescription(SensorEntityDescription):
    """Description of a sensor attached to the main EPS hub."""

    value_fn: Callable[[EPSData], Any]
    attrs_fn: Callable[[EPSData], dict[str, Any]] | None = None


HUB_SENSORS: tuple[EPSHubSensorDescription, ...] = (
    EPSHubSensorDescription(
        key="security_procedure",
        translation_key="security_procedure",
        icon="mdi:shield-account",
        value_fn=lambda data: data.security_procedure,
    ),
    EPSHubSensorDescription(
        key="fire_monitoring",
        translation_key="fire_monitoring",
        icon="mdi:fire-alert",
        value_fn=lambda data: data.fire_status,
    ),
    EPSHubSensorDescription(
        key="temperature_monitoring",
        translation_key="temperature_monitoring",
        icon="mdi:thermometer-check",
        value_fn=lambda data: data.temperature_status,
    ),
    EPSHubSensorDescription(
        key="fog_machine",
        translation_key="fog_machine",
        icon="mdi:weather-fog",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: data.fog_machine_status,
    ),
    EPSHubSensorDescription(
        key="active_temperature_sensors",
        translation_key="active_temperature_sensors",
        icon="mdi:thermometer-lines",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: data.temperature_active_devices,
        attrs_fn=lambda data: {
            "total_temperature_devices": data.temperature_total_devices,
        },
    ),
    EPSHubSensorDescription(
        key="active_keypad_codes",
        translation_key="active_keypad_codes",
        icon="mdi:dialpad",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: data.site.active_keypad_codes,
        attrs_fn=lambda data: {
            "keypad_reference": data.site.keypad_reference,
        },
    ),
    EPSHubSensorDescription(
        key="system_last_update",
        translation_key="system_last_update",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: data.system_last_update,
    ),
    EPSHubSensorDescription(
        key="last_alarm_sync",
        translation_key="last_alarm_sync",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: data.last_alarm_sync,
    ),
    EPSHubSensorDescription(
        key="last_equipment_sync",
        translation_key="last_equipment_sync",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: data.last_equipment_sync,
    ),
    EPSHubSensorDescription(
        key="sync_notice",
        translation_key="sync_notice",
        icon="mdi:information-outline",
        device_class=SensorDeviceClass.ENUM,
        options=["cloud_polling_notice"],
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda _data: "cloud_polling_notice",
        attrs_fn=lambda _data: {"details": SYNC_NOTICE_DETAIL},
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up EPS hub and per-equipment sensors."""
    coordinator: EPSDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]

    entities: list[SensorEntity] = [
        EPSHubSensor(coordinator, description) for description in HUB_SENSORS
    ]

    known_device_ids: set[str] = set()

    def _build_equipment_sensors(equipment: EPSEquipment) -> list[SensorEntity]:
        eq_entities: list[SensorEntity] = [
            EPSEquipmentTypeSensor(coordinator, equipment)
        ]
        if equipment.temperature_enabled or equipment.temperature is not None:
            eq_entities.append(
                EPSEquipmentTemperatureSensor(coordinator, equipment)
            )
        if equipment.testable:
            eq_entities.append(
                EPSEquipmentLastTestSensor(coordinator, equipment)
            )
        return eq_entities

    if coordinator.data is not None:
        for dev_id, equipment in coordinator.data.equipments.items():
            known_device_ids.add(dev_id)
            entities.extend(_build_equipment_sensors(equipment))

    async_add_entities(entities)

    @callback
    def _async_discover_new_equipments() -> None:
        if coordinator.data is None:
            return
        new_entities: list[SensorEntity] = []
        for dev_id, equipment in coordinator.data.equipments.items():
            if dev_id not in known_device_ids:
                known_device_ids.add(dev_id)
                new_entities.extend(_build_equipment_sensors(equipment))
        if new_entities:
            async_add_entities(new_entities)

    entry.async_on_unload(
        coordinator.async_add_listener(_async_discover_new_equipments)
    )


class EPSHubSensor(EPSHubEntity, SensorEntity):
    """Sensor exposing a hub-level EPS value."""

    entity_description: EPSHubSensorDescription

    def __init__(
        self,
        coordinator: EPSDataUpdateCoordinator,
        description: EPSHubSensorDescription,
    ) -> None:
        """Initialize the hub sensor."""
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> Any:
        """Return the current hub sensor value."""
        if self.coordinator.data is None:
            return None
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return optional extra state attributes."""
        if (
            self.coordinator.data is None
            or self.entity_description.attrs_fn is None
        ):
            return None
        return self.entity_description.attrs_fn(self.coordinator.data)


class EPSEquipmentTypeSensor(EPSEquipmentEntity, SensorEntity):
    """Diagnostic sensor exposing the type and metadata of an equipment."""

    _attr_translation_key = "device_type"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(
        self,
        coordinator: EPSDataUpdateCoordinator,
        equipment: EPSEquipment,
    ) -> None:
        """Initialize the device type sensor."""
        super().__init__(coordinator, equipment, "device_type")
        self._attr_icon = DEVICE_TYPE_ICONS.get(
            equipment.device_type, "mdi:devices"
        )

    @property
    def native_value(self) -> str | None:
        """Return the human-readable equipment type."""
        eq = self.equipment
        return eq.type_label if eq is not None else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return raw equipment metadata and freshness disclaimer."""
        eq = self.equipment
        if eq is None:
            return None
        return {
            "raw_type": eq.device_type,
            "model": eq.model,
            "channel": eq.channel,
            "zone": eq.zone,
            "temperature_enabled": eq.temperature_enabled,
            "note": SYNC_NOTICE_DETAIL,
        }


class EPSEquipmentTemperatureSensor(EPSEquipmentEntity, SensorEntity):
    """Temperature sensor exposed by a temperature-capable EPS equipment."""

    _attr_translation_key = "temperature"
    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS

    def __init__(
        self,
        coordinator: EPSDataUpdateCoordinator,
        equipment: EPSEquipment,
    ) -> None:
        """Initialize the temperature sensor."""
        super().__init__(coordinator, equipment, "temperature")

    @property
    def native_value(self) -> float | None:
        """Return the latest reported temperature in Celsius."""
        eq = self.equipment
        return eq.temperature if eq is not None else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return reading timestamp, threshold rules, and freshness notice."""
        eq = self.equipment
        if eq is None:
            return None
        return {
            "last_reading": (
                eq.temperature_date.isoformat()
                if eq.temperature_date is not None
                else None
            ),
            "low_rule": eq.temperature_low_rule,
            "high_rule": eq.temperature_high_rule,
            "note": SYNC_NOTICE_DETAIL,
        }


class EPSEquipmentLastTestSensor(EPSEquipmentEntity, SensorEntity):
    """Timestamp of the last diagnostic test for a testable EPS equipment."""

    _attr_translation_key = "last_test"
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(
        self,
        coordinator: EPSDataUpdateCoordinator,
        equipment: EPSEquipment,
    ) -> None:
        """Initialize the last test timestamp sensor."""
        super().__init__(coordinator, equipment, "last_test")

    @property
    def native_value(self) -> Any:
        """Return the timestamp of the last test."""
        eq = self.equipment
        return eq.last_test if eq is not None else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return whether the last test succeeded."""
        eq = self.equipment
        if eq is None:
            return None
        return {
            "test_successful": eq.test_successful,
            "lifetime_check_passed": eq.lifetime_check_passed,
        }
