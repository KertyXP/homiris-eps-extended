"""Constants for the EPS / Homiris integration."""

from __future__ import annotations

from homeassistant.components.alarm_control_panel import AlarmControlPanelState

DOMAIN = "homiris_eps"
MANUFACTURER = "EPS / Homiris"

API_BASE_URL = "https://y41hsspp-mobile.eps-api.com/"
API_PREFIX = "smartphone/production/1.0.0/"
APP_VERSION = "4.35.3"
DEFAULT_ORIGIN_SESSION = "HOMIRIS"

# Public application token used by the official Homiris mobile app.
DEFAULT_TOKEN = (
    "NHhSOG1LZFk5OFBRalpkNU1NUzJRNWZYWl9RYTpEajkwbF9IOGs3WGJvZ1pTbzl3MUxTemxOZ01h"
)

CONF_POLLING_INTERVAL = "polling_interval"
CONF_EQUIPMENT_POLLING_INTERVAL = "equipment_polling_interval"

DEFAULT_POLLING_INTERVAL_MIN = 10
MIN_POLLING_INTERVAL_MIN = 2
MAX_POLLING_INTERVAL_MIN = 60

# Equipment list & temperature probes change infrequently (Homiris samples
# temperatures roughly every 2 hours), so they are synced on a slower cadence.
DEFAULT_EQUIPMENT_POLLING_INTERVAL_MIN = 60
MIN_EQUIPMENT_POLLING_INTERVAL_MIN = 15
MAX_EQUIPMENT_POLLING_INTERVAL_MIN = 1440

EPS_TO_HASS: dict[str, AlarmControlPanelState] = {
    "TOTAL": AlarmControlPanelState.ARMED_AWAY,
    "PARTIAL": AlarmControlPanelState.ARMED_NIGHT,
    "OFF": AlarmControlPanelState.DISARMED,
    "TRIGGERED": AlarmControlPanelState.TRIGGERED,
}

DEVICE_TYPE_LABELS: dict[str, str] = {
    "SMOKE": "Smoke detector",
    "OPENING": "Opening sensor",
    "MOTION": "Motion sensor",
    "INFRA_ROUGE_PHOTO": "IR photo motion sensor",
    "SIREN": "Siren",
    "KEYBOARD": "Keypad",
    "CARBON": "Carbon monoxide detector",
    "WATER": "Water sensor",
    "FOG": "Fog generator",
}

DEVICE_TYPE_ICONS: dict[str, str] = {
    "SMOKE": "mdi:smoke-detector",
    "OPENING": "mdi:door-closed",
    "MOTION": "mdi:motion-sensor",
    "INFRA_ROUGE_PHOTO": "mdi:motion-sensor",
    "SIREN": "mdi:bullhorn",
    "KEYBOARD": "mdi:dialpad",
    "CARBON": "mdi:molecule-co",
    "WATER": "mdi:water-alert",
    "FOG": "mdi:weather-fog",
}

SYNC_NOTICE_SHORT = (
    "Cloud polling only; equipment states may not be up to date, "
    "especially when disarmed."
)
SYNC_NOTICE_DETAIL = (
    "EPS / Homiris does not expose a local or real-time push API for individual "
    "sensors. Equipment states (such as opening contacts, motion, and "
    "temperatures) may be delayed or unavailable, especially when the alarm "
    "system is disarmed."
)
