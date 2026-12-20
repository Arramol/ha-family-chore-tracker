"""Keeps the chore list: members, storage, filters, changes and events."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import TYPE_CHECKING, Any

from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers import area_registry as ar, entity_registry as er
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util, slugify

from .const import (
    ALL_AREAS,
    ANYONE,
    CONF_HELPERS_NEEDED,
    CONF_OTHER_MEMBERS,
    CONF_PEOPLE,
    DEFAULT_FILTERS,
    DOMAIN,
    DUE_ALL,
    DUE_MONTH,
    DUE_OVERDUE,
    DUE_TODAY,
    DUE_WEEK,
    EVENT_CHORE_COMPLETED,
    EVENT_CHORE_DUE,
    EVERYONE,
    FILTER_AREA,
    FILTER_DUE,
    FILTER_PERSON,
    NO_AREA,
    OWNER_ALTERNATE,
    OWNER_ANYONE,
    OWNER_FIXED,
    SCHEDULE_DONE,
    SCHEDULES,
    STORAGE_KEY,
    STORAGE_VERSION,
)
from .models import Chore, describe_frequency, validate_owner

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry


def member_key(name: str) -> str:
    """Return the key of a member who isn't a Home Assistant person."""
    return slugify(name)


@dataclass(frozen=True)
class Member:
    """Someone who does chores."""

    key: str
    name: str
    person: str | None
    need_helper: bool


def build_members(hass: HomeAssistant, options: dict[str, Any]) -> list[Member]:
    """Return the members described by the list's options."""
    need_helper = set(options.get(CONF_HELPERS_NEEDED, []))
    members: list[Member] = []
    for person in options.get(CONF_PEOPLE, []):
        state = hass.states.get(person)
        name = state.name if state else person.split(".", 1)[-1].title()
        members.append(Member(person, name, person, person in need_helper))
    for name in options.get(CONF_OTHER_MEMBERS, []):
        if name.strip():
            key = member_key(name)
            members.append(Member(key, name.strip(), None, key in need_helper))
    return members


class ChoreError(ValueError):
    """A chore change that can't be made; the message is a translation key."""


class ChoreList:
    """All chores, with storage, filters and change notifications."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Set up the list."""
        self.hass = hass
        self.entry = entry
        self._store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, STORAGE_KEY)
        self.chores: dict[str, Chore] = {}
        self.filters: dict[str, str] = dict(DEFAULT_FILTERS)
        self._listeners: list[CALLBACK_TYPE] = []

    # ----- members ------------------------------------------------------

    @property
    def name(self) -> str:
        """Return the list's name."""
        return self.entry.title

    @property
    def members(self) -> list[Member]:
        """Return everyone who does chores, people first."""
        return build_members(self.hass, dict(self.entry.options))

    @property
    def member_keys(self) -> list[str]:
        """Return the members' keys."""
        return [m.key for m in self.members]

    @property
    def need_helper(self) -> frozenset[str]:
        """Return the keys of members who need a helper."""
        return frozenset(m.key for m in self.members if m.need_helper)

    def member(self, key: str | None) -> Member | None:
        """Return a member by key."""
        return next((m for m in self.members if m.key == key), None)

    def member_name(self, key: str | None) -> str | None:
        """Return a member's name."""
        if key is None:
            return None
        if (member := self.member(key)) is not None:
            return member.name
        return key.split(".", 1)[-1].replace("_", " ").title()

    def member_person(self, key: str | None) -> str | None:
        """Return the person entity of a member, if they have one."""
        member = self.member(key)
        return member.person if member else None

    def find_member(self, ref: str | None) -> str | None:
        """Find a member by key, person entity or name."""
        if not ref:
            return None
        wanted = ref.strip().casefold()
        for member in self.members:
            if wanted in (member.key.casefold(), member.name.casefold()):
                return member.key
        return None

    def member_for_user(self, user_id: str | None) -> str | None:
        """Return the member linked to a Home Assistant user."""
        if user_id is None:
            return None
        for state in self.hass.states.async_all("person"):
            if state.attributes.get("user_id") == user_id:
                return self.find_member(state.entity_id)
        return None

    # ----- areas --------------------------------------------------------

    def area_name(self, area_id: str | None) -> str | None:
        """Return an area's name, or None when the chore has no area."""
        if area_id is None:
            return None
        area = ar.async_get(self.hass).async_get_area(area_id)
        return area.name if area else None

    def area_names(self) -> list[str]:
        """Return the names of all areas, sorted."""
        return sorted(
            (a.name for a in ar.async_get(self.hass).async_list_areas()),
            key=str.casefold,
        )

    def area_id_for(self, ref: str | None) -> str | None:
        """Find an area by id or name."""
        if not ref:
            return None
        registry = ar.async_get(self.hass)
        if (area := registry.async_get_area(ref)) is not None:
            return area.id
        if (area := registry.async_get_area_by_name(ref)) is not None:
            return area.id
        return None

    # ----- basics -------------------------------------------------------

    def today(self) -> date:
        """Return today's date in Home Assistant's time zone."""
        return dt_util.now().date()

    def todo_entity_id(self) -> str | None:
        """Return the main to-do entity id."""
        return er.async_get(self.hass).async_get_entity_id(
            "todo", DOMAIN, self.entry.entry_id
        )

    def sorted_chores(self) -> list[Chore]:
        """Return chores by due date, then name."""
        return sorted(
            self.chores.values(), key=lambda c: (c.next_due, c.name.casefold())
        )

    def find(self, ref: str) -> Chore | None:
        """Find a chore by id or by name (case does not matter)."""
        if ref in self.chores:
            return self.chores[ref]
        wanted = ref.strip().casefold()
        for chore in self.chores.values():
            if chore.name.casefold() == wanted:
                return chore
        return None

    def helper_of(self, chore: Chore) -> str | None:
        """Return who helps with the chore this time, if anyone."""
        return chore.current_helper(self.need_helper)

    # ----- filters ------------------------------------------------------

    def matches(
        self, chore: Chore, today: date, filters: dict[str, str] | None = None
    ) -> bool:
        """Return True when the chore passes the filters."""
        filters = filters or self.filters
        area = filters.get(FILTER_AREA, ALL_AREAS)
        if area not in (NO_AREA, *self.area_names()):
            area = ALL_AREAS  # a deleted area shows everything
        if area != ALL_AREAS:
            name = self.area_name(chore.area_id)
            if area == NO_AREA:
                if name is not None:
                    return False
            elif name != area:
                return False
        person = filters.get(FILTER_PERSON, EVERYONE)
        if person not in (ANYONE, *(m.name for m in self.members)):
            person = EVERYONE  # a removed member shows everyone
        if person != EVERYONE:
            if person == ANYONE:
                if chore.owner is not None:
                    return False
            elif person not in (
                self.member_name(chore.owner),
                self.member_name(self.helper_of(chore)),
            ):
                return False
        days = chore.days_until_due(today)
        due = filters.get(FILTER_DUE, DUE_ALL)
        limits = {DUE_OVERDUE: -1, DUE_TODAY: 0, DUE_WEEK: 7, DUE_MONTH: 30}
        return due not in limits or days <= limits[due]

    async def async_set_filter(self, kind: str, value: str) -> None:
        """Change one filter."""
        self.filters[kind] = value
        await self._async_save()

    # ----- text shown on the to-do list ---------------------------------

    def owner_text(self, chore: Chore) -> str:
        """Return who does the chore, in words."""
        if chore.owner_mode == OWNER_ANYONE or chore.owner is None:
            return "Anyone"
        name = self.member_name(chore.owner)
        if chore.owner_mode == OWNER_FIXED:
            text = f"{name}'s chore"
        else:
            text = f"{name}'s turn, then {self.member_name(chore.next_owner)}"
        if (helper := self.helper_of(chore)) is not None:
            text += f", {self.member_name(helper)} helping"
        return text

    def header(self, chore: Chore) -> str:
        """Return the first line of a chore's to-do description."""
        parts = []
        if (area := self.area_name(chore.area_id)) is not None:
            parts.append(area)
        parts += [self.owner_text(chore), describe_frequency(chore.frequency, chore.unit)]
        if chore.last_done is not None:
            done = f"last done {chore.last_done.strftime('%b')} {chore.last_done.day}"
            if chore.last_done_by:
                done += f" by {self.member_name(chore.last_done_by)}"
            parts.append(done)
        return " · ".join(parts)

    def description(self, chore: Chore) -> str:
        """Return the full to-do description: header plus notes."""
        if chore.notes:
            return f"{self.header(chore)}\n{chore.notes}"
        return self.header(chore)

    def notes_from_description(self, chore: Chore, text: str | None) -> str:
        """Return the notes part of a description edited in the to-do list."""
        if not text:
            return ""
        first, _, rest = text.partition("\n")
        if (
            first.strip() == self.header(chore)
            or " · every " in first
            or " · one time" in first
        ):
            return rest.strip()
        return text.strip()

    def chore_summary(self, chore: Chore, today: date) -> dict[str, Any]:
        """Return a chore as plain data for sensors and events."""
        helper = self.helper_of(chore)
        return {
            "id": chore.id,
            "name": chore.name,
            "area": chore.area_id,
            "area_name": self.area_name(chore.area_id) or NO_AREA,
            "status": chore.status(today),
            "due": chore.next_due.isoformat(),
            "days_until_due": chore.days_until_due(today),
            "owner": chore.owner,
            "owner_name": self.member_name(chore.owner) or ANYONE,
            "owner_person": self.member_person(chore.owner),
            "helper": helper,
            "helper_name": self.member_name(helper),
            "helper_person": self.member_person(helper),
            "owner_mode": chore.owner_mode,
            "frequency": describe_frequency(chore.frequency, chore.unit),
            "one_time": chore.one_time,
            # The chore's settings, for the dashboard cards' edit form.
            "every": chore.frequency,
            "unit": chore.unit,
            "schedule": chore.schedule,
            "people_names": [self.member_name(p) for p in chore.people],
            "helper_member": self.member_name(chore.helper),
            "notes": chore.notes,
            "last_done": chore.last_done.isoformat() if chore.last_done else None,
            "last_done_by": self.member_name(chore.last_done_by),
        }

    # ----- listeners and storage ----------------------------------------

    @callback
    def async_add_listener(self, update_callback: CALLBACK_TYPE) -> Callable[[], None]:
        """Call `update_callback` whenever the list changes."""
        self._listeners.append(update_callback)

        @callback
        def remove() -> None:
            if update_callback in self._listeners:
                self._listeners.remove(update_callback)

        return remove

    @callback
    def async_notify(self) -> None:
        """Tell entities to refresh."""
        for update_callback in list(self._listeners):
            update_callback()

    async def async_load(self) -> None:
        """Load stored chores and filters."""
        data = await self._store.async_load()
        if data:
            for raw in data.get("chores", []):
                chore = Chore.from_dict(raw)
                self.chores[chore.id] = chore
            self.filters.update(data.get("filters", {}))
        # Home Assistant may have been off when a chore's next time came.
        await self.async_roll_forward(notify=False)

    async def async_roll_forward(self, *, notify: bool = True) -> None:
        """Move chores that missed a time on to their latest time.

        Run at start-up and just after midnight, so a chore that isn't done
        doesn't pile up: only its most recent time is kept.
        """
        today = self.today()
        if sum(chore.roll_forward(today) for chore in self.chores.values()):
            await self._async_save()
        elif notify:
            self.async_notify()

    async def _async_save(self) -> None:
        await self._store.async_save(
            {
                "chores": [c.as_dict() for c in self.chores.values()],
                "filters": self.filters,
            }
        )
        self.async_notify()

    # ----- changes ------------------------------------------------------

    def _check(self, owner_mode: str, people: list[str], helper: str | None) -> None:
        unknown = [p for p in [*people, helper] if p and p not in self.member_keys]
        if unknown:
            raise ChoreError("unknown_member")
        if error := validate_owner(owner_mode, people, helper, self.need_helper):
            raise ChoreError(error)

    async def async_add_chore(
        self,
        name: str,
        *,
        frequency: int,
        unit: str,
        owner_mode: str,
        people: list[str],
        helper: str | None = None,
        area_id: str | None = None,
        next_due: date | None = None,
        notes: str = "",
        schedule: str = SCHEDULE_DONE,
    ) -> Chore:
        """Add a chore."""
        name = name.strip()
        if not name:
            raise ChoreError("name_required")
        if self.find(name) is not None:
            raise ChoreError("duplicate_name")
        if owner_mode == OWNER_ANYONE:
            people, helper = [], None
        self._check(owner_mode, people, helper)
        if schedule not in SCHEDULES:
            raise ChoreError("invalid_schedule")
        chore = Chore(
            name=name,
            frequency=frequency,
            unit=unit,
            owner_mode=owner_mode,
            people=people,
            helper=helper,
            area_id=area_id,
            next_due=next_due or self.today(),
            notes=notes,
            schedule=schedule,
        )
        chore.roll_forward(self.today())
        self.chores[chore.id] = chore
        await self._async_save()
        return chore

    async def async_update_chore(self, chore_id: str, **changes: Any) -> Chore:
        """Change a chore's settings."""
        chore = self.chores[chore_id]
        name = changes.get("name", chore.name).strip()
        if not name:
            raise ChoreError("name_required")
        other = self.find(name)
        if other is not None and other.id != chore_id:
            raise ChoreError("duplicate_name")
        owner_mode = changes.get("owner_mode", chore.owner_mode)
        people = list(changes.get("people", chore.people))
        helper = changes.get("helper", chore.helper)
        if owner_mode == OWNER_ANYONE:
            people, helper = [], None
        self._check(owner_mode, people, helper)
        schedule = changes.get("schedule") or chore.schedule
        if schedule not in SCHEDULES:
            raise ChoreError("invalid_schedule")
        current_owner = chore.owner
        old_frequency, old_unit = chore.frequency, chore.unit
        chore.name = name
        chore.frequency = max(1, int(changes.get("frequency", chore.frequency)))
        chore.unit = changes.get("unit", chore.unit)
        chore.owner_mode = owner_mode
        chore.people = people
        chore.helper = helper
        chore.area_id = changes.get("area_id", chore.area_id)
        new_due = changes.get("next_due") or chore.next_due
        if (
            new_due != chore.next_due
            or chore.frequency != old_frequency
            or chore.unit != old_unit
        ):
            # A new due date or interval starts the schedule over from there.
            chore.restart_schedule(new_due)
        chore.notes = changes.get("notes", chore.notes)
        chore.schedule = schedule
        # Keep the same person's turn if they are still in the rotation.
        turn_person = changes.get("turn") or current_owner
        chore.turn = 0
        if turn_person:
            chore.set_turn(turn_person)
        chore.roll_forward(self.today())
        await self._async_save()
        return chore

    async def async_remove_chores(self, chore_ids: list[str]) -> None:
        """Remove chores."""
        for chore_id in chore_ids:
            self.chores.pop(chore_id, None)
        await self._async_save()

    async def async_complete_chore(
        self, chore_id: str, by: str | None = None, on: date | None = None
    ) -> Chore:
        """Mark a chore done, pass the turn on, and fire an event.

        A one-time chore is removed instead; the event still says who did it.
        """
        chore = self.chores[chore_id]
        on = on or self.today()
        if on > self.today():
            raise ChoreError("date_in_future")
        was_owner = chore.owner
        helped_by = self.helper_of(chore)
        chore.complete(on, by)
        if chore.one_time:
            self.chores.pop(chore.id, None)
        await self._async_save()
        if chore.one_time:
            next_owner = next_helper = None
            next_due = None
        else:
            next_owner = chore.owner
            next_helper = self.helper_of(chore)
            next_due = chore.next_due.isoformat()
        self.hass.bus.async_fire(
            EVENT_CHORE_COMPLETED,
            {
                "list_entity_id": self.todo_entity_id(),
                "chore_id": chore.id,
                "chore": chore.name,
                "area": chore.area_id,
                "area_name": self.area_name(chore.area_id),
                "completed_by": by,
                "completed_by_name": self.member_name(by),
                "was_owner": was_owner,
                "was_helper": helped_by,
                "next_owner": next_owner,
                "next_owner_name": (
                    None if chore.one_time else self.member_name(next_owner) or ANYONE
                ),
                "next_owner_person": self.member_person(next_owner),
                "next_helper": next_helper,
                "next_helper_name": self.member_name(next_helper),
                "next_helper_person": self.member_person(next_helper),
                "next_due": next_due,
                "one_time": chore.one_time,
                "alternates": chore.owner_mode == OWNER_ALTERNATE and not chore.one_time,
            },
        )
        return chore

    @callback
    def async_fire_due_events(self) -> None:
        """Fire one event for each chore that is due today or overdue."""
        today = self.today()
        for chore in self.sorted_chores():
            if not chore.is_due(today):
                continue
            data = self.chore_summary(chore, today)
            data["chore"] = data.pop("name")
            data["chore_id"] = data.pop("id")
            data["days_overdue"] = max(0, -chore.days_until_due(today))
            data["list_entity_id"] = self.todo_entity_id()
            self.hass.bus.async_fire(EVENT_CHORE_DUE, data)
