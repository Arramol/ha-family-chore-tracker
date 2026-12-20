"""Set up the chore list and manage its chores from the UI."""

from __future__ import annotations

from datetime import date
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigEntryState,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.selector import (
    AreaSelector,
    DateSelector,
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TimeSelector,
)

from .const import (
    ATTR_AREA,
    ATTR_CHORE,
    ATTR_FREQUENCY,
    ATTR_HELPER,
    ATTR_NAME,
    ATTR_NEXT_DUE,
    ATTR_NOTES,
    ATTR_OWNER_MODE,
    ATTR_PEOPLE,
    ATTR_TURN,
    ATTR_SCHEDULE,
    ATTR_UNIT,
    CONF_HELPERS_NEEDED,
    CONF_OTHER_MEMBERS,
    CONF_PEOPLE,
    CONF_REMINDER_TIME,
    DEFAULT_NAME,
    DEFAULT_REMINDER_TIME,
    DOMAIN,
    OWNER_MODES,
    DEFAULT_SCHEDULE,
    SCHEDULES,
    UNIT_WEEKS,
    UNITS,
)
from .manager import ChoreError, ChoreList, Member, build_members
from .models import default_owner_mode

PEOPLE_SELECTOR = EntitySelector(EntitySelectorConfig(domain="person", multiple=True))
OTHER_MEMBERS_SELECTOR = TextSelector(TextSelectorConfig(multiple=True))


def _all_people(hass: HomeAssistant) -> list[str]:
    return sorted(state.entity_id for state in hass.states.async_all("person"))


def _member_selector(members: list[Member], *, multiple: bool) -> SelectSelector:
    return SelectSelector(
        SelectSelectorConfig(
            options=[SelectOptionDict(value=m.key, label=m.name) for m in members],
            multiple=multiple,
            mode=SelectSelectorMode.LIST if multiple else SelectSelectorMode.DROPDOWN,
        )
    )


def _members_schema(defaults: dict[str, Any], *, with_name: bool, with_time: bool) -> vol.Schema:
    fields: dict[Any, Any] = {}
    if with_name:
        fields[vol.Required(CONF_NAME, default=defaults.get(CONF_NAME, DEFAULT_NAME))] = TextSelector()
    fields[vol.Optional(CONF_PEOPLE, default=defaults.get(CONF_PEOPLE, []))] = PEOPLE_SELECTOR
    fields[
        vol.Optional(CONF_OTHER_MEMBERS, default=defaults.get(CONF_OTHER_MEMBERS, []))
    ] = OTHER_MEMBERS_SELECTOR
    if with_time:
        fields[
            vol.Required(
                CONF_REMINDER_TIME,
                default=defaults.get(CONF_REMINDER_TIME, DEFAULT_REMINDER_TIME),
            )
        ] = TimeSelector()
    return vol.Schema(fields)


def _clean_members(user_input: dict[str, Any]) -> dict[str, Any]:
    """Drop blank and repeated names."""
    seen: set[str] = set()
    names: list[str] = []
    for name in user_input.get(CONF_OTHER_MEMBERS, []):
        name = name.strip()
        if name and name.casefold() not in seen:
            seen.add(name.casefold())
            names.append(name)
    return {**user_input, CONF_OTHER_MEMBERS: names}


def _helpers_schema(members: list[Member], current: list[str]) -> vol.Schema:
    keys = {m.key for m in members}
    return vol.Schema(
        {
            vol.Optional(
                CONF_HELPERS_NEEDED, default=[k for k in current if k in keys]
            ): _member_selector(members, multiple=True)
        }
    )


class ChoreTrackerConfigFlow(ConfigFlow, domain=DOMAIN):
    """Create the chore list."""

    VERSION = 1

    def __init__(self) -> None:
        """Set up the flow."""
        self._data: dict[str, Any] = {}

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the list's name and who does chores."""
        errors: dict[str, str] = {}
        if user_input is not None:
            user_input = _clean_members(user_input)
            if not user_input[CONF_NAME].strip():
                errors[CONF_NAME] = "name_required"
            elif not build_members(self.hass, user_input):
                errors["base"] = "members_required"
            else:
                self._data = user_input
                return await self.async_step_helpers()
        defaults = user_input or {CONF_PEOPLE: _all_people(self.hass)}
        return self.async_show_form(
            step_id="user",
            data_schema=_members_schema(defaults, with_name=True, with_time=False),
            errors=errors,
        )

    async def async_step_helpers(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask who needs a helper for their chores."""
        if user_input is not None:
            name = self._data[CONF_NAME].strip()
            return self.async_create_entry(
                title=name,
                data={CONF_NAME: name},
                options={
                    CONF_PEOPLE: self._data.get(CONF_PEOPLE, []),
                    CONF_OTHER_MEMBERS: self._data.get(CONF_OTHER_MEMBERS, []),
                    CONF_HELPERS_NEEDED: user_input.get(CONF_HELPERS_NEEDED, []),
                    CONF_REMINDER_TIME: DEFAULT_REMINDER_TIME,
                },
            )
        members = build_members(self.hass, self._data)
        return self.async_show_form(
            step_id="helpers", data_schema=_helpers_schema(members, [])
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the menu for managing chores."""
        return ChoreTrackerOptionsFlow()


def _suggested(value: Any) -> dict[str, Any]:
    return {"suggested_value": value} if value not in (None, "", []) else {}


def _chore_schema(
    defaults: dict[str, Any], members: list[Member], *, with_turn: bool
) -> vol.Schema:
    """Build the form for adding or editing a chore."""
    helpers = [m for m in members if not m.need_helper]
    fields: dict[Any, Any] = {
        vol.Required(ATTR_NAME, default=defaults.get(ATTR_NAME, "")): TextSelector(),
        vol.Optional(ATTR_AREA, description=_suggested(defaults.get(ATTR_AREA))): AreaSelector(),
        vol.Required(ATTR_FREQUENCY, default=defaults.get(ATTR_FREQUENCY, 1)): NumberSelector(
            NumberSelectorConfig(min=1, max=365, step=1, mode=NumberSelectorMode.BOX)
        ),
        vol.Required(ATTR_UNIT, default=defaults.get(ATTR_UNIT, UNIT_WEEKS)): SelectSelector(
            SelectSelectorConfig(
                options=UNITS, translation_key="unit", mode=SelectSelectorMode.DROPDOWN
            )
        ),
        vol.Required(
            ATTR_SCHEDULE, default=defaults.get(ATTR_SCHEDULE, DEFAULT_SCHEDULE)
        ): SelectSelector(
            SelectSelectorConfig(
                options=SCHEDULES, translation_key="schedule", mode=SelectSelectorMode.LIST
            )
        ),
        vol.Required(
            ATTR_OWNER_MODE, default=defaults.get(ATTR_OWNER_MODE, OWNER_MODES[1])
        ): SelectSelector(
            SelectSelectorConfig(
                options=OWNER_MODES,
                translation_key="owner_mode",
                mode=SelectSelectorMode.LIST,
            )
        ),
        vol.Optional(ATTR_PEOPLE, default=defaults.get(ATTR_PEOPLE, [])): _member_selector(
            members, multiple=True
        ),
        vol.Optional(
            ATTR_HELPER, description=_suggested(defaults.get(ATTR_HELPER))
        ): _member_selector(helpers, multiple=False),
    }
    if with_turn:
        fields[vol.Optional(ATTR_TURN, description=_suggested(defaults.get(ATTR_TURN)))] = (
            _member_selector(members, multiple=False)
        )
    fields[vol.Required(ATTR_NEXT_DUE, default=defaults[ATTR_NEXT_DUE])] = DateSelector()
    fields[vol.Optional(ATTR_NOTES, default=defaults.get(ATTR_NOTES, ""))] = TextSelector(
        TextSelectorConfig(multiline=True)
    )
    return vol.Schema(fields)


def _chore_changes(user_input: dict[str, Any]) -> dict[str, Any]:
    """Turn the chore form into arguments for the chore list."""
    return {
        # A one-time chore ignores "Repeats every".
        "frequency": int(user_input.get(ATTR_FREQUENCY) or 1),
        "unit": user_input[ATTR_UNIT],
        "schedule": user_input.get(ATTR_SCHEDULE, DEFAULT_SCHEDULE),
        "owner_mode": user_input[ATTR_OWNER_MODE],
        "people": user_input.get(ATTR_PEOPLE, []),
        "helper": user_input.get(ATTR_HELPER) or None,
        "area_id": user_input.get(ATTR_AREA) or None,
        "next_due": date.fromisoformat(user_input[ATTR_NEXT_DUE]),
        "notes": user_input.get(ATTR_NOTES, "").strip(),
    }


class ChoreTrackerOptionsFlow(OptionsFlow):
    """Add, edit and remove chores, and change who does chores."""

    def __init__(self) -> None:
        """Set up the flow."""
        self._chore_id: str | None = None
        self._settings: dict[str, Any] = {}

    @property
    def _list(self) -> ChoreList:
        return self.config_entry.runtime_data

    def _done(self) -> ConfigFlowResult:
        """Finish without changing the list's settings."""
        return self.async_create_entry(data=dict(self.config_entry.options))

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show the menu."""
        if self.config_entry.state is not ConfigEntryState.LOADED:
            return self.async_abort(reason="not_loaded")
        options = ["add_chore", "settings"]
        if self._list.chores:
            options[1:1] = ["edit_chore", "remove_chores"]
        return self.async_show_menu(step_id="init", menu_options=options)

    async def async_step_add_chore(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Add a chore."""
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                await self._list.async_add_chore(
                    user_input[ATTR_NAME], **_chore_changes(user_input)
                )
            except ChoreError as err:
                errors["base"] = str(err)
            else:
                return self._done()
        grown_ups = [m.key for m in self._list.members if not m.need_helper]
        defaults = user_input or {
            ATTR_OWNER_MODE: default_owner_mode(grown_ups),
            ATTR_PEOPLE: grown_ups,
            ATTR_NEXT_DUE: self._list.today().isoformat(),
        }
        return self.async_show_form(
            step_id="add_chore",
            data_schema=_chore_schema(defaults, self._list.members, with_turn=False),
            errors=errors,
        )

    async def async_step_edit_chore(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Pick a chore to edit."""
        if user_input is not None:
            self._chore_id = user_input[ATTR_CHORE]
            return await self.async_step_edit_chore_details()
        return self.async_show_form(
            step_id="edit_chore",
            data_schema=vol.Schema(
                {vol.Required(ATTR_CHORE): self._chore_selector(multiple=False)}
            ),
        )

    async def async_step_edit_chore_details(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Edit a chore."""
        chore = self._list.chores.get(self._chore_id or "")
        if chore is None:
            return self.async_abort(reason="chore_not_found")
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                await self._list.async_update_chore(
                    chore.id,
                    name=user_input[ATTR_NAME],
                    turn=user_input.get(ATTR_TURN),
                    **_chore_changes(user_input),
                )
            except ChoreError as err:
                errors["base"] = str(err)
            else:
                return self._done()
        defaults = user_input or {
            ATTR_NAME: chore.name,
            ATTR_AREA: chore.area_id,
            ATTR_FREQUENCY: chore.frequency,
            ATTR_UNIT: chore.unit,
            ATTR_SCHEDULE: chore.schedule,
            ATTR_OWNER_MODE: chore.owner_mode,
            ATTR_PEOPLE: chore.people,
            ATTR_HELPER: chore.helper,
            ATTR_TURN: chore.owner,
            ATTR_NEXT_DUE: chore.next_due.isoformat(),
            ATTR_NOTES: chore.notes,
        }
        return self.async_show_form(
            step_id="edit_chore_details",
            data_schema=_chore_schema(defaults, self._list.members, with_turn=True),
            errors=errors,
            description_placeholders={"chore": chore.name},
        )

    async def async_step_remove_chores(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Remove chores."""
        if user_input is not None:
            await self._list.async_remove_chores(user_input.get(ATTR_CHORE, []))
            return self._done()
        return self.async_show_form(
            step_id="remove_chores",
            data_schema=vol.Schema(
                {vol.Optional(ATTR_CHORE, default=[]): self._chore_selector(multiple=True)}
            ),
        )

    async def async_step_settings(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change who does chores and when reminders fire."""
        errors: dict[str, str] = {}
        if user_input is not None:
            user_input = _clean_members(user_input)
            if not build_members(self.hass, user_input):
                errors["base"] = "members_required"
            else:
                self._settings = user_input
                return await self.async_step_helpers()
        return self.async_show_form(
            step_id="settings",
            data_schema=_members_schema(
                user_input or dict(self.config_entry.options), with_name=False, with_time=True
            ),
            errors=errors,
        )

    async def async_step_helpers(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask who needs a helper for their chores."""
        if user_input is not None:
            return self.async_create_entry(
                data={
                    **self.config_entry.options,
                    CONF_PEOPLE: self._settings.get(CONF_PEOPLE, []),
                    CONF_OTHER_MEMBERS: self._settings.get(CONF_OTHER_MEMBERS, []),
                    CONF_REMINDER_TIME: self._settings[CONF_REMINDER_TIME],
                    CONF_HELPERS_NEEDED: user_input.get(CONF_HELPERS_NEEDED, []),
                }
            )
        members = build_members(self.hass, self._settings)
        return self.async_show_form(
            step_id="helpers",
            data_schema=_helpers_schema(
                members, self.config_entry.options.get(CONF_HELPERS_NEEDED, [])
            ),
        )

    def _chore_selector(self, *, multiple: bool) -> SelectSelector:
        return SelectSelector(
            SelectSelectorConfig(
                options=[
                    SelectOptionDict(value=chore.id, label=chore.name)
                    for chore in self._list.sorted_chores()
                ],
                multiple=multiple,
                mode=SelectSelectorMode.DROPDOWN,
            )
        )
