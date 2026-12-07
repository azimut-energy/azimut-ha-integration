"""Constants for the Azimut Energy integration."""

from __future__ import annotations

from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from .types import BinarySensorDefinition

DOMAIN: Final[str] = "azimut_energy"

# MQTT Configuration
MQTT_PORT: Final[int] = 8883
MQTT_USE_TLS: Final[bool] = True
MQTT_KEEPALIVE: Final[int] = 30  # Reduced from 60 for faster dead connection detection

# Default expiration for sensors (seconds)
# Sensors become unavailable if no update received within this time
DEFAULT_EXPIRE_AFTER: Final[int] = 120  # Reduced from 300 to 2 minutes

# Configuration keys
CONF_SERIAL: Final[str] = "serial"

# MQTT Topic patterns
# Sensor discovery topic: homeassistant/sensor/azen_{serial}/+/config
# Sensor state topic: azen/{serial}/sensor/+/state
# Binary sensor discovery topic: homeassistant/binary_sensor/azen_{serial}/+/config
# Binary sensor state topic: azen/{serial}/binary_sensor/+/state
# Setting discovery topics: homeassistant/{number|switch}/azen_{serial}/+/config
# Setting state topics: azen/{serial}/{number|switch}/+/state
# Setting command topics come from each discovery payload's command_topic
SENSOR_DISCOVERY_TOPIC_PREFIX: Final[str] = "homeassistant/sensor"
BINARY_SENSOR_DISCOVERY_TOPIC_PREFIX: Final[str] = "homeassistant/binary_sensor"
NUMBER_DISCOVERY_TOPIC_PREFIX: Final[str] = "homeassistant/number"
SWITCH_DISCOVERY_TOPIC_PREFIX: Final[str] = "homeassistant/switch"
STATE_TOPIC_PREFIX: Final[str] = "azen"


def get_discovery_topic(serial: str) -> str:
    """Get the sensor discovery topic pattern for a device serial."""
    return f"{SENSOR_DISCOVERY_TOPIC_PREFIX}/azen_{serial}/+/config"


def get_binary_sensor_discovery_topic(serial: str) -> str:
    """Get the binary sensor discovery topic pattern for a device serial."""
    return f"{BINARY_SENSOR_DISCOVERY_TOPIC_PREFIX}/azen_{serial}/+/config"


def get_state_topic(serial: str) -> str:
    """Get the sensor state topic pattern for a device serial."""
    return f"{STATE_TOPIC_PREFIX}/{serial}/sensor/+/state"


def get_binary_sensor_state_topic(serial: str) -> str:
    """Get the binary sensor state topic pattern for a device serial."""
    return f"{STATE_TOPIC_PREFIX}/{serial}/binary_sensor/+/state"


def get_number_discovery_topic(serial: str) -> str:
    """Get the number (setting) discovery topic pattern for a device serial."""
    return f"{NUMBER_DISCOVERY_TOPIC_PREFIX}/azen_{serial}/+/config"


def get_number_state_topic(serial: str) -> str:
    """Get the number (setting) state topic pattern for a device serial."""
    return f"{STATE_TOPIC_PREFIX}/{serial}/number/+/state"


def get_switch_discovery_topic(serial: str) -> str:
    """Get the switch (setting) discovery topic pattern for a device serial."""
    return f"{SWITCH_DISCOVERY_TOPIC_PREFIX}/azen_{serial}/+/config"


def get_switch_state_topic(serial: str) -> str:
    """Get the switch (setting) state topic pattern for a device serial."""
    return f"{STATE_TOPIC_PREFIX}/{serial}/switch/+/state"


def get_planning_topic(serial: str) -> str:
    """Get the charge planning topic for a device serial.

    The device mirrors the cloud charge plan here, retained, as received.
    """
    return f"{STATE_TOPIC_PREFIX}/{serial}/planning"


def get_republish_command_topic(serial: str) -> str:
    """Get the republish command topic for a device serial.

    Publishing to this topic triggers the device to republish all sensor values.
    """
    return f"{STATE_TOPIC_PREFIX}/{serial}/command/republish"


# Smart charging intents: the cloud plan's reason for each quarter, as the
# device publishes them in smart_charging_intent (lower-cased Apex intents).
SMART_CHARGING_INTENTS: Final[tuple[str, ...]] = (
    "self_consumption",
    "pre_charge",
    "anti_trip",
    "standby",
    "abr",
    "battery_care",
)

# An intent this integration does not know yet is shown as self-consumption,
# as the device and the Azimut app do.
DEFAULT_SMART_CHARGING_INTENT: Final[str] = "self_consumption"

# Icon mapping
ICON_GRID: Final[str] = "mdi:transmission-tower"
ICON_BATTERY: Final[str] = "mdi:battery"
ICON_SOLAR: Final[str] = "mdi:solar-power"
ICON_INVERTER: Final[str] = "mdi:power-plug"
ICON_CONSUMPTION: Final[str] = "mdi:home-lightning-bolt"
ICON_VOLTAGE: Final[str] = "mdi:flash"
ICON_ENERGY: Final[str] = "mdi:lightning-bolt"


# Binary sensor device classes
BINARY_DEVICE_CLASS_PROBLEM: Final[str] = "problem"


def get_binary_sensor_definitions() -> list[BinarySensorDefinition]:
    """Get the list of binary sensor definitions.

    Returns a list of binary sensor definitions that should be created
    for each Azimut device.
    """
    return [
        {
            "id": "grid_lost_alarm",
            "name": "Grid Lost Alarm",
            "device_class": BINARY_DEVICE_CLASS_PROBLEM,
            "icon": "mdi:transmission-tower-off",
            "expire_after": 60 * 60,  # 1 hour
        },
    ]
