"""Reminder events, meant as triggers for the user's own automations."""

from homeassistant.components.event import EventEntity
from homeassistant.core import callback

from .entity import ReminderEntity, add_for_reminders


async def async_setup_entry(hass, entry, add):
    add_for_reminders(entry, add, ReminderEvent)


class ReminderEvent(ReminderEntity, EventEntity):
    _attr_event_types = ["announced", "dismissed", "wait_next", "no_answer"]

    def __init__(self, entry, reminder):
        super().__init__(entry, reminder, "event")

    async def async_added_to_hass(self):
        self.reminder.listeners.append(self._fired)
        self.async_on_remove(lambda: self.reminder.listeners.remove(self._fired))

    @callback
    def _fired(self, kind, data):
        self._trigger_event(kind, data)
        self.async_write_ha_state()
