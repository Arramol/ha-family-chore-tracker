"""A sensor with what's due and whose turn it is, for dashboards and automations."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import ChoreTrackerConfigEntry
from .const import DOMAIN
from .entity import ChoreListEntity
from .manager import ChoreList

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ChoreTrackerConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the sensor."""
    async_add_entities([ChoresDueSensor(entry.runtime_data)])


class ChoresDueSensor(ChoreListEntity, SensorEntity):
    """How many chores are due, with every chore listed in its attributes.

    Each chore in the `chores` attribute has `shown: true` when it passes
    the current filters, so a markdown card can follow the filter selects.
    """

    _attr_translation_key = "due"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = "chores"
    # The chore list changes often and is long; keep it out of history.
    _unrecorded_attributes = frozenset(
        {"chores", "due_by_person", "filters", "members", "need_helper", "areas"}
    )

    def __init__(self, chore_list: ChoreList) -> None:
        """Set up the sensor."""
        super().__init__(chore_list)
        self._attr_unique_id = f"{chore_list.entry.entry_id}_due"

    @callback
    def _refresh(self) -> None:
        chore_list = self.chore_list
        today = chore_list.today()
        chores = []
        for chore in chore_list.sorted_chores():
            data = chore_list.chore_summary(chore, today)
            data["shown"] = chore_list.matches(chore, today)
            chores.append(data)
        due = [c for c in chores if c["status"] != "upcoming"]
        by_person: dict[str, int] = {}
        for chore in due:
            for name in {chore["owner_name"], chore["helper_name"]} - {None}:
                by_person[name] = by_person.get(name, 0) + 1
        self._attr_native_value = len(due)
        self._attr_extra_state_attributes: dict[str, Any] = {
            # Lets the dashboard cards find this sensor whatever its entity id.
            "integration": DOMAIN,
            "list_entity_id": chore_list.todo_entity_id(),
            "overdue": sum(c["status"] == "overdue" for c in chores),
            "due_by_person": by_person,
            "filters": dict(chore_list.filters),
            "members": [m.name for m in chore_list.members],
            "need_helper": [m.name for m in chore_list.members if m.need_helper],
            "areas": chore_list.area_names(),
            "chores": chores,
        }
