"""Simulate broker traffic without real battery commands."""
import asyncio
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from custom_components.hoymiles_mqtt_battery.hub import HoymilesMqttHub, mqtt


def simulate(source="B", devices=2, **config):
    hub = HoymilesMqttHub(Mock(), {
        "source": source, "evcc_enabled": True, "batteries": [
            {"serial": "A", "capacity_kwh": 2},
            {"serial": "B", "capacity_kwh": 3},
        ][:devices], **config,
    })
    for serial in "AB"[:devices]:
        hub._handle_message(serial, "system/state", '{"ems_mode":"general"}')
    hub._handle_message("A", "quick/state", '{"soc":20,"bat_p":30}')
    if devices == 2:
        hub._handle_message("B", "quick/state", '{"soc":80,"bat_p":-100}')
    return hub


def send(hub, mode, retained=False):
    return hub.evcc.command(SimpleNamespace(payload=mode, retain=retained))


class TestEvcc:
    def setup_method(self):
        self.publish = AsyncMock()
        self.connected = Mock(return_value=True)
        self.broker = patch.multiple(mqtt, async_publish=self.publish, is_connected=self.connected)
        self.broker.start()

    def teardown_method(self):
        self.broker.stop()

    def messages(self):
        return [(c.args[1], c.args[2]) for c in self.publish.await_args_list]

    def test_meter(self):
        h = simulate()
        asyncio.run(h.evcc.tick(None))
        assert dict(self.messages()) == {
            "hoymiles/evcc/A/power": "-70.0", "hoymiles/evcc/A/soc": "56.0",
            "hoymiles/evcc/A/capacity": "5.0", "hoymiles/evcc/A/mode": "1",
        }

    def test_master_and_manual_lock(self):
        h = simulate()
        asyncio.run(send(h, "3"))
        assert [v for _, v in self.messages()] == ["mqtt_ctrl", "-500.0"]
        assert all("/MSA-B/" in t for t, _ in self.messages())
        for fn in (h.async_set_power_control("B", 300), h.async_set_ems_mode("B", "general")):
            try:
                asyncio.run(fn)
            except ValueError:
                continue
            raise AssertionError("manual write during evcc control")
        asyncio.run(h._async_keepalive(None))
        assert len(self.messages()) == 2
        asyncio.run(send(h, "2"))
        assert self.messages()[-1][1] == "0.0"
        asyncio.run(send(h, "1"))
        assert self.messages()[-1][1] == "general"

    def test_lease(self):
        h = simulate("independent", evcc_watts=999)
        asyncio.run(send(h, "3"))
        assert [v for _, v in self.messages()].count("-499.0") == 2
        h.evcc.deadline = 0
        asyncio.run(h.evcc.tick(None))
        assert not h.evcc.previous
        assert [v for _, v in self.messages()].count("general") == 2

    def test_no_takeover(self):
        asyncio.run(send(simulate("auto"), "3"))
        h = simulate()
        asyncio.run(send(h, "3", True))
        asyncio.run(send(h, "5"))
        h._handle_message("B", "system/state", '{"ems_mode":"mqtt_ctrl"}')
        asyncio.run(send(h, "3"))
        self.publish.assert_not_awaited()

    def test_disconnect(self):
        h = simulate(devices=1)
        asyncio.run(send(h, "3"))
        self.connected.return_value = False
        asyncio.run(h.evcc.tick(None))
        assert h.battery_value("A", "power_control") is None
        self.connected.return_value = True
        asyncio.run(h.evcc.tick(None))
        assert not h.evcc.previous
        assert h.battery_value("A", "ems_mode") == "general"

    def test_stale(self):
        h = simulate()
        asyncio.run(send(h, "3"))
        h.evcc.seen["A", "soc"] -= 61
        asyncio.run(h.evcc.tick(None))
        assert self.messages()[-1][1] == "general"

    def test_hold_surplus(self):
        h = simulate(evcc_grid="sensor.grid")
        h.hass.states.get.return_value = SimpleNamespace(
            attributes={"unit_of_measurement": "W"}, state="-300",
            last_reported=datetime.now(timezone.utc))
        asyncio.run(send(h, "2"))
        h.evcc.changed -= 6
        assert h.evcc.watts() == 270
        asyncio.run(h.async_stop())
        assert not h.evcc.previous

    def test_disabled(self):
        h = simulate(evcc_enabled=False)
        assert h.evcc is None
        asyncio.run(h.async_set_ems_mode("A", "mqtt_ctrl"))
        asyncio.run(h.async_set_power_control("A", 600))
        asyncio.run(h._async_keepalive(None))
        assert [v for _, v in self.messages()] == ["mqtt_ctrl", "600.0", "600.0"]
