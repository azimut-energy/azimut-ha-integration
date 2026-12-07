"""Test the Azimut Energy setting entities (number and switch platforms)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import aiomqtt
import pytest
from homeassistant.const import (
    ATTR_ENTITY_ID,
    CONF_HOST,
    STATE_OFF,
    STATE_ON,
    STATE_UNKNOWN,
    EntityCategory,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.azimut_energy.const import CONF_SERIAL, DOMAIN
from custom_components.azimut_energy.mqtt_client import MQTTNotConnectedError

SERIAL = "504589"
DEVICE = {
    "identifiers": [f"azen_{SERIAL}"],
    "name": f"Azen {SERIAL}",
    "manufacturer": "Azimut",
    "model": "Azen Energy System",
}

SOC_MIN_DISCOVERY = {
    "unique_id": f"azen_{SERIAL}_soc_min",
    "name": "Energy reserve",
    "state_topic": f"azen/{SERIAL}/number/soc_min/state",
    "command_topic": f"azen/{SERIAL}/command/soc_min/set",
    "min": 10,
    "max": 100,
    "step": 5,
    "mode": "slider",
    "unit_of_measurement": "%",
    "entity_category": "config",
    "icon": "mdi:battery-lock",
    "device": DEVICE,
}


def switch_discovery(object_id: str) -> dict[str, Any]:
    """Return the switch discovery payload the box publishes for object_id."""
    return {
        "unique_id": f"azen_{SERIAL}_{object_id}",
        "name": object_id,
        "state_topic": f"azen/{SERIAL}/switch/{object_id}/state",
        "command_topic": f"azen/{SERIAL}/command/{object_id}/set",
        "payload_on": "ON",
        "payload_off": "OFF",
        "state_on": "ON",
        "state_off": "OFF",
        "entity_category": "config",
        "icon": "mdi:toggle-switch",
        "device": DEVICE,
    }


class Box:
    """The device side of the MQTT client mock: feeds discovery and state."""

    def __init__(self, client: MagicMock) -> None:
        """Capture the callbacks the coordinator registered on the client."""
        self.client = client

        def registered(name: str) -> Callable[..., None]:
            return getattr(client, name).call_args[0][0]

        self.number_discovery = registered("set_number_discovery_callback")
        self.number_state = registered("set_number_state_callback")
        self.switch_discovery = registered("set_switch_discovery_callback")
        self.switch_state = registered("set_switch_state_callback")


@pytest.fixture
async def box(hass: HomeAssistant, mock_mqtt_client: MagicMock) -> Box:
    """Set up the integration with every platform against a mocked client."""
    mock_mqtt_client.publish = AsyncMock()
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: "192.168.1.100", CONF_SERIAL: SERIAL},
        unique_id=f"azimut_energy_{SERIAL}",
    )
    entry.add_to_hass(hass)
    with patch(
        "custom_components.azimut_energy.AzimutMQTTClient",
        return_value=mock_mqtt_client,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    return Box(mock_mqtt_client)


def entity_id_for(hass: HomeAssistant, platform: str, object_id: str) -> str:
    """Return the entity_id registered for a setting's unique_id."""
    entity_id = er.async_get(hass).async_get_entity_id(
        platform, DOMAIN, f"azen_{SERIAL}_{object_id}"
    )
    assert entity_id is not None
    return entity_id


async def test_number_discovery_creates_entity(hass: HomeAssistant, box: Box) -> None:
    """Discovery creates the number with the device's bounds, step and mode."""
    box.number_discovery(SOC_MIN_DISCOVERY)
    await hass.async_block_till_done()

    entity_id = entity_id_for(hass, "number", "soc_min")
    entry = er.async_get(hass).async_get(entity_id)
    assert entry.entity_category == EntityCategory.CONFIG
    assert entry.translation_key == "soc_min"

    # No value until the device publishes one
    state = hass.states.get(entity_id)
    assert state.state == STATE_UNKNOWN

    box.number_state(SOC_MIN_DISCOVERY["state_topic"], 30.0)
    await hass.async_block_till_done()

    state = hass.states.get(entity_id)
    assert float(state.state) == 30
    assert state.attributes["min"] == 10
    assert state.attributes["max"] == 100
    assert state.attributes["step"] == 5
    assert state.attributes["mode"] == "slider"
    assert state.attributes["unit_of_measurement"] == "%"
    assert state.attributes["friendly_name"] == f"Azen {SERIAL} Energy reserve"


async def test_number_duplicate_discovery(hass: HomeAssistant, box: Box) -> None:
    """A retained discovery received again does not create a second entity."""
    box.number_discovery(SOC_MIN_DISCOVERY)
    box.number_discovery(SOC_MIN_DISCOVERY)
    await hass.async_block_till_done()

    assert len(hass.states.async_entity_ids("number")) == 1


async def test_number_command_waits_for_device(hass: HomeAssistant, box: Box) -> None:
    """Setting a value publishes it and keeps the old value until confirmed."""
    box.number_discovery(SOC_MIN_DISCOVERY)
    box.number_state(SOC_MIN_DISCOVERY["state_topic"], 30.0)
    await hass.async_block_till_done()
    entity_id = entity_id_for(hass, "number", "soc_min")

    await hass.services.async_call(
        "number",
        "set_value",
        {ATTR_ENTITY_ID: entity_id, "value": 45},
        blocking=True,
    )

    box.client.publish.assert_awaited_once_with(
        f"azen/{SERIAL}/command/soc_min/set", "45"
    )
    # Not optimistic: still the old value
    assert float(hass.states.get(entity_id).state) == 30

    box.number_state(SOC_MIN_DISCOVERY["state_topic"], 45.0)
    await hass.async_block_till_done()
    assert float(hass.states.get(entity_id).state) == 45


async def test_number_out_of_range_not_sent(hass: HomeAssistant, box: Box) -> None:
    """Home Assistant rejects a value outside the discovered bounds."""
    box.number_discovery(SOC_MIN_DISCOVERY)
    box.number_state(SOC_MIN_DISCOVERY["state_topic"], 30.0)
    await hass.async_block_till_done()

    # ServiceValidationError on current Home Assistant, ValueError on older ones
    with pytest.raises((HomeAssistantError, ValueError)):
        await hass.services.async_call(
            "number",
            "set_value",
            {ATTR_ENTITY_ID: entity_id_for(hass, "number", "soc_min"), "value": 5},
            blocking=True,
        )
    box.client.publish.assert_not_awaited()


async def test_state_before_discovery_is_kept(hass: HomeAssistant, box: Box) -> None:
    """A state that arrives before its discovery is applied on creation."""
    box.number_state(SOC_MIN_DISCOVERY["state_topic"], 20.0)
    box.number_discovery(SOC_MIN_DISCOVERY)
    await hass.async_block_till_done()

    assert float(hass.states.get(entity_id_for(hass, "number", "soc_min")).state) == 20


@pytest.mark.parametrize(
    ("object_id", "name"),
    [
        ("abr", "Automatic reserve"),
        ("smart_charging", "Smart Charging"),
        ("anti_tripping", "Anti-tripping"),
        ("led", "LED Strip"),
    ],
)
async def test_switch_discovery_and_state(
    hass: HomeAssistant, box: Box, object_id: str, name: str
) -> None:
    """Discovery creates each switch; its state comes from the state topic."""
    discovery = switch_discovery(object_id)
    box.switch_discovery(discovery)
    await hass.async_block_till_done()

    entity_id = entity_id_for(hass, "switch", object_id)
    assert er.async_get(hass).async_get(entity_id).entity_category == (
        EntityCategory.CONFIG
    )
    assert hass.states.get(entity_id).state == STATE_UNKNOWN

    box.switch_state(discovery["state_topic"], "ON")
    await hass.async_block_till_done()
    state = hass.states.get(entity_id)
    assert state.state == STATE_ON
    assert state.attributes["friendly_name"] == f"Azen {SERIAL} {name}"

    box.switch_state(discovery["state_topic"], "OFF")
    await hass.async_block_till_done()
    assert hass.states.get(entity_id).state == STATE_OFF

    # Anything but state_on / state_off is ignored
    box.switch_state(discovery["state_topic"], "maybe")
    await hass.async_block_till_done()
    assert hass.states.get(entity_id).state == STATE_OFF


async def test_switch_commands_wait_for_device(hass: HomeAssistant, box: Box) -> None:
    """Turning on/off publishes payload_on/off; the state follows the device."""
    discovery = switch_discovery("smart_charging")
    box.switch_discovery(discovery)
    box.switch_state(discovery["state_topic"], "OFF")
    await hass.async_block_till_done()
    entity_id = entity_id_for(hass, "switch", "smart_charging")

    await hass.services.async_call(
        "switch", "turn_on", {ATTR_ENTITY_ID: entity_id}, blocking=True
    )
    box.client.publish.assert_awaited_once_with(
        f"azen/{SERIAL}/command/smart_charging/set", "ON"
    )
    assert hass.states.get(entity_id).state == STATE_OFF

    box.switch_state(discovery["state_topic"], "ON")
    await hass.async_block_till_done()
    assert hass.states.get(entity_id).state == STATE_ON

    box.client.publish.reset_mock()
    await hass.services.async_call(
        "switch", "turn_off", {ATTR_ENTITY_ID: entity_id}, blocking=True
    )
    box.client.publish.assert_awaited_once_with(
        f"azen/{SERIAL}/command/smart_charging/set", "OFF"
    )
    assert hass.states.get(entity_id).state == STATE_ON


async def test_switch_custom_payloads(hass: HomeAssistant, box: Box) -> None:
    """payload_on/off and state_on/off are taken from discovery."""
    discovery = switch_discovery("led") | {
        "payload_on": "enable",
        "payload_off": "disable",
        "state_on": "enabled",
        "state_off": "disabled",
    }
    box.switch_discovery(discovery)
    box.switch_state(discovery["state_topic"], "enabled")
    await hass.async_block_till_done()
    entity_id = entity_id_for(hass, "switch", "led")
    assert hass.states.get(entity_id).state == STATE_ON

    await hass.services.async_call(
        "switch", "turn_off", {ATTR_ENTITY_ID: entity_id}, blocking=True
    )
    box.client.publish.assert_awaited_once_with(
        f"azen/{SERIAL}/command/led/set", "disable"
    )


async def test_command_while_disconnected_raises(hass: HomeAssistant, box: Box) -> None:
    """A command while the broker is unreachable fails and changes nothing."""
    discovery = switch_discovery("abr")
    box.switch_discovery(discovery)
    box.switch_state(discovery["state_topic"], "ON")
    box.number_discovery(SOC_MIN_DISCOVERY)
    box.number_state(SOC_MIN_DISCOVERY["state_topic"], 30.0)
    await hass.async_block_till_done()
    box.client.publish.side_effect = MQTTNotConnectedError("down")

    with pytest.raises(HomeAssistantError) as err:
        await hass.services.async_call(
            "switch",
            "turn_off",
            {ATTR_ENTITY_ID: entity_id_for(hass, "switch", "abr")},
            blocking=True,
        )
    assert err.value.translation_key == "not_connected"

    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            "number",
            "set_value",
            {ATTR_ENTITY_ID: entity_id_for(hass, "number", "soc_min"), "value": 50},
            blocking=True,
        )

    assert hass.states.get(entity_id_for(hass, "switch", "abr")).state == STATE_ON
    assert float(hass.states.get(entity_id_for(hass, "number", "soc_min")).state) == 30


async def test_command_publish_error_raises(hass: HomeAssistant, box: Box) -> None:
    """A failed publish surfaces as a Home Assistant error."""
    discovery = switch_discovery("anti_tripping")
    box.switch_discovery(discovery)
    box.switch_state(discovery["state_topic"], "OFF")
    await hass.async_block_till_done()
    box.client.publish.side_effect = aiomqtt.MqttError("broken pipe")

    with pytest.raises(HomeAssistantError) as err:
        await hass.services.async_call(
            "switch",
            "turn_on",
            {ATTR_ENTITY_ID: entity_id_for(hass, "switch", "anti_tripping")},
            blocking=True,
        )
    assert err.value.translation_key == "publish_failed"


async def test_discovery_without_command_topic_ignored(
    hass: HomeAssistant, box: Box
) -> None:
    """A setting the integration cannot command is not created."""
    discovery = switch_discovery("abr")
    del discovery["command_topic"]
    box.switch_discovery(discovery)
    await hass.async_block_till_done()

    assert hass.states.async_entity_ids("switch") == []


async def test_switch_without_state_can_be_set(hass: HomeAssistant, box: Box) -> None:
    """A setting the box never stored is unknown, and a command still goes out."""
    discovery = switch_discovery("led")
    box.switch_discovery(discovery)
    await hass.async_block_till_done()
    entity_id = entity_id_for(hass, "switch", "led")
    assert hass.states.get(entity_id).state == STATE_UNKNOWN

    await hass.services.async_call(
        "switch", "turn_on", {ATTR_ENTITY_ID: entity_id}, blocking=True
    )
    box.client.publish.assert_awaited_once_with(f"azen/{SERIAL}/command/led/set", "ON")
