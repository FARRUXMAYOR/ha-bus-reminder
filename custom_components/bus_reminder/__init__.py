"""Bus Reminder: arrival times on a card and reminders on any device connected to Home Assistant."""

from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import callback
from homeassistant.helpers import config_validation as cv, entity_registry as er
from homeassistant.helpers.storage import Store
from homeassistant.loader import async_get_integration

from . import screens
from .const import DOMAIN, PHONE, PLATFORMS, REMINDER, SCREEN, STATIC
from .coordinator import Stops
from .reminder import Reminder
from .voice import Voice, VoiceView

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


class Hub:
    """Everything that lives as long as the config entry is loaded."""

    def __init__(self, hass, entry, store, state, voice):
        self.hass, self.store, self.voice = hass, store, voice
        self.state = {"screens": {}, "reminders": {}} | state
        self.stops = Stops(hass, entry)
        self.screens = screens.Screens(hass, self.state["screens"], self.save)
        self.state["screens"] = self.screens.known
        self.bye = {}
        ids = {s.subentry_id for s in entry.subentries.values() if s.subentry_type == REMINDER}
        self.state["reminders"] = {i: r for i, r in self.state["reminders"].items() if i in ids}
        self.reminders = {i: Reminder(self, entry.subentries[i]) for i in ids}

    @callback
    def save(self):
        self.store.async_delay_save(lambda: self.state, 1)

    def target_name(self, target):
        kind, ref = screens.split(target)
        if kind == SCREEN:
            return self.screens.label(ref)
        if kind == PHONE:
            entry = self.hass.config_entries.async_get_entry(ref)
            return entry.title if entry else ref
        state = self.hass.states.get(ref)
        return state.name if state else ref


async def async_setup(hass, config):
    """Parts that must exist once per Home Assistant start."""
    version = (await async_get_integration(hass, DOMAIN)).version
    folder = Path(__file__).parent / "frontend"
    await hass.http.async_register_static_paths([StaticPathConfig(STATIC, str(folder), False)])
    changed = await hass.async_add_executor_job(lambda: int((folder / "bus-reminder.js").stat().st_mtime))
    add_extra_js_url(hass, f"{STATIC}/bus-reminder.js?v={version}-{changed}")  # browsers never keep an old file
    screens.register(hass)
    hass.data[DOMAIN] = Voice(hass)
    hass.http.register_view(VoiceView(hass.data[DOMAIN]))
    return True


async def async_setup_entry(hass, entry):
    store = Store(hass, 1, DOMAIN)
    hub = entry.runtime_data = Hub(hass, entry, store, await store.async_load() or {}, hass.data[DOMAIN])
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    # The first request runs in the background: the integration opens even when the source is down
    entry.async_create_background_task(hass, hub.stops.async_refresh(), f"{DOMAIN} first refresh")
    for r in hub.reminders.values():
        entry.async_create_background_task(hass, r.run(), f"{DOMAIN} {r.title}")
    entry.async_on_unload(entry.add_update_listener(lambda h, e: h.config_entries.async_reload(e.entry_id)))
    return True


async def async_unload_entry(hass, entry):
    hub = entry.runtime_data
    for r in hub.reminders.values():
        await r.stop()
    ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if ok:
        await hub.store.async_save(hub.state)
        for bye in list(hub.bye.values()):  # open pages reconnect to the new instance
            bye()
    return ok


async def async_remove_entry(hass, entry):
    await Store(hass, 1, DOMAIN).async_remove()


async def async_remove_config_entry_device(hass, entry, device):
    """Allow deleting devices that belong to nothing any more."""
    return not er.async_entries_for_device(er.async_get(hass), device.id)
