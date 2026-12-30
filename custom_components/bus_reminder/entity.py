"""Common parts: every stop and every reminder is its own device."""

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import DOMAIN


class Base(Entity):
    _attr_has_entity_name = True

    def __init__(self, subentry, key, model):
        self._attr_unique_id = f"{subentry.subentry_id}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, subentry.subentry_id)}, name=subentry.title, model=model, entry_type=DeviceEntryType.SERVICE
        )


class ReminderEntity(Base):
    def __init__(self, entry, reminder, key):
        super().__init__(entry.subentries[reminder.id], key, "Reminder")
        self.reminder = reminder


def add_for_reminders(entry, add, cls):
    for r in entry.runtime_data.reminders.values():
        add([cls(entry, r)], config_subentry_id=r.id)
