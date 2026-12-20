"""Filter selects that narrow the filtered to-do list and sensor."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import ChoreTrackerConfigEntry
from .const import (
    ALL_AREAS,
    ANYONE,
    DUE_OPTIONS,
    EVERYONE,
    FILTER_AREA,
    FILTER_DUE,
    FILTER_PERSON,
    NO_AREA,
)
from .entity import ChoreListEntity
from .manager import ChoreList

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ChoreTrackerConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the three filter selects."""
    chore_list = entry.runtime_data
    async_add_entities(
        ChoreFilterSelect(chore_list, kind) for kind in (FILTER_AREA, FILTER_PERSON, FILTER_DUE)
    )


class ChoreFilterSelect(ChoreListEntity, SelectEntity):
    """One filter: area, person or due date."""

    def __init__(self, chore_list: ChoreList, kind: str) -> None:
        """Set up the select."""
        super().__init__(chore_list)
        self._kind = kind
        self._attr_unique_id = f"{chore_list.entry.entry_id}_filter_{kind}"
        self._attr_translation_key = f"{kind}_filter"
        self._refresh()

    def _options(self) -> list[str]:
        chore_list = self.chore_list
        if self._kind == FILTER_AREA:
            return [ALL_AREAS, *chore_list.area_names(), NO_AREA]
        if self._kind == FILTER_PERSON:
            return [EVERYONE, *(m.name for m in chore_list.members), ANYONE]
        return list(DUE_OPTIONS)

    @callback
    def _refresh(self) -> None:
        options = self._options()
        current = self.chore_list.filters.get(self._kind, options[0])
        self._attr_options = options
        # A deleted area or member falls back to showing everything.
        self._attr_current_option = current if current in options else options[0]

    async def async_select_option(self, option: str) -> None:
        """Change the filter."""
        await self.chore_list.async_set_filter(self._kind, option)
