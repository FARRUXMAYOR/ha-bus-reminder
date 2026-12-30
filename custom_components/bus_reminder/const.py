"""Constants for Bus Reminder."""

DOMAIN = "bus_reminder"
PLATFORMS = ["button", "event", "sensor", "switch"]

STOP, REMINDER = "stop", "reminder"

CONF_STOP = "stop_id"
CONF_LINES = "lines"
CONF_ROUTE = "route"
CONF_DAYS = "days"
CONF_START = "start"
CONF_END = "end"
CONF_BEFORE = "before"
CONF_TARGETS = "targets"
CONF_WAKE = "wake_entity"
CONF_FALLBACK = "fallback"
CONF_LANGUAGE = "language"

SCREEN, PHONE, SPEAKER = "screen", "phone", "speaker"

IDLE_MINUTES = 5  # background refresh while nobody is looking
MIN_AGE = 35  # an open card never causes more frequent requests, seconds
REFUSED_PAUSE = 900  # pause for sensors after the source refused us, seconds
STATIC = "/bus_reminder_static"
