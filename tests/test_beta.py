"""Two-device MQTT regression tests with synthetic identifiers."""
import json
from custom_components.hoymiles_mqtt_battery.hub import HoymilesMqttHub


def make():
    hub = HoymilesMqttHub(None, {"batteries": [
        {"serial": "A", "capacity_kwh": 2}, {"serial": "B", "capacity_kwh": 3}]})

    def send(unit, topic, **data):
        hub._handle_message(unit, topic + "/state", json.dumps(data))

    return hub, send


def test_master():
    hub, send = make()
    send("A", "quick", soc=10, bat_p=0, heat=False)
    assert hub.group_value("group_soc") is None
    assert hub.group_value("group_power_raw") is None
    assert hub.group_value("heat") is None
    send("B", "quick", soc=9.6, sys_soc=9.8, heat=False, bat_p=0, sys_grid_p=426.6)
    send("B", "system", chg_e=4160, plug_in_e=4270)
    send("A", "system", chg_e=2288)
    assert hub.group_value("group_soc") == 9.8
    assert hub.group_value("sys_grid_p") == 426.6
    assert hub.group_value("group_charge_today") == 4160
    assert hub.individual("B", "charge_today") is None
    assert hub.group_value("plug_in_e") == 4270
    assert hub.group_value("heat") is False
    send("A", "device", bat_temp=22, grid=[{"type": "grid_on", "etin": 1098032}])
    send("B", "device", bat_temp=25, bat_v=19.2, grid=[
        None, {"type": "inv", "etin": 743736}, {"type": "grid_on", "etin": 1622612, "f": 50.01}])
    assert hub.group_value("grid_on_etin") == 1622612
    assert hub.individual("B", "grid_on_f") == 50.01
    assert hub.group_value("temp_mean") == 23.5
    send("A", "quick", sys_soc=10)
    assert hub.group_value("group_charge_today") is None
    hub.config["source"] = "MSA-B"
    assert hub.group_value("group_charge_today") == 4160


def test_independent():
    hub, send = make()
    hub.config["source"] = "independent"
    send("A", "quick", soc=20, bat_p=30, grid_on_p=31, heat=True)
    send("B", "quick", soc=80, bat_p=-100)
    assert hub.group_value("group_soc") == 56
    assert hub.group_value("stored") == 2.8
    assert hub.group_value("group_power_raw") == 70
    assert hub.group_value("group_battery_state") == "charge"
    assert hub.group_value("heat") is True
    send("A", "device", grid=[{"type": "grid_on", "p": 22}])
    assert hub.individual("A", "grid_on_p_fast") == 31
    assert hub.individual("A", "grid_on_p") == 22
    send("A", "system", chg_e=100)
    assert hub.group_value("group_charge_today") is None
    send("B", "system", chg_e=200)
    assert hub.group_value("group_charge_today") == 300
    send("A", "quick", soc="unknown")
    assert hub.group_value("group_soc") is None
