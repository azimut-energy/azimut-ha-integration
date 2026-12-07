"""Sensor platform for the Azimut Energy integration."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity import DeviceInfo, EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.util import dt as dt_util

from .const import CONF_SERIAL, DEFAULT_EXPIRE_AFTER, DOMAIN, ICON_SOLAR
from .types import DiscoveryPayload, StateValue

# Sensor IDs that contribute to total solar power/energy
_SOLAR_POWER_SOURCES = {"pv_power", "mppt_power"}
_SOLAR_ENERGY_SOURCES = {"pv_energy", "mppt_energy"}

if TYPE_CHECKING:
    from . import AzimutMQTTCoordinator

_LOGGER = logging.getLogger(__name__)

# Map string device classes to SensorDeviceClass enum
DEVICE_CLASS_MAP: dict[str, SensorDeviceClass] = {
    "power": SensorDeviceClass.POWER,
    "energy": SensorDeviceClass.ENERGY,
    "energy_storage": SensorDeviceClass.ENERGY_STORAGE,
    "voltage": SensorDeviceClass.VOLTAGE,
    "battery": SensorDeviceClass.BATTERY,
    "current": SensorDeviceClass.CURRENT,
    "temperature": SensorDeviceClass.TEMPERATURE,
    "enum": SensorDeviceClass.ENUM,
}

# Map string state classes to SensorStateClass enum
STATE_CLASS_MAP: dict[str, SensorStateClass] = {
    "measurement": SensorStateClass.MEASUREMENT,
    "total_increasing": SensorStateClass.TOTAL_INCREASING,
    "total": SensorStateClass.TOTAL,
}


def _format_text_state(value: StateValue) -> str:
    """Return a text state, undoing the float conversion of a numeric string."""
    if isinstance(value, float):
        return str(int(value)) if value.is_integer() else str(value)
    return value


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Azimut sensors from config entry."""
    coordinator: AzimutMQTTCoordinator = hass.data[DOMAIN][entry.entry_id]
    serial = entry.data.get(CONF_SERIAL, "")

    # Track created sensors by unique_id to avoid duplicates
    created_sensors: dict[str, AzimutSensor] = {}

    # Total solar computed sensors (created on first solar source discovery)
    total_solar_sensors: dict[str, AzimutTotalSolarSensor] = {}

    # Create diagnostic sensors
    sensor_count_diag = AzimutDiagnosticSensor(
        coordinator=coordinator,
        serial=serial,
        sensor_type="sensor_count",
        name="Discovered Sensors",
        icon="mdi:counter",
    )
    diagnostic_sensors = [
        AzimutDiagnosticSensor(
            coordinator=coordinator,
            serial=serial,
            sensor_type="reconnect_count",
            name="MQTT Reconnect Count",
            icon="mdi:connection",
        ),
        AzimutDiagnosticSensor(
            coordinator=coordinator,
            serial=serial,
            sensor_type="total_messages",
            name="MQTT Messages Received",
            icon="mdi:message-processing",
        ),
        sensor_count_diag,
    ]
    async_add_entities(diagnostic_sensors)

    @callback
    def handle_discovery(payload: DiscoveryPayload) -> None:
        """Handle discovery message and create sensor."""
        unique_id = payload.get("unique_id")
        if not unique_id:
            _LOGGER.warning("Discovery payload missing unique_id: %s", payload)
            return

        # Skip if sensor already exists
        if unique_id in created_sensors:
            _LOGGER.debug("Sensor %s already exists, skipping", unique_id)
            return

        # Create the sensor entity
        sensor = AzimutSensor(
            coordinator=coordinator,
            payload=payload,
            serial=serial,
        )
        created_sensors[unique_id] = sensor

        # Update sensor count
        sensor_count_diag.increment_sensor_count()

        new_entities: list[SensorEntity] = [sensor]

        # Check if this is a solar source sensor -> create total solar sensor
        sensor_type = ""
        if unique_id:
            parts = unique_id.split("_", 2)
            if len(parts) >= 3:
                sensor_type = parts[2]

        if sensor_type in _SOLAR_POWER_SOURCES:
            total_key = "total_solar_power"
            if total_key not in total_solar_sensors:
                total_sensor = AzimutTotalSolarSensor(
                    serial=serial,
                    sensor_type=total_key,
                    unit="W",
                    device_class=SensorDeviceClass.POWER,
                    state_class=SensorStateClass.MEASUREMENT,
                    device_info=sensor.device_info,
                )
                total_solar_sensors[total_key] = total_sensor
                new_entities.append(total_sensor)
                sensor_count_diag.increment_sensor_count()

        if sensor_type in _SOLAR_ENERGY_SOURCES:
            total_key = "total_solar_energy"
            if total_key not in total_solar_sensors:
                total_sensor = AzimutTotalSolarSensor(
                    serial=serial,
                    sensor_type=total_key,
                    unit="kWh",
                    device_class=SensorDeviceClass.ENERGY,
                    state_class=SensorStateClass.TOTAL_INCREASING,
                    device_info=sensor.device_info,
                )
                total_solar_sensors[total_key] = total_sensor
                new_entities.append(total_sensor)
                sensor_count_diag.increment_sensor_count()

        # Add entities
        async_add_entities(new_entities)
        _LOGGER.info("Created sensor: %s", unique_id)

    @callback
    def handle_state_update(state_topic: str, value: StateValue) -> None:
        """Handle state update and route to correct sensor."""
        matched_sensor: AzimutSensor | None = None
        for sensor in created_sensors.values():
            if sensor.state_topic == state_topic:
                sensor.update_value(value)
                matched_sensor = sensor
                break

        if matched_sensor is None:
            _LOGGER.debug("No sensor found for state topic: %s", state_topic)
            return

        # The solar totals only sum numbers
        if not isinstance(value, float):
            return

        # Update total solar sensors if this is a solar source
        unique_id = matched_sensor.unique_id or ""
        parts = unique_id.split("_", 2)
        sensor_type = parts[2] if len(parts) >= 3 else ""

        if sensor_type in _SOLAR_POWER_SOURCES:
            total = total_solar_sensors.get("total_solar_power")
            if total:
                total.update_source(sensor_type, value)

        if sensor_type in _SOLAR_ENERGY_SOURCES:
            total = total_solar_sensors.get("total_solar_energy")
            if total:
                total.update_source(sensor_type, value)

    @callback
    def handle_connection_change(connected: bool) -> None:
        """Handle MQTT connection state change.

        Note: We intentionally do NOT mark sensors as unavailable on disconnect.
        Sensors should only become unavailable when their expire_after timeout hits
        (no value received for the configured amount of time).
        """
        for sensor in created_sensors.values():
            sensor.set_connection_state(connected)

    # Register callbacks with coordinator
    coordinator.set_discovery_callback(handle_discovery)
    coordinator.set_state_callback(handle_state_update)
    coordinator.set_connection_callback(handle_connection_change)


class AzimutSensor(SensorEntity):
    """Azimut sensor entity created from MQTT discovery."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: AzimutMQTTCoordinator,
        payload: DiscoveryPayload,
        serial: str,
    ) -> None:
        """Initialize the sensor from discovery payload."""
        self._coordinator = coordinator
        self._serial = serial

        # Extract fields from discovery payload
        self._attr_unique_id = payload.get("unique_id", "")
        self._state_topic = payload.get("state_topic", "")

        # Extract translation key from unique_id (e.g., "azen_123_battery_soc" -> "battery_soc")
        # This allows entity names to be translated
        # Following HA best practices: with has_entity_name=True, use ONLY translation_key (no name)
        if self._attr_unique_id:
            # Format: azen_{serial}_{sensor_type}
            parts = self._attr_unique_id.split("_", 2)
            if len(parts) >= 3:
                self._attr_translation_key = parts[2]  # The sensor type part
            else:
                # Fallback: if unique_id doesn't match format, use name from payload
                self._attr_name = payload.get("name", "Unknown Sensor")
        else:
            # No unique_id, use name from payload
            self._attr_name = payload.get("name", "Unknown Sensor")
        self._attr_native_unit_of_measurement = payload.get("unit_of_measurement")
        self._attr_icon = payload.get("icon")

        # Map device class string to enum
        device_class_str = payload.get("device_class")
        if device_class_str and device_class_str in DEVICE_CLASS_MAP:
            self._attr_device_class = DEVICE_CLASS_MAP[device_class_str]

        # Enum sensors: Home Assistant rejects a state outside the options
        self._is_enum = device_class_str == "enum"
        if self._is_enum:
            self._attr_options = list(payload.get("options") or [])

        # Map state class string to enum
        state_class_str = payload.get("state_class")
        if state_class_str and state_class_str in STATE_CLASS_MAP:
            self._attr_state_class = STATE_CLASS_MAP[state_class_str]

        # Entity category from discovery payload
        entity_category_str = payload.get("entity_category")
        if entity_category_str == "diagnostic":
            self._attr_entity_category = EntityCategory.DIAGNOSTIC
        elif entity_category_str == "config":
            self._attr_entity_category = EntityCategory.CONFIG

        # Expiration for availability
        self._expire_after = payload.get("expire_after", DEFAULT_EXPIRE_AFTER)
        self._last_update: datetime | None = None
        self._unsub_expire_check: Any = None
        self._mqtt_connected = True

        # Device info from payload
        device_info = payload.get("device", {})
        identifiers = device_info.get("identifiers", [])
        if identifiers:
            # Convert list to set of tuples for HA
            identifier = (
                identifiers[0] if isinstance(identifiers[0], str) else identifiers[0]
            )
            self._attr_device_info = DeviceInfo(
                identifiers={(DOMAIN, identifier)},
                name=device_info.get("name", f"Azen {serial}"),
                manufacturer=device_info.get("manufacturer", "Azimut"),
                model=device_info.get("model", "Azen Energy System"),
                sw_version=device_info.get("sw_version"),
            )

        # A sensor with a unit or a state class is numeric; any other sensor
        # (text or enum) takes a string state.
        self._is_numeric = not self._is_enum and bool(
            self._attr_native_unit_of_measurement or state_class_str
        )

        # Initial state
        self._attr_native_value: StateValue | None = None
        self._attr_available = False

    @property
    def state_topic(self) -> str:
        """Return the state topic for this sensor."""
        return self._state_topic

    @callback
    def update_value(self, value: StateValue) -> None:
        """Update the sensor value from MQTT state message."""
        if self._is_numeric:
            if not isinstance(value, float):
                _LOGGER.debug(
                    "Ignoring non-numeric state %r for %s", value, self.unique_id
                )
                return
        else:
            # Text and enum states are strings, even when they look numeric
            value = _format_text_state(value)
            if self._is_enum and value not in self._attr_options:
                _LOGGER.warning(
                    "Ignoring state %r for %s: not one of %s",
                    value,
                    self.unique_id,
                    self._attr_options,
                )
                return
        self._attr_native_value = value
        self._attr_available = True
        self._mqtt_connected = True
        self._last_update = dt_util.utcnow()
        self.async_write_ha_state()

    @callback
    def set_connection_state(self, connected: bool) -> None:
        """Track MQTT connection state.

        Note: This does NOT change sensor availability. Sensors remain available
        until their expire_after timeout hits (no value received for X seconds).
        """
        self._mqtt_connected = connected

    async def async_added_to_hass(self) -> None:
        """Run when entity is added to hass."""
        await super().async_added_to_hass()

        # Set up periodic check for expiration
        if self._expire_after > 0:
            self._unsub_expire_check = async_track_time_interval(
                self.hass,
                self._check_expiration,
                timedelta(seconds=min(self._expire_after / 2, 60)),
            )

    async def async_will_remove_from_hass(self) -> None:
        """Run when entity is being removed."""
        await super().async_will_remove_from_hass()

        if self._unsub_expire_check:
            self._unsub_expire_check()
            self._unsub_expire_check = None

    @callback
    def _check_expiration(self, now: datetime) -> None:
        """Check if sensor has expired due to no updates.

        Expiration is checked regardless of MQTT connection state. This ensures
        sensors become unavailable based on data freshness, not connection status.
        """
        if self._last_update is None:
            return

        if (now - self._last_update).total_seconds() > self._expire_after:
            if self._attr_available:
                self._attr_available = False
                self.async_write_ha_state()
                _LOGGER.debug(
                    "Sensor %s became unavailable (no update for %s seconds)",
                    self._attr_unique_id,
                    self._expire_after,
                )


class AzimutDiagnosticSensor(SensorEntity):
    """Diagnostic sensor for Azimut integration statistics."""

    _attr_has_entity_name = True
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_state_class = SensorStateClass.TOTAL

    def __init__(
        self,
        coordinator: AzimutMQTTCoordinator,
        serial: str,
        sensor_type: str,
        name: str,
        icon: str,
    ) -> None:
        """Initialize the diagnostic sensor."""
        self._coordinator = coordinator
        self._serial = serial
        self._sensor_type = sensor_type
        self._device_id = f"azen_{serial}"
        self._attr_unique_id = f"{self._device_id}_{sensor_type}"
        self._attr_translation_key = sensor_type  # Use sensor_type as translation key
        # Don't set name - let HA use translation_key following best practices
        self._attr_icon = icon

        # Device info
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, self._device_id)},
            name=f"Azen {serial}",
            manufacturer="Azimut",
            model="Azen Energy System",
        )

        # Track sensor count for sensor_count type
        self._sensor_count = 0

    @property
    def available(self) -> bool:
        """Return True as diagnostic sensors should always be available."""
        return True

    @property
    def native_value(self) -> int:
        """Return the state of the sensor."""
        mqtt_client = self._coordinator.mqtt_client

        if self._sensor_type == "reconnect_count":
            return mqtt_client.reconnect_count
        elif self._sensor_type == "total_messages":
            return mqtt_client.total_messages_received
        elif self._sensor_type == "sensor_count":
            return self._sensor_count

        return 0

    def increment_sensor_count(self) -> None:
        """Increment the sensor count."""
        if self._sensor_type == "sensor_count":
            self._sensor_count += 1
            # Only write state if entity has been added to hass
            if self.hass is not None:
                self.async_write_ha_state()

    async def async_added_to_hass(self) -> None:
        """Run when entity is added to hass."""
        await super().async_added_to_hass()

        # Set up periodic update for MQTT stats
        # Cancel the timer on removal, otherwise it keeps the entity, the
        # coordinator and every platform object alive across entry reloads.
        if self._sensor_type in ("reconnect_count", "total_messages"):
            self.async_on_remove(
                async_track_time_interval(
                    self.hass,
                    self._async_update,
                    timedelta(seconds=30),
                )
            )

    @callback
    def _async_update(self, now: datetime) -> None:
        """Update the sensor value."""
        self.async_write_ha_state()


class AzimutTotalSolarSensor(SensorEntity):
    """Computed sensor that sums PV (AC-coupled) and MPPT (DC-coupled) values."""

    _attr_has_entity_name = True

    def __init__(
        self,
        serial: str,
        sensor_type: str,
        unit: str,
        device_class: SensorDeviceClass,
        state_class: SensorStateClass,
        device_info: DeviceInfo | None,
    ) -> None:
        """Initialize the total solar sensor."""
        self._attr_unique_id = f"azen_{serial}_{sensor_type}"
        self._attr_translation_key = sensor_type
        self._attr_native_unit_of_measurement = unit
        self._attr_device_class = device_class
        self._attr_state_class = state_class
        self._attr_icon = ICON_SOLAR
        self._attr_native_value: float | None = None
        self._attr_available = False

        if device_info:
            self._attr_device_info = device_info

        # Track source values
        self._source_values: dict[str, float] = {}

    @callback
    def update_source(self, source_key: str, value: float) -> None:
        """Update one source value and recompute total."""
        self._source_values[source_key] = value
        self._attr_native_value = round(sum(self._source_values.values()), 2)
        self._attr_available = True
        self.async_write_ha_state()
