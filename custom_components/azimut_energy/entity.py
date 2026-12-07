"""Shared base for the Azimut setting entities (number, switch).

Settings are discovered over MQTT like the sensors, but they also take
commands. They are never optimistic: a command is published to the
discovery's command_topic and the entity keeps its value until the device
publishes the new state on the state_topic. The device republishes the
current state when it rejects a command, so the entity snaps back.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import TYPE_CHECKING, Generic, TypeVar

from homeassistant.core import callback
from homeassistant.helpers.entity import DeviceInfo, Entity, EntityCategory

from .const import DOMAIN
from .types import SettingDiscoveryPayload

if TYPE_CHECKING:
    from . import AzimutMQTTCoordinator

_LOGGER = logging.getLogger(__name__)

# Setting ids that have a translated name in strings.json. A setting the
# device adds later keeps the name from its discovery payload until it is
# translated here.
SETTING_TRANSLATION_KEYS = frozenset(
    {"soc_min", "abr", "smart_charging", "anti_tripping", "led"}
)

ENTITY_CATEGORY_MAP: dict[str, EntityCategory] = {
    "config": EntityCategory.CONFIG,
    "diagnostic": EntityCategory.DIAGNOSTIC,
}

PayloadT = TypeVar("PayloadT", bound=SettingDiscoveryPayload)
ValueT = TypeVar("ValueT")


class AzimutSettingEntity(Entity, Generic[ValueT]):
    """Setting entity created from MQTT discovery, driven by its state topic."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(
        self,
        coordinator: AzimutMQTTCoordinator,
        payload: SettingDiscoveryPayload,
        serial: str,
    ) -> None:
        """Initialize the common attributes from a discovery payload."""
        self._coordinator = coordinator
        self._serial = serial
        self._attr_unique_id = payload["unique_id"]
        self._state_topic = payload["state_topic"]
        self._command_topic = payload["command_topic"]

        # unique_id is azen_{serial}_{setting_id}, as for the sensors
        prefix = f"azen_{serial}_"
        setting_id = (
            self._attr_unique_id[len(prefix) :]
            if self._attr_unique_id.startswith(prefix)
            else ""
        )
        if setting_id in SETTING_TRANSLATION_KEYS:
            self._attr_translation_key = setting_id
        else:
            self._attr_name = payload.get("name") or setting_id or None

        self._attr_icon = payload.get("icon")
        entity_category = payload.get("entity_category")
        if entity_category in ENTITY_CATEGORY_MAP:
            self._attr_entity_category = ENTITY_CATEGORY_MAP[entity_category]

        device = payload.get("device", {})
        identifiers = device.get("identifiers") or [f"azen_{serial}"]
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, identifiers[0])},
            name=device.get("name", f"Azen {serial}"),
            manufacturer=device.get("manufacturer", "Azimut"),
            model=device.get("model", "Azen Energy System"),
            sw_version=device.get("sw_version"),
        )

        # Available with an unknown value until the device publishes one: a
        # setting the box has never stored (no Smart Charging or LED key yet)
        # has no state, and the first command is what creates it.

    @property
    def state_topic(self) -> str:
        """Return the state topic for this setting."""
        return self._state_topic

    @callback
    def update_state(self, value: ValueT) -> None:
        """Apply a state published by the device."""
        if not self._apply_state(value):
            return
        # The entity may not be added yet: Home Assistant writes the state
        # when it adds it.
        if self.hass is not None:
            self.async_write_ha_state()

    def _apply_state(self, value: ValueT) -> bool:
        """Store a published state; return False to ignore it."""
        raise NotImplementedError

    async def _async_send_command(self, payload: str) -> None:
        """Publish a command. The state changes only when the device confirms."""
        await self._coordinator.async_publish(self._command_topic, payload)


def setting_callbacks(
    create_entity: Callable[[PayloadT], AzimutSettingEntity[ValueT]],
    add_entity: Callable[[AzimutSettingEntity[ValueT]], None],
) -> tuple[Callable[[PayloadT], None], Callable[[str, ValueT], None]]:
    """Return the discovery and state callbacks for a setting platform.

    A state that arrives before its discovery is kept and applied when the
    entity is created: the device publishes a setting state only when it
    changes, so a dropped one would leave the entity unknown.
    """
    by_unique_id: dict[str, AzimutSettingEntity[ValueT]] = {}
    by_state_topic: dict[str, AzimutSettingEntity[ValueT]] = {}
    pending_states: dict[str, ValueT] = {}

    @callback
    def handle_discovery(payload: PayloadT) -> None:
        unique_id = payload.get("unique_id")
        if not unique_id or not payload.get("state_topic"):
            _LOGGER.warning("Setting discovery missing unique_id or state_topic")
            return
        if not payload.get("command_topic"):
            _LOGGER.warning("Setting discovery %s missing command_topic", unique_id)
            return
        if unique_id in by_unique_id:
            _LOGGER.debug("Setting %s already exists, skipping", unique_id)
            return

        entity = create_entity(payload)
        by_unique_id[unique_id] = entity
        by_state_topic[entity.state_topic] = entity
        if entity.state_topic in pending_states:
            entity.update_state(pending_states.pop(entity.state_topic))
        add_entity(entity)
        _LOGGER.info("Created setting: %s", unique_id)

    @callback
    def handle_state(state_topic: str, value: ValueT) -> None:
        entity = by_state_topic.get(state_topic)
        if entity is None:
            pending_states[state_topic] = value
            return
        entity.update_state(value)

    return handle_discovery, handle_state
