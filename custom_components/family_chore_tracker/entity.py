"""Base entity for Family Chore Tracker."""

from __future__ import annotations

from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import DOMAIN
from .manager import ChoreList


class ChoreListEntity(Entity):
    """An entity that belongs to the chore list and follows its changes."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, chore_list: ChoreList) -> None:
        """Set up the entity."""
        self.chore_list = chore_list
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, chore_list.entry.entry_id)},
            name=chore_list.name,
            manufacturer="Family Chore Tracker",
            model="Chore list",
            entry_type=DeviceEntryType.SERVICE,
        )

    async def async_added_to_hass(self) -> None:
        """Follow list changes."""
        await super().async_added_to_hass()
        self.async_on_remove(self.chore_list.async_add_listener(self._handle_update))
        self._refresh()

    @callback
    def _refresh(self) -> None:
        """Recompute cached values. Override in subclasses."""

    @callback
    def _handle_update(self) -> None:
        self._refresh()
        self.async_write_ha_state()
