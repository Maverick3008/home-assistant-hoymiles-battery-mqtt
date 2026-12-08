"""Test setup, options, group membership and invalid MQTT numbers."""
import asyncio
from unittest.mock import AsyncMock, Mock, patch
from types import SimpleNamespace
import pytest
from custom_components.hoymiles_mqtt_battery import config_flow as f
from custom_components.hoymiles_mqtt_battery.hub import HoymilesMqttHub


def test_flow():
    with patch.object(f.mqtt, "is_connected", return_value=True):
        asyncio.run(check_flow())


async def check_flow():
    flow = f.Flow()
    flow.hass = Mock()
    flow.async_show_form = lambda **kw: kw
    other = SimpleNamespace(entry_id="other", options={}, data={f.CONF_BATTERIES: [{f.CONF_SERIAL: "999"}]})
    flow.hass.config_entries.async_entries.return_value = [other]
    with patch.object(f.mqtt, "is_connected", side_effect=KeyError):
        assert (await flow.async_step_user({}))["errors"]["base"] == "mqtt_offline"
    with patch.object(f.mqtt, "is_connected", return_value=False):
        assert f._connection_error(flow.hass, {}) == "mqtt_offline"

    flow.async_set_unique_id = AsyncMock()
    flow._abort_if_unique_id_configured = Mock()
    flow.async_show_form = flow.async_create_entry = lambda **kw: kw
    assert (await flow.async_step_user())["step_id"] == "user"
    assert (await flow.async_step_user({}))["step_id"] == "battery"
    data = {f.CONF_SERIAL: "MSA-123", f.CONF_CAPACITY_KWH: 2.0}
    for key, bad in ((f.CONF_SERIAL, "MSA-"), (f.CONF_SERIAL, "a/#"), (f.CONF_CAPACITY_KWH, 0), (f.CONF_CAPACITY_KWH, "nan")):
        assert (await flow.async_step_battery({**data, key: bad}))["errors"]
    assert (await flow.async_step_battery({**data, f.CONF_SERIAL: "999"}))["errors"]["base"] == "duplicate_serial"
    entry = await flow.async_step_battery(dict(data))
    flow.async_set_unique_id.assert_awaited_once_with("hoymiles_mqtt_battery_123")
    flow._abort_if_unique_id_configured.assert_called_once()
    opt = flow.async_get_options_flow(SimpleNamespace(entry_id="mine", data=entry["data"], options={}))
    opt.hass = flow.hass
    flow.hass.config_entries.async_entries.return_value = [other, opt.entry]
    assert f._other_batteries(flow.hass, "mine") == other.data[f.CONF_BATTERIES]
    opt.async_show_form = opt.async_create_entry = flow.async_show_form
    opt.async_show_menu = flow.async_show_form
    menu = await opt.async_step_init()
    assert menu["step_id"] == "init"
    assert menu["menu_options"] == ["settings", "add", "remove"]
    assert (await opt.async_step_settings())["last_step"]
    assert (await opt.async_step_settings({f.CONF_BASE_TOPIC: "#"}))["errors"]["base"] == "invalid_topic"
    saved = await opt.async_step_settings({"electrical": True})
    assert saved["data"]["electrical"] is True
    assert [b[f.CONF_SERIAL] for b in saved["data"][f.CONF_BATTERIES]] == ["123"]
    assert (await opt.async_step_add())["step_id"] == "add"
    assert (await opt.async_step_add(dict(data)))["errors"]["base"] == "duplicate_serial"
    new = {**data, f.CONF_SERIAL: "456"}
    added = await opt.async_step_add(new)
    assert [b[f.CONF_SERIAL] for b in added["data"][f.CONF_BATTERIES]] == ["123", "456"]
    assert (await opt.async_step_remove())["step_id"] == "remove"
    saved = await opt.async_step_remove(new)
    assert [b[f.CONF_SERIAL] for b in saved["data"][f.CONF_BATTERIES]] == ["123"]
    opt.batteries = []
    assert (await opt.async_step_remove())["menu_options"] == ["settings", "add"]


def test_invalid_power_never_published():
    hub = HoymilesMqttHub(Mock(), {f.CONF_BATTERIES: []})
    with patch("custom_components.hoymiles_mqtt_battery.hub.mqtt.async_publish", new_callable=AsyncMock) as publish:
        for value in ("nan", "inf", "-inf"):
            assert hub._as_float(value) is None
            with pytest.raises(ValueError):
                asyncio.run(hub.async_set_power_control("123", value))
        publish.assert_not_awaited()


def test_group_ownership():
    from custom_components.hoymiles_mqtt_battery.sensor import _group_key, GROUP_DESCS, GroupSensor
    registry = Mock()
    registry.async_get_entity_id.return_value = "sensor.original"
    registry.async_get.return_value.config_entry_id = "one"
    assert _group_key(registry, "one") == "group"
    assert _group_key(registry, "two") == "group_two"
    hub = SimpleNamespace(config={})
    for desc in GROUP_DESCS:
        first = GroupSensor(hub, Mock(), desc, "group")
        second = GroupSensor(hub, Mock(), desc, "group_two")
        assert first.unique_id == f"{f.DOMAIN}_group_{desc.key}"
        assert first.unique_id != second.unique_id
        assert first.device_info["identifiers"] != second.device_info["identifiers"]
    registry.async_get_entity_id.return_value = None
    assert _group_key(registry, "one") == "group_one"
