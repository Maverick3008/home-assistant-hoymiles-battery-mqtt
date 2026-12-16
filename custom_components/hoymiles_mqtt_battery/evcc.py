"""Optional evcc battery meter with time-limited MQTT control."""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
import logging
from time import monotonic

from homeassistant.components import mqtt
from homeassistant.helpers.event import async_track_time_interval

from .const import (
    CONF_SERIAL, EMS_MODE_GENERAL, EMS_MODE_MQTT_CONTROL, EMS_MODE_TOU_PLAN,
    GROUP_VALUE_POWER_RAW, GROUP_VALUE_SOC, JSON_BATTERY_POWER, JSON_EMS_MODE,
    JSON_SOC, QUICK_TOPIC, SYSTEM_TOPIC, VALUE_EMS_MODE, VALUE_POWER_CONTROL,
)

_LOG = logging.getLogger(__name__)
LEASE = 45
FRESH = 60


class EvccBridge:
    def __init__(self, hub):
        self.hub = hub
        self.serials = [b[CONF_SERIAL] for b in hub.batteries]
        self.root = "hoymiles/evcc/" + self.serials[0]
        self.limit = min(2000, max(1, int(hub.config.get("evcc_watts", 500))))
        self.grid = hub.config.get("evcc_grid", "").strip()
        self.previous = {}
        self.seen = {}
        self.reported = {}
        self.deadline = 0
        self.mode = "1"
        self.closed = False

    async def start(self):
        hub = self.hub
        hub._unsubscribers.append(await mqtt.async_subscribe(
            hub.hass, self.root + "/set", self.command, qos=0
        ))
        hub._unsubscribers.append(async_track_time_interval(
            hub.hass, self.tick, timedelta(seconds=5)
        ))

    def observe(self, serial, suffix, data):
        if suffix == QUICK_TOPIC:
            for field in (JSON_SOC, JSON_BATTERY_POWER):
                if field in data:
                    self.seen[serial, field] = monotonic()
        if suffix == SYSTEM_TOPIC and JSON_EMS_MODE in data:
            self.reported[serial] = (data[JSON_EMS_MODE], monotonic())

    def ready(self):
        now = monotonic()
        return all(
            now - self.seen.get((s, key), -float("inf")) < FRESH
            for s in self.serials for key in (JSON_SOC, JSON_BATTERY_POWER)
        ) and all(self.hub.group_value(k) is not None for k in (
            GROUP_VALUE_SOC, GROUP_VALUE_POWER_RAW, "capacity"
        ))

    def targets(self):
        if len(self.serials) == 1:
            return self.serials
        source = self.hub.config.get("source", "auto").strip()
        if source.lower() == "independent":
            return self.serials
        # Auto-detection is for metering only. Never guess a write target.
        master = self.hub.normalize_serial(source)
        return [master] if master in self.serials else []

    async def command(self, msg):
        if msg.retain:
            return
        received = monotonic()
        async with self.hub.control_lock:
            if self.closed:
                return
            if msg.payload not in ("2", "3") or received + LEASE <= monotonic():
                await self.release()
                return
            if self.previous and (self.mode == "1" or received >= self.deadline):
                await self.release()
                return
            self.deadline = received + LEASE
            if self.mode != msg.payload:
                self.changed = monotonic()
            self.mode = msg.payload
            await self.apply()

    def watts(self):
        if self.mode == "3":
            return self.limit
        # A zero setpoint freezes both directions. Only use measured surplus
        # with a recent signed grid meter and reserve 100 W for fluctuations.
        if monotonic() - self.changed < 5 or not self.grid.startswith("sensor."):
            return 0
        state = self.hub.hass.states.get(self.grid)
        if not state or state.attributes.get("unit_of_measurement") != "W":
            return 0
        age = (datetime.now(timezone.utc) - state.last_reported).total_seconds()
        grid = self.hub._as_float(state.state)
        if grid is None or not 0 <= age < 15:
            return 0
        charging = self.hub.group_value(GROUP_VALUE_POWER_RAW)
        return max(0, min(self.limit, int(charging - grid - 100)))

    async def apply(self):
        hub = self.hub
        targets = self.targets()
        if (not targets or monotonic() >= self.deadline or not self.ready()
                or not mqtt.is_connected(hub.hass)):
            await self.release()
            return
        if not self.previous:
            for s in targets:
                mode, when = self.reported.get(s, (None, 0))
                if (mode not in (EMS_MODE_GENERAL, EMS_MODE_TOU_PLAN)
                        or monotonic() - when > 300
                        or hub.battery_value(s, VALUE_EMS_MODE) != mode):
                    return
            self.previous = {s: self.reported[s][0] for s in targets}
        try:
            async with asyncio.timeout(4):
                share = self.watts() // len(targets)
                for s in targets:
                    if hub.battery_value(s, VALUE_EMS_MODE) != EMS_MODE_MQTT_CONTROL:
                        await hub._write_ems_mode(s, EMS_MODE_MQTT_CONTROL)
                    await hub._write_power_control(s, -share)
        except Exception:
            _LOG.exception("EVCC failed to set battery power")
            await self.release()

    async def release(self):
        self.mode = "1"
        self.deadline = 0
        hub = self.hub
        for s, mode in list(self.previous.items()):
            # Never let the manual keepalive replay an expired charge request.
            hub._values[s].pop(VALUE_POWER_CONTROL, None)
            if not mqtt.is_connected(hub.hass):
                continue
            try:
                async with asyncio.timeout(4):
                    await hub._write_power_control(s, 0)
                    await hub._write_ems_mode(s, mode)
                del self.previous[s]
                self.reported.pop(s, None)
            except Exception:
                _LOG.exception("EVCC could not restore EMS mode, retrying")

    async def tick(self, _now):
        hub = self.hub
        async with hub.control_lock:
            if self.closed:
                return
            if self.previous:
                if self.mode == "1":
                    await self.release()
                else:
                    await self.apply()
            if not self.ready() or not mqtt.is_connected(hub.hass):
                return
            values = {
                "power": -hub.group_value(GROUP_VALUE_POWER_RAW),
                "soc": hub.group_value(GROUP_VALUE_SOC),
                "capacity": hub.group_value("capacity"),
                "mode": self.mode if self.previous else "1",
            }
        for key, value in values.items():
            await mqtt.async_publish(hub.hass, f"{self.root}/{key}", str(value),
                                     qos=0, retain=False)

    async def stop(self):
        self.closed = True
        async with self.hub.control_lock:
            await self.release()
