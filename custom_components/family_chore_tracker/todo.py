"""The chore list as Home Assistant to-do lists: all chores, and a filtered view."""

from __future__ import annotations

from datetime import date, datetime

from homeassistant.components.todo import (
    TodoItem,
    TodoItemStatus,
    TodoListEntity,
    TodoListEntityFeature,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import ChoreTrackerConfigEntry
from .const import (
    ALL_AREAS,
    ANYONE,
    DOMAIN,
    EVERYONE,
    FILTER_AREA,
    FILTER_PERSON,
    NO_AREA,
    OWNER_ANYONE,
    OWNER_FIXED,
    UNIT_WEEKS,
)
from .entity import ChoreListEntity
from .manager import ChoreError, ChoreList
from .models import Chore, default_owner_mode

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ChoreTrackerConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the to-do entities."""
    chore_list = entry.runtime_data
    async_add_entities(
        [
            ChoreTodoListEntity(chore_list, filtered=False),
            ChoreTodoListEntity(chore_list, filtered=True),
        ]
    )


def _as_date(value: date | datetime | None) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    return value


class ChoreTodoListEntity(ChoreListEntity, TodoListEntity):
    """The chore list, either whole or narrowed by the three filter selects.

    A repeating chore stays on the list. Checking one off records who did
    it, passes the turn on, and moves its due date forward; it then shows as
    unchecked again with the new date. A one-time chore leaves the list once
    it's checked off. The state is how many of the shown chores are due today
    or overdue.
    """

    _attr_supported_features = (
        TodoListEntityFeature.CREATE_TODO_ITEM
        | TodoListEntityFeature.UPDATE_TODO_ITEM
        | TodoListEntityFeature.DELETE_TODO_ITEM
        | TodoListEntityFeature.SET_DUE_DATE_ON_ITEM
        | TodoListEntityFeature.SET_DESCRIPTION_ON_ITEM
    )

    def __init__(self, chore_list: ChoreList, *, filtered: bool) -> None:
        """Set up the entity."""
        super().__init__(chore_list)
        self._filtered = filtered
        entry_id = chore_list.entry.entry_id
        if filtered:
            self._attr_unique_id = f"{entry_id}_filtered"
            self._attr_translation_key = "filtered"
        else:
            self._attr_unique_id = entry_id
            self._attr_name = None

    def _shown(self) -> list[Chore]:
        chore_list = self.chore_list
        chores = chore_list.sorted_chores()
        if not self._filtered:
            return chores
        today = chore_list.today()
        return [c for c in chores if chore_list.matches(c, today)]

    @callback
    def _refresh(self) -> None:
        chore_list = self.chore_list
        self._attr_todo_items = [
            TodoItem(
                summary=chore.name,
                uid=chore.id,
                status=TodoItemStatus.NEEDS_ACTION,
                due=chore.next_due,
                description=chore_list.description(chore),
            )
            for chore in self._shown()
        ]

    @property
    def state(self) -> int | None:
        """Return how many shown chores are due today or overdue."""
        today = self.chore_list.today()
        return sum(chore.is_due(today) for chore in self._shown())

    def _acting_member(self) -> str | None:
        """Return the member linked to the user who made this change."""
        context = self._context
        return self.chore_list.member_for_user(context.user_id if context else None)

    def _new_chore_owner(self) -> tuple[str, list[str], str | None]:
        """Pick who does a chore typed into the list.

        On the filtered list, a chosen person gets the chore; otherwise it
        takes turns between the members who don't need a helper.
        """
        chore_list = self.chore_list
        grown_ups = [m.key for m in chore_list.members if not m.need_helper]
        person = chore_list.filters.get(FILTER_PERSON, EVERYONE)
        if self._filtered and person == ANYONE:
            return OWNER_ANYONE, [], None
        if self._filtered and (key := chore_list.find_member(person)):
            helper = None
            if key in chore_list.need_helper:
                helper = next((m for m in grown_ups if m != key), None)
            return OWNER_FIXED, [key], helper
        return default_owner_mode(grown_ups), grown_ups, None

    async def async_create_todo_item(self, item: TodoItem) -> None:
        """Add a chore from the to-do list.

        It repeats weekly; change that in the list's Configure menu.
        """
        chore_list = self.chore_list
        owner_mode, people, helper = self._new_chore_owner()
        area_id = None
        area = chore_list.filters.get(FILTER_AREA, ALL_AREAS)
        if self._filtered and area not in (ALL_AREAS, NO_AREA):
            area_id = chore_list.area_id_for(area)
        try:
            await chore_list.async_add_chore(
                item.summary or "",
                frequency=1,
                unit=UNIT_WEEKS,
                owner_mode=owner_mode,
                people=people,
                helper=helper,
                area_id=area_id,
                next_due=_as_date(item.due),
                notes=(item.description or "").strip(),
            )
        except ChoreError as err:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key=str(err)
            ) from err

    async def async_update_todo_item(self, item: TodoItem) -> None:
        """Rename, reschedule, add notes to, or complete a chore."""
        chore = self.chore_list.chores.get(item.uid or "")
        if chore is None:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="chore_not_found",
                translation_placeholders={"chore": item.summary or ""},
            )
        changes: dict = {}
        if item.summary and item.summary != chore.name:
            changes["name"] = item.summary
        new_due = _as_date(item.due)
        if new_due is not None and new_due != chore.next_due:
            changes["next_due"] = new_due
        notes = self.chore_list.notes_from_description(chore, item.description)
        if notes != chore.notes:
            changes["notes"] = notes
        try:
            if changes:
                await self.chore_list.async_update_chore(chore.id, **changes)
            if item.status == TodoItemStatus.COMPLETED:
                await self.chore_list.async_complete_chore(
                    chore.id, by=self._acting_member()
                )
        except ChoreError as err:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key=str(err)
            ) from err

    async def async_delete_todo_items(self, uids: list[str]) -> None:
        """Remove chores."""
        await self.chore_list.async_remove_chores(uids)
