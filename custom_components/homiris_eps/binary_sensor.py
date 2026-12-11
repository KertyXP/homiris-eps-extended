"""Binary sensor platform for the EPS / Homiris hub and equipments."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, SYNC_NOTICE_DETAIL
from .coordinator import EPSDataUpdateCoordinator
from .entity import EPSEquipmentEntity, EPSHubEntity
from .models import EPSEquipment


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up EPS hub and per-equipment binary sensors."""
    coordinator: EPSDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]

    entities: list[BinarySensorEntity] = [EPSHubTechnicalIssueSensor(coordinator)]
    known_device_ids: set[str] = set()

    def _build_equipment_binary_sensors(
        equipment: EPSEquipment,
    ) -> list[BinarySensorEntity]:
        eq_entities: list[BinarySensorEntity] = []
        if equipment.device_type == "OPENING":
            eq_entities.append(EPSOpeningContactSensor(coordinator, equipment))
        elif equipment.device_type in ("MOTION", "INFRA_ROUGE_PHOTO"):
            eq_entities.append(EPSMotionSensor(coordinator, equipment))
        elif equipment.device_type == "SMOKE":
            eq_entities.append(EPSSmokeSensor(coordinator, equipment))

        if equipment.testable:
            eq_entities.extend(
                [
                    EPSLowBatterySensor(coordinator, equipment),
                    EPSTechnicalFailureSensor(coordinator, equipment),
                    EPSTestOverdueSensor(coordinator, equipment),
                ]
            )
        return eq_entities

    if coordinator.data is not None:
        for dev_id, equipment in coordinator.data.equipments.items():
            known_device_ids.add(dev_id)
            entities.extend(_build_equipment_binary_sensors(equipment))

    async_add_entities(entities)

    @callback
    def _async_discover_new_equipments() -> None:
        if coordinator.data is None:
            return
        new_entities: list[BinarySensorEntity] = []
        for dev_id, equipment in coordinator.data.equipments.items():
            if dev_id not in known_device_ids:
                known_device_ids.add(dev_id)
                new_entities.extend(_build_equipment_binary_sensors(equipment))
        if new_entities:
            async_add_entities(new_entities)

    entry.async_on_unload(
        coordinator.async_add_listener(_async_discover_new_equipments)
    )


class EPSHubTechnicalIssueSensor(EPSHubEntity, BinarySensorEntity):
    """Diagnostic binary sensor indicating any technical issue on the hub."""

    _attr_translation_key = "technical_issue"
    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: EPSDataUpdateCoordinator) -> None:
        """Initialize the hub technical issue sensor."""
        super().__init__(coordinator, "technical_issue")

    @property
    def is_on(self) -> bool | None:
        """Return True when any subsystem reports a technical issue or defective device."""
        data = self.coordinator.data
        if data is None:
            return None
        issues = (
            data.security_technical_issue,
            data.fire_technical_issue,
            data.temperature_technical_issue,
        )
        has_issue = any(issue not in (None, "", "NONE") for issue in issues)
        return has_issue or bool(data.defective_devices)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return per-subsystem technical issue details."""
        data = self.coordinator.data
        if data is None:
            return None
        return {
            "security_issue": data.security_technical_issue,
            "fire_issue": data.fire_technical_issue,
            "temperature_issue": data.temperature_technical_issue,
            "defective_devices_count": len(data.defective_devices),
            "water_status": data.water_status,
            "carbon_status": data.carbon_status,
        }


class EPSOpeningContactSensor(EPSEquipmentEntity, BinarySensorEntity):
    """Opening/contact binary sensor for an OPENING equipment."""

    _attr_translation_key = "contact"
    _attr_device_class = BinarySensorDeviceClass.OPENING

    def __init__(
        self,
        coordinator: EPSDataUpdateCoordinator,
        equipment: EPSEquipment,
    ) -> None:
        """Initialize the opening contact sensor."""
        super().__init__(coordinator, equipment, "contact")

    @property
    def is_on(self) -> bool | None:
        """Return True if open, False if closed, or None when unreported by cloud API."""
        eq = self.equipment
        return eq.contact_open if eq is not None else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Explain cloud freshness limitation on opening contacts."""
        return {"note": SYNC_NOTICE_DETAIL}


class EPSMotionSensor(EPSEquipmentEntity, BinarySensorEntity):
    """Motion binary sensor for MOTION and INFRA_ROUGE_PHOTO equipments."""

    _attr_translation_key = "motion"
    _attr_device_class = BinarySensorDeviceClass.MOTION

    def __init__(
        self,
        coordinator: EPSDataUpdateCoordinator,
        equipment: EPSEquipment,
    ) -> None:
        """Initialize the motion sensor."""
        super().__init__(coordinator, equipment, "motion")

    @property
    def is_on(self) -> bool | None:
        """Return True if motion alert is reported, or None when unreported."""
        eq = self.equipment
        return eq.motion_detected if eq is not None else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Explain cloud freshness limitation on motion detectors."""
        return {"note": SYNC_NOTICE_DETAIL}


class EPSSmokeSensor(EPSEquipmentEntity, BinarySensorEntity):
    """Smoke binary sensor for a SMOKE equipment."""

    _attr_translation_key = "smoke"
    _attr_device_class = BinarySensorDeviceClass.SMOKE

    def __init__(
        self,
        coordinator: EPSDataUpdateCoordinator,
        equipment: EPSEquipment,
    ) -> None:
        """Initialize the smoke sensor."""
        super().__init__(coordinator, equipment, "smoke")

    @property
    def is_on(self) -> bool | None:
        """Return True if smoke is detected, False when clear."""
        eq = self.equipment
        return eq.smoke_detected if eq is not None else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Include cloud sync disclaimer."""
        return {"note": SYNC_NOTICE_DETAIL}


class EPSLowBatterySensor(EPSEquipmentEntity, BinarySensorEntity):
    """Low battery diagnostic sensor for a testable equipment."""

    _attr_translation_key = "low_battery"
    _attr_device_class = BinarySensorDeviceClass.BATTERY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(
        self,
        coordinator: EPSDataUpdateCoordinator,
        equipment: EPSEquipment,
    ) -> None:
        """Initialize the low battery sensor."""
        super().__init__(coordinator, equipment, "low_battery")

    @property
    def is_on(self) -> bool | None:
        """Return True if low battery is reported."""
        eq = self.equipment
        return eq.low_battery if eq is not None else None


class EPSTechnicalFailureSensor(EPSEquipmentEntity, BinarySensorEntity):
    """Technical failure diagnostic sensor for a testable equipment."""

    _attr_translation_key = "technical_failure"
    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(
        self,
        coordinator: EPSDataUpdateCoordinator,
        equipment: EPSEquipment,
    ) -> None:
        """Initialize the technical failure sensor."""
        super().__init__(coordinator, equipment, "technical_failure")

    @property
    def is_on(self) -> bool | None:
        """Return True if a technical failure is reported."""
        eq = self.equipment
        return eq.technical_failure if eq is not None else None


class EPSTestOverdueSensor(EPSEquipmentEntity, BinarySensorEntity):
    """Overdue diagnostic test sensor for a testable equipment."""

    _attr_translation_key = "test_overdue"
    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(
        self,
        coordinator: EPSDataUpdateCoordinator,
        equipment: EPSEquipment,
    ) -> None:
        """Initialize the test overdue sensor."""
        super().__init__(coordinator, equipment, "test_overdue")

    @property
    def is_on(self) -> bool | None:
        """Return True if the equipment test is overdue."""
        eq = self.equipment
        return eq.last_test_overdue if eq is not None else None
