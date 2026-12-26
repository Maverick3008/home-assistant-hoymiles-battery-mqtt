"""Optional evcc battery meter with time-limited MQTT control."""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
import logging
from time import monotonic, time

from homeassistant.components import mqtt
from homeassistant.helpers.event import async_track_time_interval

from .const import (
    CONF_SERIAL, EMS_MODE_GENERAL, EMS_MODE_MQTT_CONTROL, EMS_MODE_TOU_PLAN,
    GROUP_VALUE_POWER_RAW, GROUP_VALUE_SOC, JSON_BATTERY_POWER, JSON_EMS_MODE,
    JSON_SOC, QUICK_TOPIC, SYSTEM_TOPIC, VALUE_EMS_MODE, VALUE_POWER_CONTROL,
)

_LOG = logging.getLogger(__name__)
WRITE_TIMEOUT = 10
MAX_RETRIES = 3
REFRESH = 20
RECOVERY_AGE = 300
LEASE = 45
FRESH = 60
GRACE = 30
FAULTS = ("none", "command", "timeout", "mqtt", "telemetry", "target",
          "ems", "write", "restore")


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
        self.last_command = None
        self.last_seen = -float("inf")
        self.requested = 0
        self.reason = "none"
        self.failures = 0
        self.last_error = None
        self.retries = 0
        self.retry_timer = None
        self.expiry = None
        self.last_write = -float("inf")
        self.last_setpoint = None
        self.store = None
        self.saved = {}
        self.saved_at = 0
        self.hold_until = 0
        self.timer = None
        self.diagnostics = {}
        self.refresh()

    async def load_recovery(self, store):
        """Read a short-lived return mode, never a command or lease."""
        self.store = store
        try:
            record = await store.async_load()
            if isinstance(record, dict) and record.get("group") == self.identity():
                modes = record.get("modes")
                stamp = float(record.get("at", 0))
                if (isinstance(modes, dict) and set(modes) == set(self.targets())
                        and all(m in (EMS_MODE_GENERAL, EMS_MODE_TOU_PLAN) for m in modes.values())
                        and 0 <= time() - stamp < RECOVERY_AGE):
                    self.saved, self.saved_at = modes, stamp
        except Exception:
            _LOG.warning("Could not read evcc recovery data, waiting for live EMS", exc_info=True)

    def identity(self):
        return [self.serials, self.targets(), self.hub.config.get("base_topic", "")]

    def checkpoint(self, modes):
        if not self.store or (not modes and not self.saved):
            return
        now = time()
        if modes and self.saved == modes and 0 <= now - self.saved_at < 60:
            return
        self.saved, self.saved_at = dict(modes), now
        record = {"group": self.identity(), "at": now, "modes": self.saved}
        self.store.async_delay_save(lambda: record, 1)

    def return_modes(self, targets):
        # A live non-MQTT mode takes precedence. Recovery is only available
        # on a new command with live SoC and power on this exact installation.
        modes = {}
        for serial in targets:
            mode, when = self.reported.get(serial, (None, 0))
            current = self.hub.battery_value(serial, VALUE_EMS_MODE)
            if (mode in (EMS_MODE_GENERAL, EMS_MODE_TOU_PLAN)
                    and monotonic() - when <= 300 and current == mode):
                modes[serial] = mode
            elif (serial in self.saved and 0 <= time() - self.saved_at < RECOVERY_AGE
                  and (serial not in self.reported or mode == EMS_MODE_MQTT_CONTROL)
                  and current in (None, EMS_MODE_MQTT_CONTROL)):
                modes[serial] = self.saved[serial]
            else:
                return {}
        return modes

    def record_error(self):
        self.failures += 1
        self.last_error = datetime.now(timezone.utc)

    def cancel_retry(self):
        if self.retry_timer is not None:
            self.retry_timer.cancel()
            self.retry_timer = None
        self.retries = 0

    def schedule(self, seconds, fn):
        # A cancelled timer may already have queued its callback.
        handle = asyncio.get_running_loop().call_later(
            max(0, seconds), lambda: self.hub.hass.async_create_task(fn(handle))
        )
        return handle

    async def retry(self, handle):
        async with self.hub.control_lock:
            if not self.closed and self.retry_timer is handle:
                self.retry_timer = None
                await self.apply()

    async def expire(self, handle):
        async with self.hub.control_lock:
            if not self.closed and self.expiry is handle:
                await self.release("timeout")

    @property
    def failsafe(self):
        return self.reason != "none"

    def cancel_hold(self):
        if self.timer is not None:
            self.timer.cancel()
            self.timer = None
        self.hold_until = 0

    async def finish_hold(self, deadline):
        async with self.hub.control_lock:
            if not self.closed and self.hold_until == deadline:
                await self.release()

    def refresh(self):
        """Publish a consistent snapshot after all group writes have finished."""
        active = bool(self.previous) and self.last_setpoint is not None and not self.failsafe
        recent = monotonic() - self.last_seen < LEASE
        snapshot = {
            "evcc_active": active,
            "evcc_write_errors": self.failures,
            "evcc_last_write_error": self.last_error,
            "evcc_mode": {"2": "holddischarge", "3": "charge"}[self.mode] if active else "normal",
            "evcc_requested_power": self.requested if active else 0,
            "evcc_last_command": self.last_command,
            "evcc_connected": recent and mqtt.is_connected(self.hub.hass),
            "evcc_failsafe": self.failsafe,
            "evcc_failsafe_reason": self.reason,
            "evcc_hold": active and self.mode == "2",
        }
        if snapshot != self.diagnostics:
            self.diagnostics = snapshot
            self.hub._notify_listeners()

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
            if msg.payload not in ("1", "2", "3"):
                await self.release("command")
                return
            now = monotonic()
            if received + LEASE <= now:
                await self.release("timeout")
                return
            self.last_seen = received
            self.last_command = datetime.now(timezone.utc)
            if self.previous and self.mode == "1":
                # Complete any failed restore before accepting new control.
                await self.release()
                return
            if self.hold_until and now >= self.hold_until:
                await self.release()
                return
            if self.previous and now >= self.deadline:
                await self.release("timeout")
                return
            if msg.payload == "1":
                if self.hold_until:
                    # Repeated normal commands must not extend the pause.
                    self.refresh()
                elif self.mode == "3" and self.previous and received + GRACE > now:
                    # evcc sends normal on shutdown. Stop charging now, retain
                    # ownership at 0 W briefly for a possible restart.
                    if self.expiry:
                        self.expiry.cancel()
                        self.expiry = None
                    self.cancel_retry()
                    self.mode = "2"
                    self.changed = now
                    self.deadline = received + LEASE
                    self.hold_until = end = received + GRACE
                    self.timer = asyncio.get_running_loop().call_later(
                        end - now, lambda: self.hub.hass.async_create_task(
                            self.finish_hold(end)
                        )
                    )
                    await self.apply()
                else:
                    await self.release("none")
                return
            self.cancel_hold()
            if self.expiry:
                self.expiry.cancel()
            self.deadline = received + LEASE
            self.expiry = self.schedule(self.deadline - now, self.expire)
            if self.mode != msg.payload:
                self.cancel_retry()
                self.changed = now
            self.mode = msg.payload
            await self.apply()

    def watts(self):
        if self.hold_until:
            return 0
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
        if not mqtt.is_connected(hub.hass):
            await self.release("mqtt")
            return
        if not targets:
            await self.release("target")
            return
        if self.hold_until and monotonic() >= self.hold_until:
            await self.release()
            return
        if monotonic() >= self.deadline:
            await self.release("timeout")
            return
        if not self.ready():
            await self.release("telemetry")
            return
        if not self.previous:
            self.previous = self.return_modes(targets)
            if not self.previous:
                await self.release("ems")
                return
        if self.retry_timer is not None:
            self.refresh()
            return
        share = self.watts() // len(targets)
        setpoint = (self.mode, share)
        if (not self.retries and self.last_setpoint == setpoint
                and monotonic() - self.last_write < REFRESH
                and all(hub.battery_value(s, VALUE_EMS_MODE) == EMS_MODE_MQTT_CONTROL
                        for s in targets)):
            self.refresh()
            return
        remaining = (self.hold_until or self.deadline) - monotonic()
        try:
            async with asyncio.timeout(min(WRITE_TIMEOUT, remaining)):
                for s in targets:
                    if hub.battery_value(s, VALUE_EMS_MODE) != EMS_MODE_MQTT_CONTROL:
                        await hub._write_ems_mode(s, EMS_MODE_MQTT_CONTROL)
                    await hub._write_power_control(s, -share)
        except Exception:
            self.record_error()
            if self.closed or not mqtt.is_connected(hub.hass):
                await self.release("mqtt")
                return
            if not self.ready():
                await self.release("telemetry")
                return
            if self.hold_until and monotonic() >= self.hold_until:
                await self.release()
                return
            if monotonic() >= self.deadline:
                await self.release("timeout")
                return
            if self.retries >= MAX_RETRIES:
                _LOG.exception("evcc write retry limit reached")
                await self.release("write")
                return
            # Re-enter apply under the lock after a delay. A stop or mode
            # change supersedes the pending write. Retries never renew the lease.
            self.retries += 1
            _LOG.warning("evcc write failed, retry %d/%d", self.retries, MAX_RETRIES)
            self.retry_timer = self.schedule(1, self.retry)
            self.refresh()
            return
        self.cancel_retry()
        self.last_write = monotonic()
        self.last_setpoint = setpoint
        self.requested = share * len(targets)
        self.reason = "none"
        if not self.hold_until:
            self.checkpoint(self.previous)
        self.refresh()

    async def release(self, reason=None):
        self.cancel_hold()
        self.cancel_retry()
        if self.expiry:
            self.expiry.cancel()
            self.expiry = None
        self.last_setpoint = None
        if not self.closed and (self.previous or reason == "none"):
            self.checkpoint({})
        if reason is not None:
            self.reason = reason
        self.requested = 0
        self.mode = "1"
        self.deadline = 0
        hub = self.hub
        for s, mode in list(self.previous.items()):
            # Never let the manual keepalive replay an expired charge request.
            hub._values[s].pop(VALUE_POWER_CONTROL, None)
            if not mqtt.is_connected(hub.hass):
                continue
            try:
                async with asyncio.timeout(WRITE_TIMEOUT):
                    await hub._write_power_control(s, 0)
                    await hub._write_ems_mode(s, mode)
                del self.previous[s]
                self.reported.pop(s, None)
            except Exception:
                self.record_error()
                _LOG.exception("EVCC could not restore EMS mode, retrying")

        if self.previous:
            self.reason = "restore" if mqtt.is_connected(hub.hass) else "mqtt"
        self.refresh()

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
            else:
                self.refresh()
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
