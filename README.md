# Azimut Energy

[![hacs_badge](https://img.shields.io/badge/HACS-Default-41BDF5.svg)](https://github.com/hacs/integration)
[![CI](https://github.com/azimut-energy/azimut-ha-integration/actions/workflows/ci.yml/badge.svg)](https://github.com/azimut-energy/azimut-ha-integration/actions/workflows/ci.yml)
[![Coverage](https://img.shields.io/badge/coverage-88%25-brightgreen)](https://github.com/azimut-energy/azimut-ha-integration)
[![Code style: black](https://img.shields.io/badge/code%20style-black-000000.svg)](https://github.com/psf/black)

Home Assistant integration for Azimut Energy Systems (Azen). Monitor your energy system including grid, battery, solar, and consumption data in real-time.

> **ℹ️ Support Notice**
> This integration is provided by Azimut Energy to enable sensor monitoring in Home Assistant.
> However, **Azimut Energy does not provide support for Home Assistant configurations or setup**.
> This integration solely exposes sensor data and battery settings to Home Assistant - any questions about Home Assistant usage, automations, or dashboards should be directed to the [Home Assistant Community](https://community.home-assistant.io/).
> For integration-specific issues, use [GitHub Issues](https://github.com/azimut-energy/azimut-ha-integration/issues).
>
> The integration is read-only: it does not control the battery from Home Assistant.

## Features

- **Automatic device discovery** - Devices are discovered via mDNS (Zeroconf) on your local network
- **Dynamic sensor discovery** - Sensors are automatically created based on your device configuration
- **Real-time updates** - Data pushed via MQTT for instant updates
- **Automatic reconnection** - Seamlessly recovers from network interruptions
- **Reconfigurable** - Change connection settings without removing the integration
- **Diagnostics support** - Download diagnostic information for troubleshooting
- **Grid monitoring** - Track power import/export and per-phase voltage
- **Battery status** - State of charge, power, voltage, and capacity
- **Battery flows** - Charging from grid and solar, discharging to home and grid, ready for the Home Assistant Energy dashboard
- **Solar production** - PV power and energy generation
- **Consumption tracking** - Monitor your total power consumption
- **Battery settings** - Change the same settings as the Azimut app (minimum charge level, adaptive reserve, smart charging, anti-tripping, LED display)

## Requirements

- Home Assistant 2024.1.0 or newer
- Azimut Energy System with MQTT enabled
- Network access to the MQTT broker

## Installation

### HACS (Recommended)

1. Make sure you have [HACS](https://hacs.xyz/) installed
2. Open HACS in Home Assistant
3. Go to **Integrations**
4. Search for "Azimut Energy"
5. Click **Download**
6. Restart Home Assistant

### Manual Installation

1. Download the latest release from GitHub
2. Extract the `azimut_energy` folder into your `custom_components` directory:
   ```
   custom_components/
   └── azimut_energy/
       ├── __init__.py
       ├── config_flow.py
       ├── const.py
       ├── diagnostics.py
       ├── entity.py
       ├── manifest.json
       ├── mqtt_client.py
       ├── number.py
       ├── sensor.py
       ├── switch.py
       ├── strings.json
       └── translations/
           └── en.json
   ```
3. Restart Home Assistant

## Configuration

### Automatic Discovery (Recommended)

Azimut devices advertise themselves on your local network using mDNS (Zeroconf). Home Assistant will automatically detect your device:

1. In Home Assistant, go to **Settings** → **Devices & Services**
2. If a device is discovered, you'll see a notification: "Azimut Battery {serial} discovered"
3. Click **Configure** to add it
4. Confirm the device details and click **Submit**

The integration uses the `_azimut-broker._tcp` mDNS service type to discover devices.

### Manual Configuration

If automatic discovery doesn't work, you can manually add the integration:

#### Step 1: Add the Integration

1. In Home Assistant, go to **Settings** → **Devices & Services**
2. Click the **+ Add Integration** button
3. Search for **"Azimut Energy"**
4. Click to add it

#### Step 2: Enter Connection Details

You will be prompted to enter:

| Field | Description | Example |
|-------|-------------|---------|
| **IP Address** | IP address of your Azimut device | `192.168.1.100` |
| **Device Serial Number** | Your Azen device serial number | `504589` |

> **Note:** The port is always 8883 (MQTTS) and is not configurable.

#### Step 3: Complete Setup

Click **Submit**. The integration will:
1. Connect to the MQTT broker (using TLS without certificate verification)
2. Subscribe to discovery topics for your device
3. Automatically create sensors as they are discovered

### Reconfiguring the Integration

To change the IP address after setup:
1. Go to **Settings** → **Devices & Services**
2. Find the Azimut Energy integration
3. Click **Configure** to update the IP address

## Available Sensors

Sensors are dynamically created based on your device configuration. Common sensors include:

### Grid Sensors

| Sensor | Unit | Description |
|--------|------|-------------|
| Grid Power | W | Total grid power (positive = import, negative = export) |
| Grid Power L1/L2/L3 | W | Per-phase grid power |
| Grid Voltage L1/L2/L3 | V | Per-phase grid voltage |
| Grid Energy Import | kWh | Total energy imported from grid |
| Grid Energy Export | kWh | Total energy exported to grid |

### Battery Sensors

| Sensor | Unit | Description |
|--------|------|-------------|
| Battery State of Charge | % | Current battery level |
| Battery Power | W | Battery power (positive = charging, negative = discharging) |
| Battery Voltage | V | Battery voltage |
| Battery Capacity | Ah | Battery capacity |
| Battery Capacity (kWh) | kWh | Nominal battery capacity (Ah × nominal voltage on G1/G2, rated kWh on G3) |
| Battery Energy Charged | kWh | Total energy charged into the battery |
| Battery Energy Discharged | kWh | Total energy discharged from the battery |

### Battery Flow Sensors

Each flow tells where the battery energy comes from or goes to. They use the
same attribution as the Azimut app, so the numbers match. Power values are
never negative.

| Sensor | Unit | Description |
|--------|------|-------------|
| Battery Charge from Grid (power / energy) | W / kWh | Battery charging taken from the grid |
| Battery Charge from Solar (power / energy) | W / kWh | Battery charging taken from solar |
| Battery Discharge to Home (power / energy) | W / kWh | Battery discharge used by the home |
| Battery Discharge to Grid (power / energy) | W / kWh | Battery discharge sent to the grid |

The flow sensors and the kWh capacity sensor need an Azen software update
(the `homeassistant-mqtt` component with battery flows). Each sensor appears in
Home Assistant once the device publishes it.

### Solar Sensors

| Sensor | Unit | Description |
|--------|------|-------------|
| PV Power | W | Current solar production |
| PV Energy | kWh | Total solar energy produced today |
| MPPT Power | W | MPPT controller power |

### Other Sensors

| Sensor | Unit | Description |
|--------|------|-------------|
| Inverter Power | W | Inverter output power |
| Consumption Power | W | Total home consumption |

### Smart Charging

| Entity | Description |
|--------|-------------|
| Smart Charging Intent | Why the battery behaves as it does this quarter: `self_consumption`, `pre_charge`, `anti_trip`, `standby`, `abr`, `battery_care`, or `none` outside the plan |
| Smart Charging Setpoint | Planned battery power for this quarter (W, positive = charge) |
| Smart Charging Plan (calendar) | The cloud charge plan: one event per window of the same intent, past and upcoming |

The calendar is the way to read the planned future. Each event's name is the
translated intent and its description is the intent key (`pre_charge`, ...),
which is stable across languages: filter automations on the description. Use
the `calendar.get_events` action to read upcoming windows from a script or
template. The calendar is replaced every time the device receives a new plan.

## Settings

The integration also exposes the battery settings you can change in the Azimut
app. They are listed under **Configuration** on the device page.

| Entity | Type | What it changes |
|--------|------|-----------------|
| Minimum charge level | Number (%) | The battery does not discharge below this level (10 to 100 %, in steps of 5 %) |
| Adaptive minimum reserve | Switch | Adaptive reserve (ABR): the battery adjusts its discharge to your solar production to preserve itself |
| Smart charging | Switch | The battery charges when electricity is cheaper and discharges at peak times, following the cloud charge plan |
| Anti-tripping | Switch | The battery absorbs solar surplus during high grid voltage periods, so your solar inverter trips less often |
| LED display | Switch | Turns the LED strip on the battery on or off |

A change made in Home Assistant is sent to the battery, which saves it and
syncs it to the Azimut cloud: the Azimut app shows the new value, and a change
made in the app shows up in Home Assistant.

The entity only takes its new value once the battery confirms it. If the
battery refuses a value, the entity keeps the previous one. If Home Assistant
is not connected to the battery, the change fails with an error and nothing is
sent.

The LED display entity only appears on batteries with an LED strip.

## Energy Dashboard Integration

The Azimut Energy sensors are fully compatible with Home Assistant's Energy Dashboard. To set it up:

1. Go to **Settings** → **Dashboards** → **Energy**
2. Configure the following:

### Grid Configuration
- **Grid consumption**: Select `Grid Energy Import`
- **Return to grid**: Select `Grid Energy Export`

### Solar Configuration
- **Solar production**: Select `PV Energy` (or `Total solar energy` when the system also has DC-coupled MPPT solar)

### Battery Configuration

Configure the grid and solar sources above as well: without them, Home
Assistant shows a warning on the battery flows.

#### Home Assistant 2026.12 or newer: separately for grid, solar and home

Go to **Home battery storage** → **Add battery system**. Under **What does your
battery measure?**, choose **Separately for grid, solar and home**, then fill in
each direction:

| Direction | Energy sensor (kWh) | Power sensor (W) |
|-----------|---------------------|------------------|
| Charging from the grid | `battery_charge_from_grid_energy` | `battery_charge_from_grid_power` |
| Charging from solar | `battery_charge_from_solar_energy` | `battery_charge_from_solar_power` |
| Discharging to your home | `battery_discharge_to_home_energy` | `battery_discharge_to_home_power` |
| Discharging to the grid | `battery_discharge_to_grid_energy` | `battery_discharge_to_grid_power` |

Also select:
- **State of charge**: `battery_soc`
- **Battery capacity**: `battery_capacity_kwh`

These sensors need an Azen software update (the `homeassistant-mqtt` component
with battery flows). Until the device publishes them, use the option below.

#### Older Home Assistant versions: only total in and out

Choose **Only total in and out** (on older versions, this is the only option):
- **Energy going in to the battery**: `battery_energy_in` (Battery energy charged)
- **Energy coming out of the battery**: `battery_energy_out` (Battery energy discharged)

## Example Automations

### Low Battery Alert

```yaml
automation:
  - alias: "Low Battery Alert"
    trigger:
      - platform: numeric_state
        entity_id: sensor.azen_504589_battery_soc
        below: 20
    action:
      - service: notify.mobile_app
        data:
          title: "Battery Low"
          message: "Battery is at {{ states('sensor.azen_504589_battery_soc') }}%"
```

### High Solar Production Notification

```yaml
automation:
  - alias: "High Solar Production"
    trigger:
      - platform: numeric_state
        entity_id: sensor.azen_504589_pv_power
        above: 5000
    action:
      - service: notify.mobile_app
        data:
          title: "High Solar Production"
          message: "Solar panels producing {{ states('sensor.azen_504589_pv_power') }}W!"
```

### Grid Export Alert

```yaml
automation:
  - alias: "Exporting to Grid"
    trigger:
      - platform: numeric_state
        entity_id: sensor.azen_504589_grid_power
        below: -1000
    action:
      - service: notify.mobile_app
        data:
          title: "Exporting Power"
          message: "Exporting {{ (states('sensor.azen_504589_grid_power') | float | abs) | round(0) }}W to the grid"
```

### Before a Pre-charge Window

```yaml
automation:
  - alias: "Pre-charge starts in 30 minutes"
    trigger:
      - platform: calendar
        event: start
        entity_id: calendar.azen_504589_smart_charging_plan
        offset: "-0:30:0"
    condition:
      - condition: template
        value_template: "{{ trigger.calendar_event.description == 'pre_charge' }}"
    action:
      - service: notify.mobile_app
        data:
          title: "Pre-charge"
          message: "The battery charges from the grid from {{ as_timestamp(trigger.calendar_event.start) | timestamp_custom('%H:%M') }} to {{ as_timestamp(trigger.calendar_event.end) | timestamp_custom('%H:%M') }}"
```

### Battery Charging from Solar

```yaml
automation:
  - alias: "Battery Charging from Solar"
    trigger:
      - platform: numeric_state
        entity_id: sensor.azen_504589_battery_charge_from_solar_power
        above: 500
    action:
      - service: logbook.log
        data:
          name: "Battery"
          message: "Charging at {{ states('sensor.azen_504589_battery_charge_from_solar_power') | float | round(0) }}W from solar"
```

## Dashboard Examples

### Energy Flow Card

Create a visual energy flow using the `power-flow-card-plus`. The card reads
positive battery power as consumption (charging), the same sign Azen publishes:

```yaml
type: custom:power-flow-card-plus
entities:
  battery:
    entity: sensor.azen_504589_battery_power
    state_of_charge: sensor.azen_504589_battery_soc
  grid:
    entity: sensor.azen_504589_grid_power
  solar:
    entity: sensor.azen_504589_pv_power
  home:
    entity: sensor.azen_504589_consumption_power
```

### Simple Gauge Cards

```yaml
type: vertical-stack
cards:
  - type: gauge
    entity: sensor.azen_504589_battery_soc
    name: Battery
    min: 0
    max: 100
    severity:
      green: 50
      yellow: 20
      red: 10
  - type: gauge
    entity: sensor.azen_504589_pv_power
    name: Solar Production
    min: 0
    max: 10000
    unit: W
```

## Troubleshooting

### Integration won't connect

**Symptoms:** Setup fails with "Failed to connect to the MQTT broker"

**Solutions:**
1. **Check network connectivity**
   - Ensure Home Assistant can reach the MQTT broker IP address
   - Try pinging the broker from the HA host: `ping 192.168.1.100`

2. **Verify port configuration**
   - Default port is 8883 (MQTTS with TLS)
   - Check your Azen device configuration for the correct port

3. **Check firewall rules**
   - Ensure port 8883 is open between Home Assistant and the broker

4. **View detailed logs**
   - Go to Settings → System → Logs
   - Filter by "azimut_energy" to see connection errors

### Sensors not appearing

**Symptoms:** Integration connects but no sensors are created

**Solutions:**
1. **Wait for discovery messages**
   - Sensors are created when the device publishes discovery messages
   - This may take up to 60 seconds after connection

2. **Verify device serial number**
   - Check that the serial number matches your device exactly
   - Serial is case-sensitive

3. **Check MQTT topics**
   - Discovery topic format: `homeassistant/sensor/azen_{serial}/+/config`
   - Use an MQTT client (like MQTT Explorer) to verify messages

4. **Enable debug logging**
   Add to `configuration.yaml`:
   ```yaml
   logger:
     logs:
       custom_components.azimut_energy: debug
   ```

### Sensors become unavailable

**Symptoms:** Sensors show "Unavailable" after working

**Causes:**
1. **Device offline** - The Azen device is not sending data
2. **Network issues** - Connection between device and broker interrupted
3. **Broker issues** - MQTT broker is down or overloaded

**What happens:**
- Sensors become unavailable after 5 minutes without updates
- The integration automatically reconnects (every 30 seconds)
- Sensors become available again when data is received

**Solutions:**
1. Check the Azen device is powered on and connected
2. Verify the MQTT broker is running
3. Check network connectivity between all components

### Connection keeps dropping

**Symptoms:** Frequent disconnection/reconnection in logs

**Solutions:**
1. **Check network stability**
   - Look for packet loss or high latency
   - Consider using a wired connection

2. **Adjust keepalive settings**
   - Default keepalive is 60 seconds
   - Some networks may require shorter intervals

3. **Check broker capacity**
   - Ensure the MQTT broker isn't overloaded
   - Check broker logs for errors

## Diagnostics

To download diagnostic information for troubleshooting:

1. Go to **Settings** → **Devices & Services**
2. Find the Azimut Energy integration
3. Click the three dots menu (⋮)
4. Select **Download diagnostics**

The diagnostics file includes:
- Connection status
- MQTT topic subscriptions
- List of discovered sensors
- Current sensor states

## Debug Logging

To enable detailed debug logging, add this to your `configuration.yaml`:

```yaml
logger:
  default: info
  logs:
    custom_components.azimut_energy: debug
    custom_components.azimut_energy.mqtt_client: debug
```

After restarting, check the logs at Settings → System → Logs.

## Development

### Running Tests

This project has comprehensive test coverage (86%). To run tests:

```bash
# Install test dependencies
pip install -r requirements_test.txt

# Run tests with coverage
pytest tests/ -v --cov=custom_components --cov-report=term-missing

# Run tests quickly (no coverage)
pytest tests/ -q
```

### Pre-commit Hook

A pre-commit hook is automatically installed that runs tests before each commit. This ensures all tests pass before code is committed.

To manually run the pre-commit checks:

```bash
.git/hooks/pre-commit
```

### Using pre-commit Framework (Optional)

For additional code quality checks, you can use the pre-commit framework:

```bash
# Install pre-commit
pip install pre-commit

# Install the git hooks
pre-commit install

# Run manually on all files
pre-commit run --all-files
```

This will automatically run:
- Black (code formatting)
- isort (import sorting)
- Ruff (linting)
- pytest (tests)

### Code Style

This project follows:
- **Black** for code formatting (88 character line length)
- **isort** for import sorting
- **Ruff** for linting
- **Type hints** where appropriate

## Support

For support, please:
1. Check the troubleshooting section above
2. Download diagnostics and enable debug logging
3. Open an issue in the [GitHub repository](https://github.com/azimut-energy/azimut-ha-integration) with:
   - Home Assistant version
   - Integration version
   - Diagnostics file
   - Relevant log entries
   - Steps to reproduce the issue

## License

This project is licensed under the MIT License - see the LICENSE file for details.
