"""Arrival times of all stops: often while somebody is looking, otherwise every few minutes."""

import asyncio
from datetime import timedelta
import logging
import time

from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import CONF_LINES, CONF_STOP, DOMAIN, IDLE_MINUTES, MIN_AGE, REFUSED_PAUSE, STOP
from .yandex import SourceError, fetch

_LOGGER = logging.getLogger(__name__)


async def fetch_stop(hass, target):
    return await fetch(async_get_clientsession(hass), target, hass.async_add_executor_job)


class Stops(DataUpdateCoordinator):
    """data: {stop id: {"rows": [...], "updated": time}}."""

    def __init__(self, hass, entry):
        super().__init__(hass, _LOGGER, config_entry=entry, name=DOMAIN, update_interval=timedelta(minutes=IDLE_MINUTES))
        self.stops = {s.data[CONF_STOP]: s for s in entry.subentries.values() if s.subentry_type == STOP}
        self.data = {}
        self._locks = {i: asyncio.Lock() for i in self.stops}
        self._last = self._pause = float("-inf")

    async def rows(self, stop_id, max_age=0):
        """Rows of one stop. Several reminders for the same stop share one request."""
        lock = self._locks.setdefault(stop_id, asyncio.Lock())
        async with lock:
            known = self.data.get(stop_id)
            if known and time.time() - known["updated"] < max_age:
                return known["rows"]
            page = await fetch_stop(self.hass, stop_id)
            lines = self.stops[stop_id].data[CONF_LINES] if stop_id in self.stops else []
            rows = [r for r in page["rows"] if not lines or r["r"] in lines]
            self.data[stop_id] = {"rows": rows, "updated": int(time.time())}
            return rows

    async def _async_update_data(self):
        self._last = time.monotonic()
        if self._last < self._pause:
            raise UpdateFailed("The source refused requests, waiting")
        results = await asyncio.gather(*map(self.rows, self.stops), return_exceptions=True)
        errors = [e for e in results if isinstance(e, Exception)]
        if any(isinstance(e, SourceError) for e in errors):
            self._pause = time.monotonic() + REFUSED_PAUSE
        if errors and len(errors) == len(results):
            raise UpdateFailed(f"No answer from the source: {errors[0]!r}")
        return self.data

    async def refresh_if_old(self):
        """Called by open cards. Many open screens still mean one request."""
        if time.monotonic() - self._last >= MIN_AGE:
            self._last = time.monotonic()
            await self.async_refresh()
