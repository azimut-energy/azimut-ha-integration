"""Number platform for the Azimut Energy integration (battery settings)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.components.number import (
    DEFAULT_MAX_VALUE,
    DEFAULT_MIN_VALUE,
    DEFAULT_STEP,
    NumberEntity,
    NumberMode,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import CONF_SERIAL, DOMAIN
from .entity import AzimutSettingEntity, setting_callbacks
from .types import NumberDiscoveryPayload

if TYPE_CHECKING:
    from . import AzimutMQTTCoordinator


def _format_number(value: float) -> str:
    """Format a command value: "30" for whole numbers, "30.5" otherwise."""
    return str(int(value)) if float(value).is_integer() else str(value)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Azimut number settings from config entry."""
    coordinator: AzimutMQTTCoordinator = hass.data[DOMAIN][entry.entry_id]
    serial = entry.data.get(CONF_SERIAL, "")

    handle_discovery, handle_state = setting_callbacks(
        lambda payload: AzimutNumber(coordinator, payload, serial),
        lambda entity: async_add_entities([entity]),
    )
    coordinator.set_number_discovery_callback(handle_discovery)
    coordinator.set_number_state_callback(handle_state)


class AzimutNumber(AzimutSettingEntity[float], NumberEntity):
    """Number setting (e.g. minimum charge level) created from MQTT discovery."""

    def __init__(
        self,
        coordinator: AzimutMQTTCoordinator,
        payload: NumberDiscoveryPayload,
        serial: str,
    ) -> None:
        """Initialize the number from its discovery payload."""
        super().__init__(coordinator, payload, serial)
        # Bounds and step come from the device; Home Assistant's defaults
        # only apply if the payload leaves them out.
        self._attr_native_min_value = float(payload.get("min", DEFAULT_MIN_VALUE))
        self._attr_native_max_value = float(payload.get("max", DEFAULT_MAX_VALUE))
        self._attr_native_step = float(payload.get("step", DEFAULT_STEP))
        self._attr_native_unit_of_measurement = payload.get("unit_of_measurement")
        try:
            self._attr_mode = NumberMode(payload.get("mode", NumberMode.AUTO))
        except ValueError:
            self._attr_mode = NumberMode.AUTO
        self._attr_native_value: float | None = None

    def _apply_state(self, value: float) -> bool:
        """Store the value published by the device."""
        self._attr_native_value = value
        return True

    async def async_set_native_value(self, value: float) -> None:
        """Send the new value; the state follows when the device confirms it."""
        await self._async_send_command(_format_number(value))
