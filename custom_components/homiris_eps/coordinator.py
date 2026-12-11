"""DataUpdateCoordinator for the EPS / Homiris integration."""

from __future__ import annotations

from datetime import datetime, timedelta
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import EPSApiClient, EPSAuthError, EPSConnectionError, EPSError
from .const import (
    CONF_EQUIPMENT_POLLING_INTERVAL,
    CONF_POLLING_INTERVAL,
    DEFAULT_EQUIPMENT_POLLING_INTERVAL_MIN,
    DEFAULT_POLLING_INTERVAL_MIN,
    DOMAIN,
    MANUFACTURER,
    MAX_EQUIPMENT_POLLING_INTERVAL_MIN,
    MAX_POLLING_INTERVAL_MIN,
    MIN_EQUIPMENT_POLLING_INTERVAL_MIN,
    MIN_POLLING_INTERVAL_MIN,
)
from .models import EPSData, EPSEquipment, EPSSiteInfo, build_eps_data

_LOGGER = logging.getLogger(__name__)


def clamp_polling_interval(minutes: int | float) -> int:
    """Clamp the alarm polling interval in minutes to the supported safe range."""
    return max(
        MIN_POLLING_INTERVAL_MIN,
        min(MAX_POLLING_INTERVAL_MIN, int(round(minutes))),
    )


def clamp_equipment_polling_interval(minutes: int | float) -> int:
    """Clamp the equipment polling interval in minutes to the supported safe range."""
    return max(
        MIN_EQUIPMENT_POLLING_INTERVAL_MIN,
        min(MAX_EQUIPMENT_POLLING_INTERVAL_MIN, int(round(minutes))),
    )


class EPSDataUpdateCoordinator(DataUpdateCoordinator[EPSData]):
    """Manage fetching alarm status and equipment data from EPS / Homiris."""

    config_entry: ConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: ConfigEntry,
        api: EPSApiClient,
        site: EPSSiteInfo,
    ) -> None:
        """Initialize the EPS coordinator."""
        self.api = api
        self.site = site
        self._last_alarm_sync: datetime | None = None
        self._last_equipment_sync: datetime | None = None

        configured_minutes = config_entry.options.get(
            CONF_POLLING_INTERVAL, DEFAULT_POLLING_INTERVAL_MIN
        )
        self._polling_interval_minutes = clamp_polling_interval(configured_minutes)

        configured_equipment_minutes = config_entry.options.get(
            CONF_EQUIPMENT_POLLING_INTERVAL,
            DEFAULT_EQUIPMENT_POLLING_INTERVAL_MIN,
        )
        self._equipment_polling_interval_minutes = clamp_equipment_polling_interval(
            configured_equipment_minutes
        )

        super().__init__(
            hass,
            _LOGGER,
            config_entry=config_entry,
            name=f"{DOMAIN}_{site.site_id}",
            update_interval=timedelta(minutes=self._polling_interval_minutes),
        )

    @property
    def polling_interval_minutes(self) -> int:
        """Return the current alarm polling interval in minutes."""
        return self._polling_interval_minutes

    @property
    def equipment_polling_interval_minutes(self) -> int:
        """Return the current equipment polling interval in minutes."""
        return self._equipment_polling_interval_minutes

    async def async_set_polling_interval(self, minutes: int | float) -> None:
        """Update the alarm polling interval (minimum 2 minutes) and persist it."""
        clamped = clamp_polling_interval(minutes)
        self._polling_interval_minutes = clamped
        self.update_interval = timedelta(minutes=clamped)

        new_options = {
            **self.config_entry.options,
            CONF_POLLING_INTERVAL: clamped,
        }
        self.hass.config_entries.async_update_entry(
            self.config_entry, options=new_options
        )
        self.async_update_listeners()
        _LOGGER.info("Updated EPS alarm polling interval to %s minutes", clamped)

    async def async_set_equipment_polling_interval(
        self, minutes: int | float
    ) -> None:
        """Update the equipment polling interval (minimum 15 minutes) and persist it."""
        clamped = clamp_equipment_polling_interval(minutes)
        self._equipment_polling_interval_minutes = clamped

        new_options = {
            **self.config_entry.options,
            CONF_EQUIPMENT_POLLING_INTERVAL: clamped,
        }
        self.hass.config_entries.async_update_entry(
            self.config_entry, options=new_options
        )
        self.async_update_listeners()
        _LOGGER.info(
            "Updated EPS equipment polling interval to %s minutes", clamped
        )

    @property
    def hub_device_info(self) -> DeviceInfo:
        """Return DeviceInfo for the main EPS / Homiris hub."""
        model_parts = [
            part
            for part in (self.site.hardware_range, self.site.connection_type)
            if part
        ]
        return DeviceInfo(
            identifiers={(DOMAIN, self.site.site_id)},
            manufacturer=MANUFACTURER,
            model=" / ".join(model_parts) if model_parts else "Alarm Hub",
            name=self.site.title,
        )

    def equipment_device_info(self, equipment: EPSEquipment) -> DeviceInfo:
        """Return DeviceInfo for a child equipment attached to the hub."""
        return DeviceInfo(
            identifiers={(DOMAIN, f"{self.site.site_id}_eq_{equipment.device_id}")},
            via_device=(DOMAIN, self.site.site_id),
            manufacturer=MANUFACTURER,
            model=equipment.model or equipment.type_label,
            name=equipment.device_name,
            suggested_area=equipment.zone,
        )

    def _should_sync_equipment(self, now: datetime) -> bool:
        if self._last_equipment_sync is None:
            return True
        interval = timedelta(minutes=self._equipment_polling_interval_minutes)
        return (now - self._last_equipment_sync) >= interval

    async def _async_update_data(self) -> EPSData:
        """Fetch alarm state (always) and equipment details (on equipment cadence)."""
        now = dt_util.utcnow()

        try:
            homepage = await self.api.async_get_homepage()
        except EPSAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except EPSConnectionError as err:
            raise UpdateFailed(str(err)) from err
        except EPSError as err:
            raise UpdateFailed(str(err)) from err

        self._last_alarm_sync = now

        equipment_list: list[dict] | None = None
        temperature_devices: list[dict] | None = None
        temperature_followup: dict | None = None

        if self._should_sync_equipment(now):
            try:
                equipment_list = await self.api.async_get_equipment_list()
                temperature_devices = await self.api.async_get_temperature_devices()
                temperature_followup = await self.api.async_get_temperature_followup()
                self._last_equipment_sync = dt_util.utcnow()
            except EPSAuthError as err:
                raise ConfigEntryAuthFailed(str(err)) from err
            except EPSError as err:
                if self.data is None:
                    raise UpdateFailed(
                        f"Initial equipment discovery failed: {err}"
                    ) from err
                _LOGGER.warning(
                    "Equipment refresh failed; keeping cached equipment data: %s",
                    err,
                )

        if self.api.site_info is not None:
            self.site = self.api.site_info

        previous_equipments = self.data.equipments if self.data else None
        return build_eps_data(
            site=self.site,
            homepage=homepage,
            equipment_list=equipment_list,
            temperature_devices=temperature_devices,
            temperature_followup=temperature_followup,
            previous_equipments=previous_equipments,
            last_alarm_sync=self._last_alarm_sync,
            last_equipment_sync=self._last_equipment_sync,
        )
