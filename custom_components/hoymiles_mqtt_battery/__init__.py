"""Hoymiles MQTT Battery integration."""
from __future__ import annotations

from typing import Any
import asyncio
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import DATA_HUB, DOMAIN, PLATFORMS
from .hub import HoymilesMqttHub


def entry_config(entry: ConfigEntry) -> dict[str, Any]:
    """Return the active config for a config entry."""
    return {**entry.data, **entry.options}


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Hoymiles MQTT Battery from a config entry."""
    hub = HoymilesMqttHub(hass, entry_config(entry))
    entry.runtime_data = hub
    try:
        if hub.evcc:
            await hub.evcc.load_recovery(Store(hass, 1, f"{DOMAIN}.evcc.{entry.entry_id}"))
        await hub.async_start()
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    except (Exception, asyncio.CancelledError):
        await hub.async_stop()
        raise
    entry.async_on_unload(entry.add_update_listener(async_reload_entry))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        await entry.runtime_data.async_stop()
    return unload_ok


async def async_reload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload a config entry after options changed."""
    await hass.config_entries.async_reload(entry.entry_id)
