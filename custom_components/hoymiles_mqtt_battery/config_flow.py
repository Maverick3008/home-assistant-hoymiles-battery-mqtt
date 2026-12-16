"""Config flow for Hoymiles MQTT Battery."""
from __future__ import annotations
import math
from homeassistant.components import mqtt
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import selector
from .const import *
from .hub import HoymilesMqttHub

def battery_schema(defaults=None):
    d=defaults or {}
    return vol.Schema({
        vol.Required(CONF_DEVICE_NAME, default=d.get(CONF_DEVICE_NAME,"Hoymiles Akku")): str,
        vol.Required(CONF_SERIAL, default=d.get(CONF_SERIAL,"")): str,
        vol.Required(CONF_MODEL, default=d.get(CONF_MODEL,MODEL_MS_A2)): selector.SelectSelector(selector.SelectSelectorConfig(options=MODELS, mode=selector.SelectSelectorMode.DROPDOWN)),
        vol.Required(CONF_CAPACITY_KWH, default=d.get(CONF_CAPACITY_KWH,DEFAULT_CAPACITY_KWH)): vol.Coerce(float),
        vol.Optional(CONF_INVERT_POWER, default=d.get(CONF_INVERT_POWER,DEFAULT_INVERT_POWER)): bool,
    })

def global_schema(defaults=None):
    d=defaults or {}
    return vol.Schema({
        vol.Required(CONF_BASE_TOPIC, default=d.get(CONF_BASE_TOPIC,DEFAULT_BASE_TOPIC)): str,
        vol.Required(CONF_GROUP_NAME, default=d.get(CONF_GROUP_NAME,DEFAULT_GROUP_NAME)): str,
        vol.Optional(CONF_CREATE_GROUP_SENSORS, default=d.get(CONF_CREATE_GROUP_SENSORS,True)): bool,
        vol.Optional(CONF_CREATE_INDIVIDUAL_SPLIT_POWER, default=d.get(CONF_CREATE_INDIVIDUAL_SPLIT_POWER,True)): bool,
        vol.Optional(CONF_ENABLE_DIAGNOSTICS, default=d.get(CONF_ENABLE_DIAGNOSTICS,True)): bool,
        vol.Optional("evcc_enabled", default=d.get("evcc_enabled", False)): bool,
        vol.Optional("evcc_watts", default=d.get("evcc_watts", 500)): vol.All(
            vol.Coerce(int), vol.Range(min=1, max=2000)
        ),
        vol.Optional("evcc_grid", default=d.get("evcc_grid", "")): str,
        vol.Optional("source", default=d.get("source", "auto")): str,
        **{vol.Optional(k, default=d.get(k, False)): bool for k in ("electrical", "counters", "system_values", "heating")},
    })

def _battery_error(data, existing):
    serial = HoymilesMqttHub.normalize_serial(data[CONF_SERIAL]).strip()
    data[CONF_SERIAL] = serial
    if not serial or any(char in serial for char in "/+#"):
        return "invalid_serial"
    if any(HoymilesMqttHub.normalize_serial(b[CONF_SERIAL]) == serial for b in existing):
        return "duplicate_serial"
    capacity = float(data[CONF_CAPACITY_KWH])
    if not math.isfinite(capacity) or capacity <= 0:
        return "invalid_capacity"
    return None


def _connection_error(hass, values):
    topic = values.get(CONF_BASE_TOPIC, DEFAULT_BASE_TOPIC).strip("/")
    if not topic or "+" in topic or "#" in topic:
        return "invalid_topic"
    try:
        if mqtt.is_connected(hass):
            return None
    except (KeyError, AttributeError):
        pass
    return "mqtt_offline"


def _other_batteries(hass, own_id=None):
    return [
        battery
        for entry in hass.config_entries.async_entries(DOMAIN)
        if entry.entry_id != own_id
        for battery in entry.options.get(CONF_BATTERIES, entry.data.get(CONF_BATTERIES, []))
    ]


class Flow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION=1
    def __init__(self): self.data={}; self.batteries=[]
    async def async_step_user(self,user_input=None):
        if user_input is not None:
            if error := _connection_error(self.hass, user_input):
                return self.async_show_form(step_id="user", data_schema=global_schema(user_input), errors={"base": error})
            self.data.update(user_input)
            return await self.async_step_battery()
        return self.async_show_form(step_id="user",data_schema=global_schema())
    async def async_step_battery(self,user_input=None):
        if user_input is not None:
            if error := _battery_error(user_input, _other_batteries(self.hass)):
                return self.async_show_form(step_id="battery", data_schema=battery_schema(user_input), errors={"base": error})
            serial = user_input[CONF_SERIAL]
            await self.async_set_unique_id(f"hoymiles_mqtt_battery_{serial}"); self._abort_if_unique_id_configured()
            user_input[CONF_SERIAL]=serial; self.batteries.append(user_input); self.data[CONF_BATTERIES]=self.batteries
            return self.async_create_entry(title=self.data.get(CONF_GROUP_NAME,DEFAULT_GROUP_NAME),data=self.data)
        return self.async_show_form(step_id="battery",data_schema=battery_schema())
    @staticmethod
    @callback
    def async_get_options_flow(config_entry): return OptionsFlow(config_entry)

class OptionsFlow(config_entries.OptionsFlow):
    def __init__(self, entry): self.entry=entry; self.config={**entry.data,**entry.options}; self.batteries=list(self.config.get(CONF_BATTERIES,[]))

    async def async_step_init(self, user_input=None):
        choices = ["settings", "add"]
        if self.batteries:
            choices.append("remove")
        return self.async_show_menu(step_id="init", menu_options=choices)

    def _save(self):
        self.config[CONF_BATTERIES] = self.batteries
        return self.async_create_entry(title="", data=self.config)

    async def async_step_settings(self, user_input=None):
        errors = {}
        if user_input is not None:
            if error := _connection_error(self.hass, user_input):
                errors["base"] = error
            else:
                self.config.update(user_input)
                return self._save()
        return self.async_show_form(
            step_id="settings",
            data_schema=global_schema(user_input or self.config),
            errors=errors,
            last_step=True,
        )

    async def async_step_add(self,user_input=None):
        if user_input is not None:
            if error := _battery_error(user_input, self.batteries + _other_batteries(self.hass, self.entry.entry_id)):
                return self.async_show_form(step_id="add", last_step=True, data_schema=battery_schema(user_input), errors={"base": error})
            self.batteries.append(user_input)
            return self._save()
        return self.async_show_form(step_id="add", last_step=True, data_schema=battery_schema())
    async def async_step_remove(self,user_input=None):
        if not self.batteries: return await self.async_step_init()
        if user_input is not None: self.batteries=[b for b in self.batteries if b[CONF_SERIAL]!=user_input[CONF_SERIAL]]; return self._save()
        opts={b[CONF_SERIAL]:f"{b.get(CONF_DEVICE_NAME,b[CONF_SERIAL])} ({b[CONF_SERIAL]})" for b in self.batteries}
        return self.async_show_form(step_id="remove", last_step=True, data_schema=vol.Schema({vol.Required(CONF_SERIAL): selector.SelectSelector(selector.SelectSelectorConfig(options=[{"value":k,"label":v} for k,v in opts.items()]))}))
