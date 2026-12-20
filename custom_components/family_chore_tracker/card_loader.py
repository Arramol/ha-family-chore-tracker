"""Load the dashboard cards: as a dashboard resource, or as an extra page script."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.components.frontend import add_extra_js_url, remove_extra_js_url
from homeassistant.components.lovelace.const import LOVELACE_DATA
from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)

MODE_STORAGE = "storage"


def _base(url: str) -> str:
    return url.split("?", 1)[0]


async def _storage_resources(hass: HomeAssistant) -> Any | None:
    """Return the dashboard resources when they are kept by the UI, else None.

    Resources written in YAML (`lovelace: resource_mode: yaml`) are left alone.
    """
    data = hass.data.get(LOVELACE_DATA)
    if data is None or getattr(data, "resource_mode", None) != MODE_STORAGE:
        return None
    resources = data.resources
    if not getattr(resources, "loaded", True):
        await resources.async_load()
        resources.loaded = True
    return resources


async def async_register_card(hass: HomeAssistant, url: str) -> bool:
    """Make sure the dashboards load the card script at `url`.

    In storage mode this adds the card as a dashboard resource, which the
    dashboards and the Add card menu load on every device. An existing
    resource for the card (added by hand or by an older version) is updated
    to the new version instead of being added twice. Returns True when the
    resource is in place; otherwise the card is loaded as an extra page script.
    """
    try:
        resources = await _storage_resources(hass)
        if resources is not None:
            ours = [
                item
                for item in resources.async_items()
                if _base(item.get("url", "")) == _base(url)
            ]
            if not ours:
                await resources.async_create_item({"res_type": "module", "url": url})
            else:
                first, *extra = ours
                if first.get("url") != url or first.get("type") != "module":
                    await resources.async_update_item(
                        first["id"], {"res_type": "module", "url": url}
                    )
                for item in extra:
                    await resources.async_delete_item(item["id"])
            return True
    except Exception:  # noqa: BLE001 - the extra page script still loads the card
        _LOGGER.warning(
            "Couldn't add the chore cards as a dashboard resource; "
            "loading them as an extra page script instead",
            exc_info=True,
        )
    add_extra_js_url(hass, url)
    return False


def unregister_page_script(hass: HomeAssistant, url: str) -> None:
    """Stop loading the card as an extra page script, if it was."""
    try:
        remove_extra_js_url(hass, url)
    except (KeyError, ValueError):
        pass


async def async_remove_card_resource(hass: HomeAssistant, url: str) -> None:
    """Remove the card's dashboard resource when the integration is removed."""
    try:
        resources = await _storage_resources(hass)
        if resources is None:
            return
        for item in list(resources.async_items()):
            if _base(item.get("url", "")) == _base(url):
                await resources.async_delete_item(item["id"])
    except Exception:  # noqa: BLE001 - removal is best effort
        _LOGGER.debug("Couldn't remove the chore card resource", exc_info=True)
