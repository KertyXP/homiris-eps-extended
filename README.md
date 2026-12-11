# Homiris / EPS Extended for Home Assistant

Read-only Home Assistant custom integration for alarm systems based on [EPS](https://www.eps.fr/) (distributed under brands such as **Homiris**).

Forked from [`parvarm/epsHomeAssistant`](https://github.com/parvarm/epsHomeAssistant) and rebuilt with a native async `aiohttp` client to automatically discover your alarm hub, individual security devices, temperature probes, smoke detectors, and equipment health diagnostics.

> **Important notice:** EPS / Homiris does not expose a local LAN API or real-time push stream for individual sensors. This integration relies on cloud polling, so equipment states (opening contacts, motion detectors, temperatures) may not always be up to date—especially when the alarm is disarmed.

---

## Capabilities & Exposed Entities

### 1. Main Hub Device
Represents your protected site (e.g., *Maison*, hardware range `BIRDIE / IP`):

| Entity | Platform | Category | Description |
|---|---|---|---|
| **Alarm status** | `alarm_control_panel` | Primary (read-only) | Current alarm state: `Disarmed`, `Armed away`, `Armed night`, or `Triggered` (no arm/disarm controls). |
| **Polling interval** | `number` | Config | Alarm status sync interval in minutes (**min 2 min**, default 10 min, max 60 min). Persisted in config entry options. |
| **Equipment polling interval** | `number` | Config | Equipment health & temperature sync interval in minutes (**min 15 min**, default 60 min, max 1440 min). Persisted in config entry options. |
| **Security procedure** | `sensor` | Primary | Active monitoring procedure (`INFORMATION`, `INTERVENTION`, etc.). |
| **Fire monitoring** | `sensor` | Primary | Status of fire / smoke supervision (`ON`, etc.). |
| **Temperature monitoring** | `sensor` | Primary | Status of temperature supervision (`ON`, etc.). |
| **Technical issue** | `binary_sensor` (`problem`) | Diagnostic | Flags any hub-level technical issue or defective device reported across subsystems. |
| **Fog machine** | `sensor` | Diagnostic | Status of fog generator if applicable. |
| **Active temperature sensors** | `sensor` | Diagnostic | Count of active temperature probes (with total capable devices in attributes). |
| **Active keypad codes** | `sensor` | Diagnostic | Count of active keypad user codes (with keypad model reference in attributes). |
| **System last update** | `sensor` (`timestamp`) | Diagnostic | Last update timestamp reported by the EPS backend. |
| **Last alarm sync** | `sensor` (`timestamp`) | Diagnostic | Timestamp of the last successful alarm status sync. |
| **Last equipment sync** | `sensor` (`timestamp`) | Diagnostic | Timestamp of the last successful equipment & temperature sync. |
| **Sync notice** | `sensor` (`enum`) | Diagnostic | Built-in reminder directly on the hub page explaining cloud-polling freshness limitations. |

### 2. Automatic Equipment Discovery (Child Devices)
Every equipment reported by the EPS API is automatically created as its own Home Assistant **Device**, linked to the main hub (`via_device`), with model information and room/area suggestion (`suggested_area`):

| Entity | Platform | Applies To | Description |
|---|---|---|---|
| **Device type** | `sensor` (Diagnostic) | All equipments | Human-readable type (`Opening sensor`, `Motion sensor`, `IR photo motion sensor`, `Smoke detector`, `Siren`, etc.) + model, channel, and zone attributes. |
| **Contact** | `binary_sensor` (`opening`) | `OPENING` | Opening sensor entity *(remains `Unknown` unless an opening alert/state is reported by the cloud API)*. |
| **Motion** | `binary_sensor` (`motion`) | `MOTION`, `INFRA_ROUGE_PHOTO` | Motion sensor entity *(remains `Unknown` unless a motion alert/state is reported by the cloud API)*. |
| **Smoke** | `binary_sensor` (`smoke`) | `SMOKE` | Live smoke detection status from the fire supervision payload (`Clear` / `Detected`). |
| **Temperature** | `sensor` (`temperature`, °C) | Temperature-enabled devices | Latest reported room temperature in °C, with reading timestamp and configured alert rules in attributes. |
| **Low battery** | `binary_sensor` (`battery`, Diagnostic) | Testable devices | Reports low battery condition on the detector. |
| **Technical failure** | `binary_sensor` (`problem`, Diagnostic) | Testable devices | Reports hardware or radio supervision failure on the detector. |
| **Test overdue** | `binary_sensor` (`problem`, Diagnostic) | Testable devices | Flags when a periodic detector test is overdue. |
| **Last test** | `sensor` (`timestamp`, Diagnostic) | Testable devices | Timestamp of the last detector test (with `test_successful` attribute). |

### 3. Additional Features
- **Zero external Python dependencies**: Uses Home Assistant's built-in `aiohttp` session natively.
- **Bilingual UI**: Full **English** and **French** translations for setup flow, re-authentication, and all entity names.
- **Secure credential handling**: Password and access token fields are masked in the UI, and automatic **re-authentication (`reauth`)** is supported when credentials expire or change.
- **Resilient cloud polling**: Automatic token/session refresh on expiry and graceful handling of transient EPS gateway `5xx` interruptions without aggressive re-authentication loops.

---

## Installation

### Via HACS (Recommended)
1. Open **HACS** in Home Assistant.
2. Go to **Integrations** → click the top-right menu (`⋮`) → **Custom repositories**.
3. Add `https://github.com/KertyXP/homiris-eps-extended` with category **Integration**.
4. Search for **Homiris / EPS Extended**, click **Download**, and restart Home Assistant.

### Manual Installation
1. Copy the `custom_components/homiris_eps` directory into your Home Assistant `<config>/custom_components/` folder.
2. Restart Home Assistant.

---

## Configuration

1. Go to **Settings → Devices & Services → Add Integration**.
2. Search for **Homiris / EPS Extended**.
3. Enter your **Username** and **Password** (the public Homiris mobile **Access token** is pre-filled by default and can be customized if needed).
4. Once connected, your hub and all discovered equipments are created automatically.

---

## Polling, Rate Limiting & Limitations

- **Respect EPS API limits**: Homiris monitors excessive API requests and may contact subscribers who poll too frequently.
  - **Alarm status (`homepage`)** defaults to **10 minutes** (minimum enforced: **2 minutes**).
  - **Equipments & temperatures** default to **60 minutes** (minimum enforced: **15 minutes**; Homiris itself samples temperatures roughly every 2 hours).
- **Read-only by design**: Arming/disarming is intentionally not exposed (Homiris also requires biometric verification in the official app for disarming).
- **No live door/window open-close events when disarmed**: The EPS cloud API does not publish individual real-time door/window openings during normal daily use, and the Birdie control panel exposes no local LAN API. For near-real-time alarm state notifications without increasing polling, you can pair Home Assistant's **IMAP** integration (`IMAP IDLE`) with Homiris **Signô** email notifications.
