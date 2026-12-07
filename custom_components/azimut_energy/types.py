"""Type definitions for the Azimut Energy integration."""

from __future__ import annotations

from typing import TypedDict


class DeviceInfoPayload(TypedDict, total=False):
    """Device info from MQTT discovery payload."""

    identifiers: list[str]
    name: str
    manufacturer: str
    model: str
    sw_version: str | None


class DiscoveryPayload(TypedDict, total=False):
    """MQTT discovery payload structure."""

    unique_id: str
    state_topic: str
    name: str
    unit_of_measurement: str | None
    icon: str | None
    device_class: str | None
    state_class: str | None
    entity_category: str | None
    expire_after: int
    options: list[str]
    device: DeviceInfoPayload


# A sensor state: a number for measurements, a string for text and enum sensors.
StateValue = float | str


class MQTTStatistics(TypedDict):
    """MQTT connection statistics."""

    connection_count: int
    reconnect_count: int
    total_messages_received: int
    last_message_time: float
    last_connect_time: float | None
    last_disconnect_time: float | None


class SensorInfo(TypedDict):
    """Sensor information for diagnostics."""

    entity_id: str
    unique_id: str | None
    name: str | None
    state: str
    available: bool


class ConfigEntryInfo(TypedDict):
    """Config entry information for diagnostics."""

    entry_id: str
    version: int
    domain: str
    title: str
    source: str


class ConnectionInfo(TypedDict):
    """Connection information for diagnostics."""

    host: str | None
    port: int
    serial: str | None
    connected: bool
    tls_enabled: bool


class MQTTTopicsInfo(TypedDict):
    """MQTT topics information for diagnostics."""

    discovery: str
    state: str
    number_discovery: str
    number_state: str
    switch_discovery: str
    switch_state: str


class SensorsInfo(TypedDict):
    """Sensors summary for diagnostics."""

    count: int
    entities: list[SensorInfo]


class DiagnosticsData(TypedDict):
    """Complete diagnostics data structure."""

    config_entry: ConfigEntryInfo
    connection: ConnectionInfo
    mqtt_topics: MQTTTopicsInfo
    mqtt_statistics: MQTTStatistics
    sensors: SensorsInfo


class PlanningSetpoint(TypedDict, total=False):
    """One quarter of the cloud charge plan."""

    start_time: int  # epoch milliseconds
    end_time: int  # epoch milliseconds
    intent: str
    pilot_mode: str
    value: float | None


class PlanningPayload(TypedDict, total=False):
    """Cloud charge plan, as mirrored by the device on azen/{serial}/planning."""

    asset_id: str
    creation_time: int
    setpoints: list[PlanningSetpoint]


class BinarySensorDefinition(TypedDict):
    """Binary sensor definition structure."""

    id: str
    name: str
    device_class: str
    icon: str
    expire_after: int


class BinarySensorDiscoveryPayload(TypedDict, total=False):
    """MQTT binary sensor discovery payload structure."""

    unique_id: str
    state_topic: str
    name: str
    icon: str | None
    device_class: str | None
    entity_category: str | None
    expire_after: int
    payload_on: str
    payload_off: str
    device: DeviceInfoPayload


class SettingDiscoveryPayload(TypedDict, total=False):
    """MQTT discovery payload shared by the setting entities (number, switch)."""

    unique_id: str
    state_topic: str
    command_topic: str
    name: str
    icon: str | None
    entity_category: str | None
    device: DeviceInfoPayload


class NumberDiscoveryPayload(SettingDiscoveryPayload, total=False):
    """MQTT number discovery payload structure."""

    min: float
    max: float
    step: float
    mode: str
    unit_of_measurement: str | None


class SwitchDiscoveryPayload(SettingDiscoveryPayload, total=False):
    """MQTT switch discovery payload structure."""

    payload_on: str
    payload_off: str
    state_on: str
    state_off: str
