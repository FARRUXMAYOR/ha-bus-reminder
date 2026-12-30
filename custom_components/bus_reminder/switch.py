"""Turn a reminder on and off."""

from homeassistant.components.switch import SwitchEntity

from .entity import ReminderEntity, add_for_reminders


async def async_setup_entry(hass, entry, add):
    add_for_reminders(entry, add, ReminderSwitch)


class ReminderSwitch(ReminderEntity, SwitchEntity):
    def __init__(self, entry, reminder):
        super().__init__(entry, reminder, "reminder")

    @property
    def is_on(self):
        return self.reminder.state["on"]

    async def async_turn_on(self, **kwargs):
        await self.reminder.switch(True)
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs):
        await self.reminder.switch(False)
        self.async_write_ha_state()
