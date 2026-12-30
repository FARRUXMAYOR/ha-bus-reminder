"""Next arrival at each stop, for all lines together and for each chosen line."""

import time

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import CONF_LINES, CONF_STOP
from .entity import Base

STALE = 900  # older data is not shown, seconds


async def async_setup_entry(hass, entry, add):
    stops = entry.runtime_data.stops
    for s in stops.stops.values():
        add([StopSensor(stops, s)] + [LineSensor(stops, s, line) for line in s.data[CONF_LINES]], config_subentry_id=s.subentry_id)


class Arrival(CoordinatorEntity, Base, SensorEntity):
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_attribution = "Data provided by Yandex Maps"

    def __init__(self, stops, subentry, key):
        CoordinatorEntity.__init__(self, stops)
        Base.__init__(self, subentry, key, "Stop")
        self.stop_id = subentry.data[CONF_STOP]

    @property
    def info(self):
        return self.coordinator.data.get(self.stop_id)

    @property
    def available(self):
        return bool(self.info) and time.time() - self.info["updated"] < STALE

    @property
    def native_value(self):
        times = [t for r in (self.info or {}).get("rows", []) if self.fits(r) for t in r["v"] if t > time.time() - 30]
        return dt_util.utc_from_timestamp(min(times)) if times else None


class StopSensor(Arrival):
    """Also carries the whole table for the card."""

    _unrecorded_attributes = frozenset({"rows", "updated"})

    def __init__(self, stops, subentry):
        super().__init__(stops, subentry, "stop")
        self.stop_title = subentry.title

    def fits(self, row):
        return True

    @property
    def extra_state_attributes(self):
        return {"stop_name": self.stop_title} | {k: v for k, v in (self.info or {}).items()}


class LineSensor(Arrival):
    def __init__(self, stops, subentry, line):
        super().__init__(stops, subentry, "line")
        self._attr_unique_id = f"{subentry.subentry_id}_line_{line}"
        self._attr_translation_placeholders = {"line": line}
        self.line = line

    def fits(self, row):
        return row["r"] == self.line
