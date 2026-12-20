"""Family Chore Tracker: shared, repeating chores as Home Assistant to-do lists."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import area_registry as ar, config_validation as cv
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.storage import Store
from homeassistant.helpers.typing import ConfigType
from homeassistant.loader import async_get_integration

from .const import (
    CONF_REMINDER_TIME,
    DEFAULT_REMINDER_TIME,
    DOMAIN,
    STORAGE_KEY,
    STORAGE_VERSION,
)
from .card_loader import (
    async_register_card,
    async_remove_card_resource,
    unregister_page_script,
)
from .manager import ChoreList
from .services import async_setup_services

PLATFORMS: list[Platform] = [Platform.SELECT, Platform.SENSOR, Platform.TODO]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

type ChoreTrackerConfigEntry = ConfigEntry[ChoreList]


CARD_FILE = Path(__file__).parent / "frontend" / "family-chore-tracker-card.js"
CARD_URL = f"/{DOMAIN}/family-chore-tracker-card.js"
# The version makes browsers load the new file after an update.
DATA_CARD_SCRIPT = f"{DOMAIN}_card_script"


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the integration's actions and serve its dashboard cards."""
    async_setup_services(hass)
    # A static path can't be removed, so register it once per run.
    await hass.http.async_register_static_paths(
        [StaticPathConfig(CARD_URL, str(CARD_FILE), False)]
    )
    version = (await async_get_integration(hass, DOMAIN)).version
    hass.data[DATA_CARD_SCRIPT] = f"{CARD_URL}?v={version}"
    return True


async def async_setup_entry(
    hass: HomeAssistant, entry: ChoreTrackerConfigEntry
) -> bool:
    """Set up the chore list."""
    # Load the dashboard cards: as a dashboard resource where the dashboards
    # keep their resources in storage, else as an extra script on every page.
    await async_register_card(hass, hass.data[DATA_CARD_SCRIPT])
    chore_list = ChoreList(hass, entry)
    await chore_list.async_load()
    entry.runtime_data = chore_list

    # Areas show in chore descriptions and in the area filter.
    @callback
    def _areas_changed(_event: Event) -> None:
        chore_list.async_notify()

    entry.async_on_unload(
        hass.bus.async_listen(ar.EVENT_AREA_REGISTRY_UPDATED, _areas_changed)
    )

    # Just after midnight, drop missed times and refresh the due counts.
    @callback
    def _midnight(_now: datetime) -> None:
        entry.async_create_task(hass, chore_list.async_roll_forward())

    entry.async_on_unload(
        async_track_time_change(hass, _midnight, hour=0, minute=0, second=5)
    )

    # Fire "chore due" events once a day at the reminder time.
    hour, minute, second = _parse_time(
        entry.options.get(CONF_REMINDER_TIME, DEFAULT_REMINDER_TIME)
    )

    @callback
    def _reminder(_now: datetime) -> None:
        chore_list.async_fire_due_events()

    entry.async_on_unload(
        async_track_time_change(
            hass, _reminder, hour=hour, minute=minute, second=second
        )
    )

    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


def _parse_time(value: str) -> tuple[int, int, int]:
    """Turn 'HH:MM' or 'HH:MM:SS' into numbers."""
    parts = [int(p) for p in str(value).split(":")]
    while len(parts) < 3:
        parts.append(0)
    return parts[0], parts[1], parts[2]


async def _async_update_listener(
    hass: HomeAssistant, entry: ChoreTrackerConfigEntry
) -> None:
    """Reload when the list's settings change."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(
    hass: HomeAssistant, entry: ChoreTrackerConfigEntry
) -> bool:
    """Unload the chore list."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        unregister_page_script(hass, hass.data[DATA_CARD_SCRIPT])
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Delete the stored chores when the list is deleted."""
    await Store(hass, STORAGE_VERSION, STORAGE_KEY).async_remove()
    await async_remove_card_resource(hass, CARD_URL)
