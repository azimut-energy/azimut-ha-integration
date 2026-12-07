"""Switch platform for the Azimut Energy integration (battery settings)."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import CONF_SERIAL, DOMAIN
from .entity import AzimutSettingEntity, setting_callbacks
from .types import SwitchDiscoveryPayload

if TYPE_CHECKING:
    from . import AzimutMQTTCoordinator

_LOGGER = logging.getLogger(__name__)

# Home Assistant MQTT switch defaults: state_on / state_off fall back to
# payload_on / payload_off.
DEFAULT_PAYLOAD_ON = "ON"
DEFAULT_PAYLOAD_OFF = "OFF"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Azimut switch settings from config entry."""
    coordinator: AzimutMQTTCoordinator = hass.data[DOMAIN][entry.entry_id]
    serial = entry.data.get(CONF_SERIAL, "")

    handle_discovery, handle_state = setting_callbacks(
        lambda payload: AzimutSwitch(coordinator, payload, serial),
        lambda entity: async_add_entities([entity]),
    )
    coordinator.set_switch_discovery_callback(handle_discovery)
    coordinator.set_switch_state_callback(handle_state)


class AzimutSwitch(AzimutSettingEntity[str], SwitchEntity):
    """Switch setting (e.g. smart charging) created from MQTT discovery."""

    def __init__(
        self,
        coordinator: AzimutMQTTCoordinator,
        payload: SwitchDiscoveryPayload,
        serial: str,
    ) -> None:
        """Initialize the switch from its discovery payload."""
        super().__init__(coordinator, payload, serial)
        self._payload_on = payload.get("payload_on", DEFAULT_PAYLOAD_ON)
        self._payload_off = payload.get("payload_off", DEFAULT_PAYLOAD_OFF)
        self._state_on = payload.get("state_on", self._payload_on)
        self._state_off = payload.get("state_off", self._payload_off)
        self._attr_is_on: bool | None = None

    def _apply_state(self, value: str) -> bool:
        """Store the state published by the device (state_on / state_off)."""
        if value == self._state_on:
            self._attr_is_on = True
        elif value == self._state_off:
            self._attr_is_on = False
        else:
            _LOGGER.debug("Ignoring switch state %r for %s", value, self.unique_id)
            return False
        return True

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Send payload_on; the state follows when the device confirms it."""
        await self._async_send_command(self._payload_on)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Send payload_off; the state follows when the device confirms it."""
        await self._async_send_command(self._payload_off)
