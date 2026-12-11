"""EPS / Homiris Home Assistant integration."""

from __future__ import annotations

import asyncio

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_PASSWORD, CONF_TOKEN, CONF_USERNAME, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import EPSApiClient, EPSAuthError, EPSConnectionError
from .const import DEFAULT_TOKEN, DOMAIN
from .coordinator import EPSDataUpdateCoordinator

PLATFORMS: list[Platform] = [
    Platform.ALARM_CONTROL_PANEL,
    Platform.NUMBER,
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up EPS / Homiris from a config entry."""
    token: str = entry.data.get(CONF_TOKEN) or DEFAULT_TOKEN
    username: str = entry.data[CONF_USERNAME]
    password: str = entry.data[CONF_PASSWORD]

    session = async_get_clientsession(hass)
    api = EPSApiClient(
        session=session,
        username=username,
        password=password,
        token=token,
    )

    try:
        async with asyncio.timeout(20):
            site = await api.async_connect()
    except EPSAuthError as err:
        raise ConfigEntryAuthFailed(str(err)) from err
    except (TimeoutError, EPSConnectionError) as err:
        raise ConfigEntryNotReady(str(err)) from err

    coordinator = EPSDataUpdateCoordinator(hass, entry, api, site)
    await coordinator.async_config_entry_first_refresh()

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload an EPS / Homiris config entry."""
    if unload_ok := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        hass.data[DOMAIN].pop(entry.entry_id, None)
    return unload_ok
