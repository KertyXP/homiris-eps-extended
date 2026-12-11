"""Read-only alarm control panel platform for the EPS / Homiris integration."""

from __future__ import annotations

from typing import Any

from homeassistant.components.alarm_control_panel import (
    AlarmControlPanelEntity,
    AlarmControlPanelEntityFeature,
    AlarmControlPanelState,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, SYNC_NOTICE_DETAIL
from .coordinator import EPSDataUpdateCoordinator
from .entity import EPSHubEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the read-only EPS alarm control panel for a config entry."""
    coordinator: EPSDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([EPSAlarmPanel(coordinator)])


class EPSAlarmPanel(EPSHubEntity, AlarmControlPanelEntity):
    """Read-only representation of the EPS / Homiris alarm control panel."""

    _attr_translation_key = "alarm_status"
    _attr_supported_features = AlarmControlPanelEntityFeature(0)
    _attr_code_arm_required = False

    def __init__(self, coordinator: EPSDataUpdateCoordinator) -> None:
        """Initialize the read-only alarm panel entity."""
        super().__init__(coordinator, "alarm_status")

    @property
    def alarm_state(self) -> AlarmControlPanelState | None:
        """Return the current alarm state."""
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.alarm_state

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return additional alarm metadata."""
        data = self.coordinator.data
        if data is None:
            return {"note": SYNC_NOTICE_DETAIL}
        return {
            "raw_security_mode": data.raw_security_mode,
            "security_procedure": data.security_procedure,
            "system_last_update": (
                data.system_last_update.isoformat()
                if data.system_last_update is not None
                else None
            ),
            "note": SYNC_NOTICE_DETAIL,
        }
