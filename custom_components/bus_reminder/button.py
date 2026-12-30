"""Show the reminder right now to check the devices."""

from homeassistant.components.button import ButtonEntity

from .entity import ReminderEntity, add_for_reminders


async def async_setup_entry(hass, entry, add):
    add_for_reminders(entry, add, TestButton)


class TestButton(ReminderEntity, ButtonEntity):
    def __init__(self, entry, reminder):
        super().__init__(entry, reminder, "test")

    async def async_press(self):
        await self.reminder.test()
