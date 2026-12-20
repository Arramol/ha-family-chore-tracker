"""Actions for Family Chore Tracker."""

from __future__ import annotations

from typing import TYPE_CHECKING

import voluptuous as vol

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv

from .const import (
    ATTR_AREA,
    ATTR_CHORE,
    ATTR_COMPLETED_BY,
    ATTR_DATE,
    ATTR_FREQUENCY,
    ATTR_HELPER,
    ATTR_NAME,
    ATTR_NEXT_DUE,
    ATTR_NOTES,
    ATTR_OWNER_MODE,
    ATTR_PEOPLE,
    ATTR_UNIT,
    DOMAIN,
    OWNER_MODES,
    SERVICE_ADD_CHORE,
    SERVICE_COMPLETE_CHORE,
    UNIT_WEEKS,
    UNITS,
)
from .manager import ChoreError
from .models import default_owner_mode

if TYPE_CHECKING:
    from .manager import ChoreList

COMPLETE_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_CHORE): cv.string,
        vol.Optional(ATTR_COMPLETED_BY): cv.string,
        vol.Optional(ATTR_DATE): cv.date,
    }
)

ADD_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_NAME): cv.string,
        vol.Optional(ATTR_AREA): cv.string,
        vol.Optional(ATTR_FREQUENCY, default=1): vol.All(
            vol.Coerce(int), vol.Range(min=1, max=365)
        ),
        vol.Optional(ATTR_UNIT, default=UNIT_WEEKS): vol.In(UNITS),
        vol.Optional(ATTR_OWNER_MODE): vol.In(OWNER_MODES),
        vol.Optional(ATTR_PEOPLE): vol.All(cv.ensure_list, [cv.string]),
        vol.Optional(ATTR_HELPER): cv.string,
        vol.Optional(ATTR_NEXT_DUE): cv.date,
        vol.Optional(ATTR_NOTES, default=""): cv.string,
    }
)


def _error(key: str, **placeholders: str) -> ServiceValidationError:
    return ServiceValidationError(
        translation_domain=DOMAIN,
        translation_key=key,
        translation_placeholders=placeholders or None,
    )


def _chore_list(hass: HomeAssistant) -> ChoreList:
    """Return the loaded chore list."""
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.state is ConfigEntryState.LOADED:
            return entry.runtime_data
    raise _error("not_loaded")


def _member(chore_list: ChoreList, ref: str) -> str:
    if (key := chore_list.find_member(ref)) is None:
        raise _error("unknown_member_named", member=ref)
    return key


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the actions."""

    async def complete_chore(call: ServiceCall) -> None:
        chore_list = _chore_list(hass)
        chore = chore_list.find(call.data[ATTR_CHORE])
        if chore is None:
            raise _error("chore_not_found", chore=call.data[ATTR_CHORE])
        if ATTR_COMPLETED_BY in call.data:
            by = _member(chore_list, call.data[ATTR_COMPLETED_BY])
        else:
            # Credit the member linked to the user who ran the action.
            by = chore_list.member_for_user(call.context.user_id)
        await chore_list.async_complete_chore(chore.id, by=by, on=call.data.get(ATTR_DATE))

    async def add_chore(call: ServiceCall) -> None:
        chore_list = _chore_list(hass)
        if ATTR_PEOPLE in call.data:
            people = [_member(chore_list, p) for p in call.data[ATTR_PEOPLE]]
        else:
            people = [m.key for m in chore_list.members if not m.need_helper]
        helper = _member(chore_list, call.data[ATTR_HELPER]) if call.data.get(ATTR_HELPER) else None
        area_id = None
        if call.data.get(ATTR_AREA):
            area_id = chore_list.area_id_for(call.data[ATTR_AREA])
            if area_id is None:
                raise _error("unknown_area", area=call.data[ATTR_AREA])
        try:
            await chore_list.async_add_chore(
                call.data[ATTR_NAME],
                frequency=call.data[ATTR_FREQUENCY],
                unit=call.data[ATTR_UNIT],
                owner_mode=call.data.get(ATTR_OWNER_MODE) or default_owner_mode(people),
                people=people,
                helper=helper,
                area_id=area_id,
                next_due=call.data.get(ATTR_NEXT_DUE),
                notes=call.data[ATTR_NOTES],
            )
        except ChoreError as err:
            raise _error(str(err)) from err

    hass.services.async_register(
        DOMAIN, SERVICE_COMPLETE_CHORE, complete_chore, schema=COMPLETE_SCHEMA
    )
    hass.services.async_register(DOMAIN, SERVICE_ADD_CHORE, add_chore, schema=ADD_SCHEMA)
