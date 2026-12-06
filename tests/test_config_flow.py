"""Test setup, options, group membership and invalid MQTT numbers."""
import asyncio
from unittest.mock import AsyncMock, Mock, patch
from types import SimpleNamespace
import pytest
from custom_components.hoymiles_mqtt_battery import config_flow as f
from custom_components.hoymiles_mqtt_battery.hub import HoymilesMqttHub


def test_flow():
    asyncio.run(check_flow())


async def check_flow():
    flow = f.Flow()
    flow.async_set_unique_id = AsyncMock()
    flow._abort_if_unique_id_configured = Mock()
    flow.async_show_form = flow.async_create_entry = lambda **kw: kw
    assert (await flow.async_step_user())["step_id"] == "user"
    assert (await flow.async_step_user({}))["step_id"] == "battery"
    data = {f.CONF_SERIAL: "MSA-123", f.CONF_CAPACITY_KWH: 2.0}
    for key, bad in ((f.CONF_SERIAL, "MSA-"), (f.CONF_SERIAL, "a/#"), (f.CONF_CAPACITY_KWH, 0), (f.CONF_CAPACITY_KWH, "nan")):
        assert (await flow.async_step_battery({**data, key: bad}))["errors"]
    entry = await flow.async_step_battery(dict(data))
    flow.async_set_unique_id.assert_awaited_once_with("hoymiles_mqtt_battery_123")
    flow._abort_if_unique_id_configured.assert_called_once()
    opt = flow.async_get_options_flow(SimpleNamespace(data=entry["data"], options={}))
    opt.async_show_form = opt.async_create_entry = flow.async_show_form
    assert (await opt.async_step_init())["step_id"] == "init"
    assert (await opt.async_step_init({}))["step_id"] == "menu"
    assert (await opt.async_step_menu({"action": "add"}))["step_id"] == "add"
    assert (await opt.async_step_add(dict(data)))["errors"]["base"] == "duplicate_serial"
    new = {**data, f.CONF_SERIAL: "456"}
    assert (await opt.async_step_add(new))["step_id"] == "menu"
    assert (await opt.async_step_menu({"action": "remove"}))["step_id"] == "remove"
    await opt.async_step_remove(new)
    saved = await opt.async_step_menu({"action": "finish"})
    assert [b[f.CONF_SERIAL] for b in saved["data"][f.CONF_BATTERIES]] == ["123"]
    opt.batteries = []
    assert (await opt.async_step_remove())["step_id"] == "menu"


def test_invalid_power_never_published():
    hub = HoymilesMqttHub(Mock(), {f.CONF_BATTERIES: []})
    with patch("custom_components.hoymiles_mqtt_battery.hub.mqtt.async_publish", new_callable=AsyncMock) as publish:
        for value in ("nan", "inf", "-inf"):
            assert hub._as_float(value) is None
            with pytest.raises(ValueError):
                asyncio.run(hub.async_set_power_control("123", value))
        publish.assert_not_awaited()
