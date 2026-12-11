"""Data models for the EPS / Homiris integration."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from homeassistant.components.alarm_control_panel import AlarmControlPanelState

from .const import DEVICE_TYPE_LABELS, EPS_TO_HASS


def ms_to_datetime(value: Any) -> datetime | None:
    """Convert an epoch timestamp in milliseconds to a UTC datetime."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)) and value > 0:
        return datetime.fromtimestamp(value / 1000, tz=timezone.utc)
    return None


@dataclass
class EPSSiteInfo:
    """Metadata describing the protected site / hub."""

    site_id: str
    title: str
    procedure: str | None = None
    hardware_range: str | None = None
    keypad_reference: str | None = None
    active_keypad_codes: int | None = None
    connection_type: str | None = None


@dataclass
class EPSEquipment:
    """Unified representation of a single physical EPS / Homiris device."""

    device_id: str
    zone: str
    device_type: str
    model: str | None = None
    channel: int | None = None
    testable: bool = False
    low_battery: bool | None = None
    technical_failure: bool | None = None
    lifetime_check_passed: bool | None = None
    last_test_overdue: bool | None = None
    last_test: datetime | None = None
    test_successful: bool | None = None
    has_temperature: bool = False
    temperature_enabled: bool = False
    temperature: float | None = None
    temperature_date: datetime | None = None
    temperature_low_rule: dict[str, Any] | None = None
    temperature_high_rule: dict[str, Any] | None = None
    smoke_detected: bool | None = None
    contact_open: bool | None = None
    motion_detected: bool | None = None

    @property
    def type_label(self) -> str:
        """Return a human-readable English label for the device type."""
        return DEVICE_TYPE_LABELS.get(
            self.device_type,
            self.device_type.replace("_", " ").title(),
        )

    @property
    def device_name(self) -> str:
        """Return a clear, unique-looking display name for the HA device."""
        return f"{self.zone} ({self.type_label})"


@dataclass
class EPSData:
    """Snapshot of all data managed by the EPS coordinator."""

    site: EPSSiteInfo
    alarm_state: AlarmControlPanelState | None = None
    raw_security_mode: str | None = None
    security_procedure: str | None = None
    system_last_update: datetime | None = None
    security_technical_issue: str | None = None
    fire_status: str | None = None
    fire_technical_issue: str | None = None
    temperature_status: str | None = None
    temperature_technical_issue: str | None = None
    temperature_active_devices: int | None = None
    temperature_total_devices: int | None = None
    water_status: str | None = None
    carbon_status: str | None = None
    fog_machine_status: str | None = None
    last_security_alert: Any = None
    last_fire_alert: Any = None
    defective_devices: list[Any] = field(default_factory=list)
    equipments: dict[str, EPSEquipment] = field(default_factory=dict)
    last_alarm_sync: datetime | None = None
    last_equipment_sync: datetime | None = None


def parse_site_info(connect_payload: dict[str, Any]) -> EPSSiteInfo:
    """Extract site and hardware metadata from a /connect response."""
    sites = connect_payload.get("sites") or []
    site = sites[0] if sites else {}
    params = {
        param.get("code"): param.get("value")
        for param in (connect_payload.get("parameters") or [])
        if isinstance(param, dict) and param.get("code")
    }

    active_codes_raw = params.get("NB_CODES_CLAVIER_ACTIFS")
    try:
        active_codes = int(active_codes_raw) if active_codes_raw is not None else None
    except (TypeError, ValueError):
        active_codes = None

    return EPSSiteInfo(
        site_id=str(site.get("idSite", "")),
        title=str(site.get("title") or "EPS Alarm"),
        procedure=site.get("procedure"),
        hardware_range=params.get("GAMME_MATERIEL"),
        keypad_reference=params.get("REFERENCE_CLAVIER_LIST"),
        active_keypad_codes=active_codes,
        connection_type=params.get("TYPE_CONNEXION"),
    )


def _extract_alert_device_ids(items: Any) -> set[str]:
    """Extract device IDs referenced in defectiveDevices or alert payloads."""
    ids: set[str] = set()
    if isinstance(items, dict):
        if items.get("id") is not None:
            ids.add(str(items["id"]))
        if items.get("idDevice") is not None:
            ids.add(str(items["idDevice"]))
    elif isinstance(items, list):
        for item in items:
            ids.update(_extract_alert_device_ids(item))
    return ids


def build_eps_data(
    site: EPSSiteInfo,
    homepage: dict[str, Any],
    equipment_list: list[dict[str, Any]] | None,
    temperature_devices: list[dict[str, Any]] | None,
    temperature_followup: dict[str, Any] | None,
    previous_equipments: dict[str, EPSEquipment] | None,
    last_alarm_sync: datetime | None,
    last_equipment_sync: datetime | None,
) -> EPSData:
    """Merge homepage, equipment list, and temperature payloads into EPSData."""
    security = homepage.get("security") or {}
    fire = homepage.get("fire") or {}
    temperature = homepage.get("temperature") or {}
    water = homepage.get("water") or {}
    carbon = homepage.get("carbon") or {}
    fog = homepage.get("fogMachine") or {}
    system_last_state = homepage.get("systemLastState") or {}

    raw_mode = system_last_state.get("securityMode")
    alarm_state = EPS_TO_HASS.get(raw_mode) if isinstance(raw_mode, str) else None

    defective_devices: list[Any] = []
    for section in (security, fire, temperature, water, carbon, fog):
        section_defective = section.get("defectiveDevices")
        if isinstance(section_defective, list):
            defective_devices.extend(section_defective)

    equipments: dict[str, EPSEquipment] = {}
    if equipment_list is None and previous_equipments:
        # Reuse cached equipment catalog when only the alarm homepage was polled.
        for dev_id, prev in previous_equipments.items():
            equipments[dev_id] = EPSEquipment(**prev.__dict__)
    else:
        for item in equipment_list or []:
            if not isinstance(item, dict) or item.get("id") is None:
                continue
            dev_id = str(item["id"])
            status = item.get("deviceStatus") or {}
            equipments[dev_id] = EPSEquipment(
                device_id=dev_id,
                zone=str(item.get("zone") or f"Device {dev_id}"),
                device_type=str(item.get("deviceType") or "UNKNOWN"),
                model=item.get("label"),
                channel=item.get("canal"),
                testable=bool(item.get("testable", False)),
                low_battery=status.get("lowBattery"),
                technical_failure=status.get("technicalFailure"),
                lifetime_check_passed=status.get("lifetimeCheckPassed"),
                last_test_overdue=status.get("lastTestOverdue"),
                last_test=ms_to_datetime(item.get("lastTest")),
                test_successful=item.get("testSuccessful"),
            )

        for item in temperature_devices or []:
            if not isinstance(item, dict) or item.get("id") is None:
                continue
            dev_id = str(item["id"])
            temp_enabled = item.get("status") == "ACTIVATED"
            if dev_id in equipments:
                equipments[dev_id].has_temperature = True
                equipments[dev_id].temperature_enabled = temp_enabled
            else:
                equipments[dev_id] = EPSEquipment(
                    device_id=dev_id,
                    zone=str(item.get("label") or f"Device {dev_id}"),
                    device_type=str(item.get("type") or "UNKNOWN"),
                    has_temperature=True,
                    temperature_enabled=temp_enabled,
                )

        statements = (temperature_followup or {}).get("statements") or []
        for stmt in statements:
            if not isinstance(stmt, dict) or stmt.get("id") is None:
                continue
            dev_id = str(stmt["id"])
            temp_val = stmt.get("temperature")
            temp_float = float(temp_val) if isinstance(temp_val, (int, float)) else None
            if dev_id not in equipments:
                equipments[dev_id] = EPSEquipment(
                    device_id=dev_id,
                    zone=str(stmt.get("label") or f"Device {dev_id}"),
                    device_type="TEMPERATURE",
                    has_temperature=True,
                    temperature_enabled=True,
                )
            equipments[dev_id].has_temperature = True
            equipments[dev_id].temperature_enabled = True
            equipments[dev_id].temperature = temp_float
            equipments[dev_id].temperature_date = ms_to_datetime(stmt.get("date"))
            equipments[dev_id].temperature_low_rule = stmt.get("lowRule")
            equipments[dev_id].temperature_high_rule = stmt.get("highRule")

    # Always refresh smoke detector states from the latest homepage payload.
    for detector in fire.get("smokeDetectors") or []:
        if not isinstance(detector, dict) or detector.get("id") is None:
            continue
        dev_id = str(detector["id"])
        if dev_id not in equipments:
            equipments[dev_id] = EPSEquipment(
                device_id=dev_id,
                zone=str(detector.get("label") or f"Device {dev_id}"),
                device_type=str(detector.get("type") or "SMOKE"),
            )
        equipments[dev_id].smoke_detected = detector.get("status") is not None

    # Check if any active security alert explicitly targets an opening or motion sensor.
    security_alert_ids = _extract_alert_device_ids(security.get("lastAlert"))
    for eq in equipments.values():
        if eq.device_type == "OPENING":
            eq.contact_open = True if eq.device_id in security_alert_ids else None
        elif eq.device_type in ("MOTION", "INFRA_ROUGE_PHOTO"):
            eq.motion_detected = True if eq.device_id in security_alert_ids else None

    return EPSData(
        site=site,
        alarm_state=alarm_state,
        raw_security_mode=raw_mode,
        security_procedure=system_last_state.get("securityProcedure"),
        system_last_update=ms_to_datetime(system_last_state.get("lastUpdate")),
        security_technical_issue=security.get("technicalIssue"),
        fire_status=fire.get("fireStatus"),
        fire_technical_issue=fire.get("technicalIssue"),
        temperature_status=temperature.get("tempStatus"),
        temperature_technical_issue=temperature.get("technicalIssue"),
        temperature_active_devices=temperature.get("nbActiveDevices"),
        temperature_total_devices=temperature.get("nbDevices"),
        water_status=water.get("waterStatus"),
        carbon_status=carbon.get("carbonStatus"),
        fog_machine_status=fog.get("status"),
        last_security_alert=security.get("lastAlert"),
        last_fire_alert=fire.get("lastAlert"),
        defective_devices=defective_devices,
        equipments=equipments,
        last_alarm_sync=last_alarm_sync,
        last_equipment_sync=last_equipment_sync,
    )
