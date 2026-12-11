# EPS / Homiris Home Assistant Integration

Read-only Home Assistant custom integration for alarm systems based on [EPS](https://www.eps.fr/) (distributed under brands such as **Homiris**).

> **Important notice:** EPS / Homiris does not expose a local API or real-time push stream for individual sensors. This integration relies on cloud polling, so equipment states (opening contacts, motion detectors, temperatures) may not always be up to date—especially when the alarm is disarmed.

## Features

### Main Hub Device
- **Alarm status** (`alarm_control_panel`, read-only): `Disarmed`, `Armed away`, `Armed night`, or `Triggered`.
- **Polling interval** (`number`, config): Adjustable alarm sync interval in minutes (**minimum 2 minutes**, default 10 minutes, max 60 minutes).
- **Equipment polling interval** (`number`, config): Adjustable equipment & temperature sync interval in minutes (**minimum 15 minutes**, default 60 minutes, max 1440 minutes).
- **Security procedure**, **Fire monitoring**, **Temperature monitoring**, **Fog machine** sensors.
- **Technical issue** (`binary_sensor`, diagnostic): Flags any technical issue or defective device reported by the hub.
- **Active temperature sensors** & **Active keypad codes** diagnostic sensors.
- **System last update**, **Last alarm sync**, and **Last equipment sync** timestamps.
- **Sync notice** diagnostic sensor displaying the cloud-polling freshness notice directly on the hub device page.

### Discovered Equipment Devices
Every discovered equipment is created as its own Home Assistant **Device** linked to the main hub (`via_device`), with suggested room/area mapping:
- **Device type** (`sensor`, diagnostic): Opening sensor, Motion sensor, IR photo motion sensor, Smoke detector, Siren, etc.
- **Logical sensor entities** based on device type and capabilities:
  - **Contact** (`binary_sensor`, `opening`) for `OPENING` devices
  - **Motion** (`binary_sensor`, `motion`) for `MOTION` / `INFRA_ROUGE_PHOTO` devices
  - **Smoke** (`binary_sensor`, `smoke`) for `SMOKE` detectors
  - **Temperature** (`sensor`, °C) for equipments with temperature monitoring enabled
- **Health diagnostics** for testable devices: **Low battery**, **Technical failure**, **Test overdue**, and **Last test** timestamp.

## Polling & Rate Limiting

Homiris monitors excessive API traffic and may contact subscribers who poll too aggressively:
- Alarm status (`homepage`) is polled at your configured **Polling interval** (default **10 minutes**, minimum **2 minutes**).
- Equipment health and temperature readings are polled at your configured **Equipment polling interval** (default **60 minutes**, minimum **15 minutes**; Homiris itself samples temperatures roughly every 2 hours).
