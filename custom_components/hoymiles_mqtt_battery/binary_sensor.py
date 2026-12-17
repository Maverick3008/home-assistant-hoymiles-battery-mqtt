"""Heater states and evcc group diagnostics."""
from homeassistant.const import EntityCategory
from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo

from .const import CONF_CREATE_GROUP_SENSORS, CONF_GROUP_NAME, CONF_SERIAL, DEFAULT_GROUP_NAME, DOMAIN
from .sensor import _group_key


async def async_setup_entry(hass, entry, async_add_entities):
    hub = entry.runtime_data
    if hub.evcc:
        group = _group_key(er.async_get(hass), entry.entry_id)
        async_add_entities([EvccStatus(hub, group, key, icon) for key, icon in (
            ("evcc_active", "mdi:remote"),
            ("evcc_connected", "mdi:connection"),
            ("evcc_failsafe", "mdi:shield-alert"),
            ("evcc_hold", "mdi:battery-lock"),
        )])
    if not hub.config.get("heating"):
        return
    entities = [Heater(hub, b[CONF_SERIAL], "heat") for b in hub.batteries]
    if hub.config.get(CONF_CREATE_GROUP_SENSORS, True):
        group = _group_key(er.async_get(hass), entry.entry_id)
        entities.append(Heater(hub, group, "heat", True))
        if hub.config.get("system_values"):
            entities.append(Heater(hub, group, "sys_heat", True))
    async_add_entities(entities)


class Status(BinarySensorEntity):
    _attr_should_poll = False
    _attr_has_entity_name = True

    def __init__(self, hub, identity, key, group=False):
        self.hub = hub
        self._attr_translation_key = key
        self._attr_unique_id = f"{DOMAIN}_{identity}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, identity)}, manufacturer="Hoymiles",
            name=hub.config.get(CONF_GROUP_NAME, DEFAULT_GROUP_NAME) if group else hub.battery_name(identity),
        )

    async def async_added_to_hass(self):
        self._attr_is_on = self.read()
        self.async_on_remove(self.hub.async_add_listener(self._update))

    @callback
    def _update(self):
        value = self.read()
        if self._attr_is_on != value:
            self._attr_is_on = value
            self.async_write_ha_state()


class Heater(Status):
    _attr_icon = "mdi:radiator"

    def __init__(self, hub, identity, key, group=False):
        super().__init__(hub, identity, key, group)
        self.read = lambda: hub.group_value(key) if group else hub.battery_value(identity, key)


class EvccStatus(Status):
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, hub, identity, key, icon):
        super().__init__(hub, identity, key, True)
        self._attr_icon = icon
        self.read = lambda: hub.evcc.diagnostics[key]
