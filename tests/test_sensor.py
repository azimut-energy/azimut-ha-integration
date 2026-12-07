"""Test the Azimut Energy sensor platform."""

from __future__ import annotations

from datetime import timedelta
from unittest.mock import MagicMock, patch

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from custom_components.azimut_energy.const import CONF_SERIAL, DOMAIN
from custom_components.azimut_energy.sensor import (
    AzimutDiagnosticSensor,
    AzimutSensor,
    AzimutTotalSolarSensor,
)


@pytest.fixture
def mock_coordinator() -> MagicMock:
    """Mock coordinator."""
    coordinator = MagicMock()
    coordinator.set_discovery_callback = MagicMock()
    coordinator.set_state_callback = MagicMock()
    coordinator.set_connection_callback = MagicMock()
    return coordinator


@pytest.fixture
def sample_discovery_payload() -> dict:
    """Sample discovery payload."""
    return {
        "unique_id": "azen_ABC123_battery_soc",
        "name": "Battery State of Charge",
        "state_topic": "azen/ABC123/sensor/battery_soc/state",
        "unit_of_measurement": "%",
        "device_class": "battery",
        "state_class": "measurement",
        "icon": "mdi:battery",
        "expire_after": 300,
        "device": {
            "identifiers": ["azen_ABC123"],
            "name": "Azen ABC123",
            "manufacturer": "Azimut",
            "model": "Azen Energy System",
            "sw_version": "1.0.0",
        },
    }


async def test_sensor_creation_from_discovery(
    hass: HomeAssistant,
    mock_coordinator: MagicMock,
    sample_discovery_payload: dict,
) -> None:
    """Test sensor creation from discovery payload."""
    from custom_components.azimut_energy.sensor import async_setup_entry

    entry = MagicMock()
    entry.data = {CONF_SERIAL: "ABC123"}
    entry.entry_id = "test_entry"

    hass.data[DOMAIN] = {entry.entry_id: mock_coordinator}

    # Add mqtt_client to coordinator
    mqtt_client = MagicMock()
    mqtt_client.reconnect_count = 0
    mqtt_client.total_messages_received = 0
    mock_coordinator.mqtt_client = mqtt_client

    # Capture the callbacks
    callbacks = {}

    def capture_discovery_cb(cb):
        callbacks["discovery"] = cb

    def capture_state_cb(cb):
        callbacks["state"] = cb

    def capture_connection_cb(cb):
        callbacks["connection"] = cb

    mock_coordinator.set_discovery_callback.side_effect = capture_discovery_cb
    mock_coordinator.set_state_callback.side_effect = capture_state_cb
    mock_coordinator.set_connection_callback.side_effect = capture_connection_cb

    add_entities_mock = MagicMock()
    await async_setup_entry(hass, entry, add_entities_mock)

    # Simulate discovery message
    callbacks["discovery"](sample_discovery_payload)

    # Verify sensor was created (2 calls: 1 for diagnostic sensors, 1 for discovered sensor)
    assert add_entities_mock.call_count == 2
    # Second call contains the discovered sensor
    sensors = add_entities_mock.call_args_list[1][0][0]
    assert len(sensors) == 1

    sensor = sensors[0]
    assert sensor.unique_id == "azen_ABC123_battery_soc"
    assert (
        not hasattr(sensor, "_attr_name") or sensor._attr_name is None
    )  # Name not set when using translation_key
    assert (
        sensor.translation_key == "battery_soc"
    )  # Translation key provides the name (HA best practice)
    assert sensor.state_topic == "azen/ABC123/sensor/battery_soc/state"


async def test_sensor_state_update(
    hass: HomeAssistant,
    mock_coordinator: MagicMock,
    sample_discovery_payload: dict,
) -> None:
    """Test sensor state update."""
    sensor = AzimutSensor(
        coordinator=mock_coordinator,
        payload=sample_discovery_payload,
        serial="ABC123",
    )
    sensor.hass = hass

    # Initial state should be None and unavailable
    assert sensor.native_value is None
    assert not sensor.available

    # Update value
    with patch.object(sensor, "async_write_ha_state"):
        sensor.update_value(85.5)

    # Verify state
    assert sensor.native_value == 85.5
    assert sensor.available


async def test_sensor_duplicate_discovery(
    hass: HomeAssistant,
    mock_coordinator: MagicMock,
    sample_discovery_payload: dict,
) -> None:
    """Test that duplicate discovery messages don't create duplicate sensors."""
    from custom_components.azimut_energy.sensor import async_setup_entry

    entry = MagicMock()
    entry.data = {CONF_SERIAL: "ABC123"}
    entry.entry_id = "test_entry"

    hass.data[DOMAIN] = {entry.entry_id: mock_coordinator}

    # Add mqtt_client to coordinator
    mqtt_client = MagicMock()
    mqtt_client.reconnect_count = 0
    mqtt_client.total_messages_received = 0
    mock_coordinator.mqtt_client = mqtt_client

    callbacks = {}
    mock_coordinator.set_discovery_callback.side_effect = lambda cb: callbacks.update(
        {"discovery": cb}
    )
    mock_coordinator.set_state_callback.side_effect = lambda cb: None
    mock_coordinator.set_connection_callback.side_effect = lambda cb: None

    add_entities_mock = MagicMock()
    await async_setup_entry(hass, entry, add_entities_mock)

    # Call discovery callback twice with same payload
    callbacks["discovery"](sample_discovery_payload)
    callbacks["discovery"](sample_discovery_payload)

    # Should only create one discovered sensor (2 calls total: 1 for diagnostic, 1 for discovered)
    assert add_entities_mock.call_count == 2


async def test_sensor_state_routing(
    hass: HomeAssistant,
    mock_coordinator: MagicMock,
    sample_discovery_payload: dict,
) -> None:
    """Test state updates are routed to correct sensor."""
    from custom_components.azimut_energy.sensor import async_setup_entry

    entry = MagicMock()
    entry.data = {CONF_SERIAL: "ABC123"}
    entry.entry_id = "test_entry"

    hass.data[DOMAIN] = {entry.entry_id: mock_coordinator}

    callbacks = {}
    mock_coordinator.set_discovery_callback.side_effect = lambda cb: callbacks.update(
        {"discovery": cb}
    )
    mock_coordinator.set_state_callback.side_effect = lambda cb: callbacks.update(
        {"state": cb}
    )
    mock_coordinator.set_connection_callback.side_effect = lambda cb: None

    add_entities_mock = MagicMock()
    await async_setup_entry(hass, entry, add_entities_mock)

    # Create sensor via discovery
    callbacks["discovery"](sample_discovery_payload)

    sensor = add_entities_mock.call_args[0][0][0]
    sensor.hass = hass

    # Mock async_write_ha_state
    with patch.object(sensor, "async_write_ha_state"):
        # Send state update
        callbacks["state"]("azen/ABC123/sensor/battery_soc/state", 92.0)

    assert sensor.native_value == 92.0


async def test_sensor_remains_available_on_disconnect(
    hass: HomeAssistant,
    mock_coordinator: MagicMock,
    sample_discovery_payload: dict,
) -> None:
    """Test sensor remains available when connection is lost.

    Sensors should only become unavailable when their expire_after timeout hits,
    not immediately when the MQTT connection drops.
    """
    sensor = AzimutSensor(
        coordinator=mock_coordinator,
        payload=sample_discovery_payload,
        serial="ABC123",
    )
    sensor.hass = hass

    # Set sensor as available
    with patch.object(sensor, "async_write_ha_state"):
        sensor.update_value(50.0)
    assert sensor.available

    # Simulate connection loss - sensor should REMAIN available
    sensor.set_connection_state(False)
    assert sensor.available  # Sensor should still be available

    # Verify connection state is tracked
    assert not sensor._mqtt_connected


async def test_sensor_expiration(
    hass: HomeAssistant,
    mock_coordinator: MagicMock,
    sample_discovery_payload: dict,
) -> None:
    """Test sensor expiration after no updates."""
    sensor = AzimutSensor(
        coordinator=mock_coordinator,
        payload=sample_discovery_payload,
        serial="ABC123",
    )
    sensor.hass = hass
    sensor._mqtt_connected = True

    # Set initial value
    with patch.object(sensor, "async_write_ha_state"):
        sensor.update_value(1000.0)
    assert sensor.available

    # Simulate time passing beyond expiration (300 seconds)
    sensor._last_update = dt_util.utcnow() - timedelta(seconds=301)

    with patch.object(sensor, "async_write_ha_state"):
        sensor._check_expiration(dt_util.utcnow())

    # Sensor should be unavailable
    assert not sensor.available


async def test_sensor_expiration_when_disconnected(
    hass: HomeAssistant,
    mock_coordinator: MagicMock,
    sample_discovery_payload: dict,
) -> None:
    """Test sensor expiration works even when MQTT is disconnected.

    Sensors should become unavailable based on data freshness, not connection state.
    """
    sensor = AzimutSensor(
        coordinator=mock_coordinator,
        payload=sample_discovery_payload,
        serial="ABC123",
    )
    sensor.hass = hass

    # Set initial value
    with patch.object(sensor, "async_write_ha_state"):
        sensor.update_value(1000.0)
    assert sensor.available

    # Simulate connection loss
    sensor.set_connection_state(False)
    assert sensor.available  # Still available after disconnect

    # Simulate time passing beyond expiration (300 seconds)
    sensor._last_update = dt_util.utcnow() - timedelta(seconds=301)

    with patch.object(sensor, "async_write_ha_state"):
        sensor._check_expiration(dt_util.utcnow())

    # Sensor should become unavailable due to expiration, even though disconnected
    assert not sensor.available


async def test_sensor_device_class_mapping(
    hass: HomeAssistant,
    mock_coordinator: MagicMock,
) -> None:
    """Test device class string to enum mapping."""
    from homeassistant.components.sensor import SensorDeviceClass

    payload = {
        "unique_id": "test_power",
        "name": "Test Power",
        "state_topic": "test/state",
        "device_class": "power",
        "device": {"identifiers": ["test"]},
    }

    sensor = AzimutSensor(
        coordinator=mock_coordinator,
        payload=payload,
        serial="TEST",
    )

    assert sensor.device_class == SensorDeviceClass.POWER


async def test_sensor_state_class_mapping(
    hass: HomeAssistant,
    mock_coordinator: MagicMock,
) -> None:
    """Test state class string to enum mapping."""
    from homeassistant.components.sensor import SensorStateClass

    payload = {
        "unique_id": "test_energy",
        "name": "Test Energy",
        "state_topic": "test/state",
        "state_class": "total_increasing",
        "device": {"identifiers": ["test"]},
    }

    sensor = AzimutSensor(
        coordinator=mock_coordinator,
        payload=payload,
        serial="TEST",
    )

    assert sensor.state_class == SensorStateClass.TOTAL_INCREASING


async def test_sensor_missing_unique_id(
    hass: HomeAssistant,
    mock_coordinator: MagicMock,
) -> None:
    """Test discovery payload without unique_id is ignored."""
    from custom_components.azimut_energy.sensor import async_setup_entry

    entry = MagicMock()
    entry.data = {CONF_SERIAL: "ABC123"}
    entry.entry_id = "test_entry"

    hass.data[DOMAIN] = {entry.entry_id: mock_coordinator}

    callbacks = {}
    mock_coordinator.set_discovery_callback.side_effect = lambda cb: callbacks.update(
        {"discovery": cb}
    )
    mock_coordinator.set_state_callback.side_effect = lambda cb: None
    mock_coordinator.set_connection_callback.side_effect = lambda cb: None

    add_entities_mock = MagicMock()
    await async_setup_entry(hass, entry, add_entities_mock)

    # Discovery without unique_id (second call since first creates diagnostic sensors)
    callbacks["discovery"]({"name": "Test", "state_topic": "test"})

    # Should only have diagnostic sensors, not the invalid one
    assert add_entities_mock.call_count == 1


async def test_diagnostic_sensors_created(
    hass: HomeAssistant,
    mock_coordinator: MagicMock,
) -> None:
    """Test that diagnostic sensors are created on setup."""
    from custom_components.azimut_energy.sensor import async_setup_entry

    entry = MagicMock()
    entry.data = {CONF_SERIAL: "ABC123"}
    entry.entry_id = "test_entry"

    hass.data[DOMAIN] = {entry.entry_id: mock_coordinator}

    # Add mqtt_client to coordinator
    mqtt_client = MagicMock()
    mqtt_client.reconnect_count = 2
    mqtt_client.total_messages_received = 150
    mock_coordinator.mqtt_client = mqtt_client

    mock_coordinator.set_discovery_callback.side_effect = lambda cb: None
    mock_coordinator.set_state_callback.side_effect = lambda cb: None
    mock_coordinator.set_connection_callback.side_effect = lambda cb: None

    add_entities_mock = MagicMock()
    await async_setup_entry(hass, entry, add_entities_mock)

    # Verify diagnostic sensors were created
    assert add_entities_mock.call_count == 1
    sensors = add_entities_mock.call_args[0][0]
    assert len(sensors) == 3

    # Check sensor types
    sensor_types = [s._sensor_type for s in sensors]
    assert "reconnect_count" in sensor_types
    assert "total_messages" in sensor_types
    assert "sensor_count" in sensor_types


async def test_diagnostic_sensor_values(
    hass: HomeAssistant,
    mock_coordinator: MagicMock,
) -> None:
    """Test diagnostic sensor values."""
    from custom_components.azimut_energy.sensor import AzimutDiagnosticSensor

    # Setup mqtt_client
    mqtt_client = MagicMock()
    mqtt_client.reconnect_count = 3
    mqtt_client.total_messages_received = 250
    mock_coordinator.mqtt_client = mqtt_client

    # Test reconnect count sensor
    reconnect_sensor = AzimutDiagnosticSensor(
        coordinator=mock_coordinator,
        serial="ABC123",
        sensor_type="reconnect_count",
        name="MQTT Reconnect Count",
        icon="mdi:connection",
    )
    assert reconnect_sensor.native_value == 3

    # Test total messages sensor
    messages_sensor = AzimutDiagnosticSensor(
        coordinator=mock_coordinator,
        serial="ABC123",
        sensor_type="total_messages",
        name="MQTT Messages Received",
        icon="mdi:message-processing",
    )
    assert messages_sensor.native_value == 250

    # Test sensor count sensor
    count_sensor = AzimutDiagnosticSensor(
        coordinator=mock_coordinator,
        serial="ABC123",
        sensor_type="sensor_count",
        name="Discovered Sensors",
        icon="mdi:counter",
    )
    assert count_sensor.native_value == 0

    # Increment sensor count
    count_sensor.increment_sensor_count()
    assert count_sensor.native_value == 1


async def test_diagnostic_sensor_properties(
    hass: HomeAssistant,
    mock_coordinator: MagicMock,
) -> None:
    """Test diagnostic sensor properties."""
    from homeassistant.helpers.entity import EntityCategory

    from custom_components.azimut_energy.sensor import AzimutDiagnosticSensor

    mqtt_client = MagicMock()
    mqtt_client.reconnect_count = 0
    mock_coordinator.mqtt_client = mqtt_client

    sensor = AzimutDiagnosticSensor(
        coordinator=mock_coordinator,
        serial="ABC123",
        sensor_type="reconnect_count",
        name="MQTT Reconnect Count",
        icon="mdi:connection",
    )
    sensor.hass = hass

    # Check properties
    assert sensor.unique_id == "azen_ABC123_reconnect_count"
    assert (
        not hasattr(sensor, "_attr_name") or sensor._attr_name is None
    )  # Name not set when using translation_key
    assert (
        sensor.translation_key == "reconnect_count"
    )  # Translation key provides the name (HA best practice)
    assert sensor.icon == "mdi:connection"
    assert sensor.entity_category == EntityCategory.DIAGNOSTIC
    assert sensor.available is True

    # Check device info
    assert sensor.device_info is not None
    assert (DOMAIN, "azen_ABC123") in sensor.device_info["identifiers"]
    assert sensor.device_info["name"] == "Azen ABC123"


async def test_sensor_count_increments_on_discovery(
    hass: HomeAssistant,
    mock_coordinator: MagicMock,
    sample_discovery_payload: dict,
) -> None:
    """Test sensor count increments when new sensors are discovered."""
    from custom_components.azimut_energy.sensor import async_setup_entry

    entry = MagicMock()
    entry.data = {CONF_SERIAL: "ABC123"}
    entry.entry_id = "test_entry"

    hass.data[DOMAIN] = {entry.entry_id: mock_coordinator}

    # Add mqtt_client
    mqtt_client = MagicMock()
    mqtt_client.reconnect_count = 0
    mqtt_client.total_messages_received = 0
    mock_coordinator.mqtt_client = mqtt_client

    callbacks = {}
    mock_coordinator.set_discovery_callback.side_effect = lambda cb: callbacks.update(
        {"discovery": cb}
    )
    mock_coordinator.set_state_callback.side_effect = lambda cb: None
    mock_coordinator.set_connection_callback.side_effect = lambda cb: None

    add_entities_mock = MagicMock()
    await async_setup_entry(hass, entry, add_entities_mock)

    # Get the sensor count diagnostic sensor
    diagnostic_sensors = add_entities_mock.call_args[0][0]
    sensor_count_diag = next(
        s for s in diagnostic_sensors if s._sensor_type == "sensor_count"
    )

    # Initial count should be 0
    assert sensor_count_diag.native_value == 0

    # Discover a sensor
    callbacks["discovery"](sample_discovery_payload)

    # Count should increment
    assert sensor_count_diag.native_value == 1

    # Discover another sensor
    payload2 = sample_discovery_payload.copy()
    payload2["unique_id"] = "azen_ABC123_battery_voltage"
    callbacks["discovery"](payload2)

    # Count should increment again
    assert sensor_count_diag.native_value == 2


async def test_entity_category_from_discovery(
    hass: HomeAssistant,
    mock_coordinator: MagicMock,
    sample_discovery_payload: dict,
) -> None:
    """Test entity category is properly set from discovery payload."""
    from homeassistant.helpers.entity import EntityCategory

    # Test diagnostic entity category
    diagnostic_payload = sample_discovery_payload.copy()
    diagnostic_payload["entity_category"] = "diagnostic"
    diagnostic_payload["unique_id"] = "azen_ABC123_uptime"
    diagnostic_payload["name"] = "Uptime"

    sensor = AzimutSensor(mock_coordinator, diagnostic_payload, "ABC123")
    assert sensor.entity_category == EntityCategory.DIAGNOSTIC

    # Test config entity category
    config_payload = sample_discovery_payload.copy()
    config_payload["entity_category"] = "config"
    config_payload["unique_id"] = "azen_ABC123_poll_interval"
    config_payload["name"] = "Poll Interval"

    sensor = AzimutSensor(mock_coordinator, config_payload, "ABC123")
    assert sensor.entity_category == EntityCategory.CONFIG

    # Test no entity category (regular sensor)
    regular_payload = sample_discovery_payload.copy()
    sensor = AzimutSensor(mock_coordinator, regular_payload, "ABC123")
    assert sensor.entity_category is None


async def test_translation_key_from_unique_id(
    hass: HomeAssistant,
    mock_coordinator: MagicMock,
    sample_discovery_payload: dict,
) -> None:
    """Test translation_key is extracted from unique_id."""
    # Test battery_soc translation key
    payload = sample_discovery_payload.copy()
    payload["unique_id"] = "azen_365102_battery_soc"
    sensor = AzimutSensor(mock_coordinator, payload, "365102")
    assert sensor.translation_key == "battery_soc"

    # Test grid_power_l1 translation key
    payload["unique_id"] = "azen_365102_grid_power_l1"
    sensor = AzimutSensor(mock_coordinator, payload, "365102")
    assert sensor.translation_key == "grid_power_l1"

    # Test pv_energy translation key
    payload["unique_id"] = "azen_504589_pv_energy"
    sensor = AzimutSensor(mock_coordinator, payload, "504589")
    assert sensor.translation_key == "pv_energy"

    # Test with serial containing leading zeros
    payload["unique_id"] = "azen_007890_battery_power"
    sensor = AzimutSensor(mock_coordinator, payload, "007890")
    assert sensor.translation_key == "battery_power"

    # Test diagnostic sensor translation key
    payload["unique_id"] = "azen_365102_reconnect_count"
    sensor = AzimutSensor(mock_coordinator, payload, "365102")
    assert sensor.translation_key == "reconnect_count"

    # Test no translation key for invalid unique_id format
    payload["unique_id"] = "invalid_format"
    sensor = AzimutSensor(mock_coordinator, payload, "365102")
    assert not hasattr(sensor, "translation_key") or sensor.translation_key is None


async def test_sensor_no_unique_id(
    hass: HomeAssistant,
    mock_coordinator: MagicMock,
    sample_discovery_payload: dict,
) -> None:
    """Test sensor creation without unique_id uses name from payload."""
    payload = sample_discovery_payload.copy()
    del payload["unique_id"]

    sensor = AzimutSensor(mock_coordinator, payload, "365102")
    assert sensor.name == "Battery State of Charge"
    assert (
        not hasattr(sensor, "_attr_translation_key") or sensor.translation_key is None
    )


async def test_diagnostic_sensor_default_value(
    hass: HomeAssistant,
    mock_coordinator: MagicMock,
) -> None:
    """Test diagnostic sensor returns 0 by default."""
    sensor = AzimutDiagnosticSensor(
        coordinator=mock_coordinator,
        serial="365102",
        sensor_type="sensor_count",
        name="Sensor Count",
        icon="mdi:counter",
    )
    assert sensor.native_value == 0


async def test_total_solar_power_created_on_pv_discovery(
    hass: HomeAssistant,
    mock_coordinator: MagicMock,
) -> None:
    """Test total solar power sensor is created when pv_power is discovered."""
    from custom_components.azimut_energy.sensor import async_setup_entry

    entry = MagicMock()
    entry.data = {CONF_SERIAL: "ABC123"}
    entry.entry_id = "test_entry"

    hass.data[DOMAIN] = {entry.entry_id: mock_coordinator}

    mqtt_client = MagicMock()
    mqtt_client.reconnect_count = 0
    mqtt_client.total_messages_received = 0
    mock_coordinator.mqtt_client = mqtt_client

    callbacks = {}
    mock_coordinator.set_discovery_callback.side_effect = lambda cb: callbacks.update(
        {"discovery": cb}
    )
    mock_coordinator.set_state_callback.side_effect = lambda cb: callbacks.update(
        {"state": cb}
    )
    mock_coordinator.set_connection_callback.side_effect = lambda cb: None

    add_entities_mock = MagicMock()
    await async_setup_entry(hass, entry, add_entities_mock)

    # Discover pv_power sensor
    pv_payload = {
        "unique_id": "azen_ABC123_pv_power",
        "name": "PV Power",
        "state_topic": "azen/ABC123/sensor/pv_power/state",
        "unit_of_measurement": "W",
        "device_class": "power",
        "state_class": "measurement",
        "device": {
            "identifiers": ["azen_ABC123"],
            "name": "Azen ABC123",
            "manufacturer": "Azimut",
        },
    }
    callbacks["discovery"](pv_payload)

    # Should create pv_power + total_solar_power
    sensors = add_entities_mock.call_args_list[1][0][0]
    assert len(sensors) == 2
    total_sensor = next(s for s in sensors if isinstance(s, AzimutTotalSolarSensor))
    assert total_sensor.unique_id == "azen_ABC123_total_solar_power"
    assert total_sensor.translation_key == "total_solar_power"


async def test_total_solar_power_created_once(
    hass: HomeAssistant,
    mock_coordinator: MagicMock,
) -> None:
    """Test total solar power sensor is created only once even with both PV and MPPT."""
    from custom_components.azimut_energy.sensor import async_setup_entry

    entry = MagicMock()
    entry.data = {CONF_SERIAL: "ABC123"}
    entry.entry_id = "test_entry"

    hass.data[DOMAIN] = {entry.entry_id: mock_coordinator}

    mqtt_client = MagicMock()
    mqtt_client.reconnect_count = 0
    mqtt_client.total_messages_received = 0
    mock_coordinator.mqtt_client = mqtt_client

    callbacks = {}
    mock_coordinator.set_discovery_callback.side_effect = lambda cb: callbacks.update(
        {"discovery": cb}
    )
    mock_coordinator.set_state_callback.side_effect = lambda cb: callbacks.update(
        {"state": cb}
    )
    mock_coordinator.set_connection_callback.side_effect = lambda cb: None

    add_entities_mock = MagicMock()
    await async_setup_entry(hass, entry, add_entities_mock)

    base_payload = {
        "unit_of_measurement": "W",
        "device_class": "power",
        "state_class": "measurement",
        "device": {
            "identifiers": ["azen_ABC123"],
            "name": "Azen ABC123",
            "manufacturer": "Azimut",
        },
    }

    # Discover pv_power (creates total_solar_power)
    pv_payload = {
        **base_payload,
        "unique_id": "azen_ABC123_pv_power",
        "name": "PV Power",
        "state_topic": "azen/ABC123/sensor/pv_power/state",
    }
    callbacks["discovery"](pv_payload)

    # Discover mppt_power (total_solar_power already exists)
    mppt_payload = {
        **base_payload,
        "unique_id": "azen_ABC123_mppt_power",
        "name": "MPPT Power",
        "state_topic": "azen/ABC123/sensor/mppt_power/state",
    }
    callbacks["discovery"](mppt_payload)

    # First discovery creates pv_power + total_solar_power (2 sensors)
    first_call_sensors = add_entities_mock.call_args_list[1][0][0]
    assert len(first_call_sensors) == 2

    # Second discovery creates only mppt_power (1 sensor, no duplicate total)
    second_call_sensors = add_entities_mock.call_args_list[2][0][0]
    assert len(second_call_sensors) == 1
    assert second_call_sensors[0].unique_id == "azen_ABC123_mppt_power"


async def test_total_solar_power_sums_sources(
    hass: HomeAssistant,
    mock_coordinator: MagicMock,
) -> None:
    """Test total solar power sensor sums PV and MPPT values."""
    from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass

    total_sensor = AzimutTotalSolarSensor(
        serial="ABC123",
        sensor_type="total_solar_power",
        unit="W",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        device_info=None,
    )
    total_sensor.hass = hass

    # Initially unavailable
    assert not total_sensor.available
    assert total_sensor.native_value is None

    # Update pv_power
    with patch.object(total_sensor, "async_write_ha_state"):
        total_sensor.update_source("pv_power", 1500.0)
    assert total_sensor.native_value == 1500.0
    assert total_sensor.available

    # Update mppt_power
    with patch.object(total_sensor, "async_write_ha_state"):
        total_sensor.update_source("mppt_power", 800.5)
    assert total_sensor.native_value == 2300.5

    # Update pv_power again
    with patch.object(total_sensor, "async_write_ha_state"):
        total_sensor.update_source("pv_power", 1200.0)
    assert total_sensor.native_value == 2000.5


async def test_total_solar_energy_created_on_energy_discovery(
    hass: HomeAssistant,
    mock_coordinator: MagicMock,
) -> None:
    """Test total solar energy sensor is created when energy sources are discovered."""
    from custom_components.azimut_energy.sensor import async_setup_entry

    entry = MagicMock()
    entry.data = {CONF_SERIAL: "ABC123"}
    entry.entry_id = "test_entry"

    hass.data[DOMAIN] = {entry.entry_id: mock_coordinator}

    mqtt_client = MagicMock()
    mqtt_client.reconnect_count = 0
    mqtt_client.total_messages_received = 0
    mock_coordinator.mqtt_client = mqtt_client

    callbacks = {}
    mock_coordinator.set_discovery_callback.side_effect = lambda cb: callbacks.update(
        {"discovery": cb}
    )
    mock_coordinator.set_state_callback.side_effect = lambda cb: callbacks.update(
        {"state": cb}
    )
    mock_coordinator.set_connection_callback.side_effect = lambda cb: None

    add_entities_mock = MagicMock()
    await async_setup_entry(hass, entry, add_entities_mock)

    # Discover mppt_energy sensor
    energy_payload = {
        "unique_id": "azen_ABC123_mppt_energy",
        "name": "MPPT Energy",
        "state_topic": "azen/ABC123/sensor/mppt_energy/state",
        "unit_of_measurement": "kWh",
        "device_class": "energy",
        "state_class": "total_increasing",
        "device": {
            "identifiers": ["azen_ABC123"],
            "name": "Azen ABC123",
            "manufacturer": "Azimut",
        },
    }
    callbacks["discovery"](energy_payload)

    sensors = add_entities_mock.call_args_list[1][0][0]
    assert len(sensors) == 2
    total_sensor = next(s for s in sensors if isinstance(s, AzimutTotalSolarSensor))
    assert total_sensor.unique_id == "azen_ABC123_total_solar_energy"
    assert total_sensor.translation_key == "total_solar_energy"


async def test_total_solar_updated_via_state_callback(
    hass: HomeAssistant,
    mock_coordinator: MagicMock,
) -> None:
    """Test total solar sensor is updated when state updates arrive."""
    from custom_components.azimut_energy.sensor import async_setup_entry

    entry = MagicMock()
    entry.data = {CONF_SERIAL: "ABC123"}
    entry.entry_id = "test_entry"

    hass.data[DOMAIN] = {entry.entry_id: mock_coordinator}

    mqtt_client = MagicMock()
    mqtt_client.reconnect_count = 0
    mqtt_client.total_messages_received = 0
    mock_coordinator.mqtt_client = mqtt_client

    callbacks = {}
    mock_coordinator.set_discovery_callback.side_effect = lambda cb: callbacks.update(
        {"discovery": cb}
    )
    mock_coordinator.set_state_callback.side_effect = lambda cb: callbacks.update(
        {"state": cb}
    )
    mock_coordinator.set_connection_callback.side_effect = lambda cb: None

    add_entities_mock = MagicMock()
    await async_setup_entry(hass, entry, add_entities_mock)

    # Discover pv_power
    pv_payload = {
        "unique_id": "azen_ABC123_pv_power",
        "name": "PV Power",
        "state_topic": "azen/ABC123/sensor/pv_power/state",
        "unit_of_measurement": "W",
        "device_class": "power",
        "state_class": "measurement",
        "device": {
            "identifiers": ["azen_ABC123"],
            "name": "Azen ABC123",
            "manufacturer": "Azimut",
        },
    }
    callbacks["discovery"](pv_payload)

    # Get the sensors
    created_sensors = add_entities_mock.call_args_list[1][0][0]
    pv_sensor = next(s for s in created_sensors if isinstance(s, AzimutSensor))
    total_sensor = next(
        s for s in created_sensors if isinstance(s, AzimutTotalSolarSensor)
    )
    pv_sensor.hass = hass
    total_sensor.hass = hass

    # Send state update via callback
    with (
        patch.object(pv_sensor, "async_write_ha_state"),
        patch.object(total_sensor, "async_write_ha_state"),
    ):
        callbacks["state"]("azen/ABC123/sensor/pv_power/state", 2000.0)

    assert pv_sensor.native_value == 2000.0
    assert total_sensor.native_value == 2000.0


@pytest.fixture
def intent_discovery_payload(sample_discovery_payload: dict) -> dict:
    """Discovery payload of an enum text sensor, as homeassistant-mqtt sends it."""
    return {
        "unique_id": "azen_ABC123_smart_charging_intent",
        "name": "Smart Charging Intent",
        "state_topic": "azen/ABC123/sensor/smart_charging_intent/state",
        "device_class": "enum",
        "options": [
            "none",
            "self_consumption",
            "pre_charge",
            "anti_trip",
            "standby",
            "abr",
            "battery_care",
        ],
        "icon": "mdi:battery-sync",
        "expire_after": 3600,
        "device": sample_discovery_payload["device"],
    }


async def test_enum_sensor_from_discovery(
    hass: HomeAssistant,
    mock_coordinator: MagicMock,
    intent_discovery_payload: dict,
) -> None:
    """An enum sensor takes its options from discovery and a text state."""
    from homeassistant.components.sensor import SensorDeviceClass

    sensor = AzimutSensor(
        coordinator=mock_coordinator,
        payload=intent_discovery_payload,
        serial="ABC123",
    )
    sensor.hass = hass

    assert sensor.device_class == SensorDeviceClass.ENUM
    assert sensor.options == intent_discovery_payload["options"]
    assert sensor.translation_key == "smart_charging_intent"

    with patch.object(sensor, "async_write_ha_state"):
        sensor.update_value("pre_charge")

    assert sensor.native_value == "pre_charge"
    assert sensor.available


async def test_enum_sensor_ignores_state_outside_options(
    hass: HomeAssistant,
    mock_coordinator: MagicMock,
    intent_discovery_payload: dict,
) -> None:
    """Home Assistant rejects an enum state outside the options: never write one."""
    sensor = AzimutSensor(
        coordinator=mock_coordinator,
        payload=intent_discovery_payload,
        serial="ABC123",
    )
    sensor.hass = hass

    with patch.object(sensor, "async_write_ha_state") as write:
        sensor.update_value("standby")
        sensor.update_value("discharge")
        sensor.update_value(42.0)

    assert sensor.native_value == "standby"
    assert write.call_count == 1


async def test_numeric_sensor_ignores_text_state(
    hass: HomeAssistant,
    mock_coordinator: MagicMock,
    sample_discovery_payload: dict,
) -> None:
    """A sensor with a unit only takes numbers."""
    sensor = AzimutSensor(
        coordinator=mock_coordinator,
        payload=sample_discovery_payload,
        serial="ABC123",
    )
    sensor.hass = hass

    with patch.object(sensor, "async_write_ha_state") as write:
        sensor.update_value("pre_charge")

    assert sensor.native_value is None
    assert not sensor.available
    write.assert_not_called()


async def test_text_state_reaches_enum_sensor_through_setup(
    hass: HomeAssistant,
    mock_coordinator: MagicMock,
    intent_discovery_payload: dict,
) -> None:
    """A text state is routed to the enum sensor and skips the solar totals."""
    from custom_components.azimut_energy.sensor import async_setup_entry

    entry = MagicMock()
    entry.data = {CONF_SERIAL: "ABC123"}
    entry.entry_id = "test_entry"
    hass.data[DOMAIN] = {entry.entry_id: mock_coordinator}

    mqtt_client = MagicMock()
    mqtt_client.reconnect_count = 0
    mqtt_client.total_messages_received = 0
    mock_coordinator.mqtt_client = mqtt_client

    callbacks = {}
    mock_coordinator.set_discovery_callback.side_effect = lambda cb: callbacks.update(
        {"discovery": cb}
    )
    mock_coordinator.set_state_callback.side_effect = lambda cb: callbacks.update(
        {"state": cb}
    )
    mock_coordinator.set_connection_callback.side_effect = lambda cb: None

    add_entities_mock = MagicMock()
    await async_setup_entry(hass, entry, add_entities_mock)

    callbacks["discovery"](intent_discovery_payload)
    sensor = add_entities_mock.call_args_list[-1][0][0][0]

    with patch.object(sensor, "async_write_ha_state"):
        callbacks["state"](intent_discovery_payload["state_topic"], "anti_trip")

    assert sensor.native_value == "anti_trip"


def test_intent_translations_cover_every_option(intent_discovery_payload: dict) -> None:
    """Every enum option has a label in every language."""
    import json
    from pathlib import Path

    base = Path(__file__).parent.parent / "custom_components" / "azimut_energy"
    files = [base / "strings.json", *sorted((base / "translations").glob("*.json"))]
    for path in files:
        data = json.loads(path.read_text(encoding="utf-8"))
        entry = data["entity"]["sensor"]["smart_charging_intent"]
        assert entry["name"], path.name
        assert set(entry["state"]) == set(
            intent_discovery_payload["options"]
        ), path.name


async def test_diagnostic_sensor_timer_cancelled_on_remove(
    hass: HomeAssistant,
    mock_coordinator: MagicMock,
) -> None:
    """Test the periodic stats timer is cancelled when the entity is removed."""
    from custom_components.azimut_energy.sensor import AzimutDiagnosticSensor

    mock_coordinator.mqtt_client = MagicMock(reconnect_count=0)
    sensor = AzimutDiagnosticSensor(
        coordinator=mock_coordinator,
        serial="ABC123",
        sensor_type="reconnect_count",
        name="MQTT Reconnect Count",
        icon="mdi:connection",
    )
    sensor.hass = hass
    sensor.entity_id = "sensor.azen_abc123_reconnect_count"
    unsub = MagicMock()

    with patch(
        "custom_components.azimut_energy.sensor.async_track_time_interval",
        return_value=unsub,
    ):
        await sensor.async_added_to_hass()

    unsub.assert_not_called()
    await sensor.async_remove()
    unsub.assert_called_once()


_BATTERY_FLOW_IDS = [
    f"battery_{flow}_{kind}"
    for kind in ("power", "energy")
    for flow in (
        "charge_from_grid",
        "charge_from_solar",
        "discharge_to_home",
        "discharge_to_grid",
    )
]


def _discovery_payload(
    sensor_id: str, unit: str, device_class: str, state_class: str
) -> dict:
    """Discovery payload as the Azen device publishes it."""
    return {
        "unique_id": f"azen_504589_{sensor_id}",
        "name": sensor_id,
        "state_topic": f"azen/504589/sensor/{sensor_id}/state",
        "unit_of_measurement": unit,
        "device_class": device_class,
        "state_class": state_class,
        "device": {"identifiers": ["azen_504589"]},
    }


@pytest.mark.parametrize(
    ("sensor_id", "unit", "device_class", "state_class"),
    [
        *[
            (sensor_id, "W", "power", "measurement")
            for sensor_id in _BATTERY_FLOW_IDS
            if sensor_id.endswith("_power")
        ],
        *[
            (sensor_id, "kWh", "energy", "total_increasing")
            for sensor_id in _BATTERY_FLOW_IDS
            if sensor_id.endswith("_energy")
        ],
        ("battery_capacity_kwh", "kWh", "energy_storage", "measurement"),
    ],
)
async def test_battery_flow_and_capacity_sensors(
    hass: HomeAssistant,
    mock_coordinator: MagicMock,
    sensor_id: str,
    unit: str,
    device_class: str,
    state_class: str,
) -> None:
    """The battery flow and kWh capacity sensors map to Energy dashboard classes."""
    from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass

    payload = _discovery_payload(sensor_id, unit, device_class, state_class)
    sensor = AzimutSensor(mock_coordinator, payload, "504589")

    assert sensor.translation_key == sensor_id
    assert sensor.device_class == SensorDeviceClass(device_class)
    assert sensor.state_class == SensorStateClass(state_class)
    assert sensor.native_unit_of_measurement == unit

    with patch.object(sensor, "async_write_ha_state"):
        sensor.update_value(12.5)
    assert sensor.native_value == 12.5


def _translation_files() -> list:
    from pathlib import Path

    base = Path(__file__).parent.parent / "custom_components" / "azimut_energy"
    return [base / "strings.json", *sorted((base / "translations").glob("*.json"))]


def _sensor_names(path) -> dict[str, str]:
    import json

    data = json.loads(path.read_text(encoding="utf-8"))
    return {key: entry["name"] for key, entry in data["entity"]["sensor"].items()}


def test_new_battery_sensor_ids_are_translated() -> None:
    """The battery flow and kWh capacity ids have a name in every language."""
    for path in _translation_files():
        names = _sensor_names(path)
        for sensor_id in [*_BATTERY_FLOW_IDS, "battery_capacity_kwh"]:
            assert names.get(sensor_id), f"{path.name}: {sensor_id}"


def test_every_sensor_id_translated_in_every_language() -> None:
    """Every sensor id in strings.json has a name in each translation file."""
    files = _translation_files()
    expected = set(_sensor_names(files[0]))
    languages = {path.stem for path in files[1:]}
    assert {"en", "fr", "nl", "de"} <= languages

    for path in files[1:]:
        names = _sensor_names(path)
        assert set(names) == expected, path.name
        assert all(names.values()), path.name
