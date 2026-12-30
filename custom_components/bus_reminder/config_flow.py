"""Settings → Add integration → Bus Reminder. Stops and reminders are added there one by one."""

import asyncio

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigSubentryFlow
from homeassistant.core import callback
from homeassistant.helpers import selector as s

from .const import (
    CONF_BEFORE, CONF_DAYS, CONF_END, CONF_FALLBACK, CONF_LANGUAGE, CONF_LINES, CONF_ROUTE, CONF_START, CONF_STOP, CONF_TARGETS, CONF_WAKE,
    DOMAIN, PHONE, REMINDER, SCREEN, SPEAKER, STOP,
)
from .coordinator import fetch_stop
from .logic import WEEK
from .screens import phones
from .texts import LANGUAGES, pick_language, short
from .yandex import NotAStop, parse_link

LINK, NAME = "link", "name"


def choice(options, **k):
    return s.SelectSelector(s.SelectSelectorConfig(options=[s.SelectOptionDict(value=v, label=t) for v, t in options.items()], **k))


class StopSteps:
    """The same two steps for the first stop and for the following ones."""

    async def _link_step(self, step, user_input, taken, done):
        errors = {}
        if user_input is not None:
            try:
                page = await fetch_stop(self.hass, parse_link(user_input[LINK])[1])
            except NotAStop:
                errors[LINK] = "not_a_stop"
            except Exception:  # noqa: BLE001 - network, refusal or a page without a stop
                errors["base"] = "cannot_connect"
            else:
                kind, ref = parse_link(user_input[LINK])
                self._id = ref if kind == "id" else page["id"]
                if not self._id:
                    errors[LINK] = "not_a_stop"
                elif self._id in taken:
                    errors[LINK] = "already_added"
                elif not page["rows"]:
                    errors[LINK] = "no_lines"
                else:
                    self._page = page
                    return await done()
        schema = vol.Schema({vol.Required(LINK): s.TextSelector()})
        return self.async_show_form(step_id=step, errors=errors, data_schema=self.add_suggested_values_to_schema(schema, user_input))

    def _lines_form(self, step, name, chosen, errors=None):
        lines = {}
        for r in self._page["rows"]:
            lines.setdefault(r["r"], []).append(r["y"])
        options = {n: f"{n} → {' / '.join(dict.fromkeys(filter(None, d)))}" for n, d in sorted(lines.items(), key=lambda x: (len(x[0]), x[0]))}
        for n in chosen or []:  # a line that is not on the page right now must not disappear from the settings
            options.setdefault(n, n)
        return self.async_show_form(
            step_id=step, errors=errors or {},
            data_schema=vol.Schema({
                vol.Required(NAME, default=name): s.TextSelector(),
                vol.Required(CONF_LINES, default=chosen or list(options)): choice(options, multiple=True, mode="list" if len(options) < 9 else "dropdown"),
            }),
        )

    def _stop_data(self, user_input):
        return (user_input[NAME].strip() or self._page["name"]), {CONF_STOP: self._id, CONF_LINES: user_input[CONF_LINES]}


class BusReminderFlow(StopSteps, ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        return await self._link_step("user", user_input, (), self.async_step_lines)

    async def async_step_lines(self, user_input=None):
        errors = {}
        if user_input is not None:
            if user_input[CONF_LINES]:
                title, data = self._stop_data(user_input)
                return self.async_create_entry(
                    title="Bus Reminder", data={}, subentries=[{"subentry_type": STOP, "title": title, "unique_id": self._id, "data": data}]
                )
            errors[CONF_LINES] = "choose_one"
        return self._lines_form("lines", self._page["name"], None, errors)

    @classmethod
    @callback
    def async_get_supported_subentry_types(cls, config_entry):
        return {STOP: StopFlow, REMINDER: ReminderFlow}


class StopFlow(StopSteps, ConfigSubentryFlow):
    async def async_step_user(self, user_input=None):
        taken = {x.data[CONF_STOP] for x in self._get_entry().subentries.values() if x.subentry_type == STOP}
        return await self._link_step("user", user_input, taken, self.async_step_lines)

    async def async_step_lines(self, user_input=None):
        errors = {}
        if user_input is not None:
            if user_input[CONF_LINES]:
                title, data = self._stop_data(user_input)
                return self.async_create_entry(title=title, data=data, unique_id=self._id)
            errors[CONF_LINES] = "choose_one"
        return self._lines_form("lines", self._page["name"], None, errors)

    async def async_step_reconfigure(self, user_input=None):
        sub, errors = self._get_reconfigure_subentry(), {}
        self._id = sub.data[CONF_STOP]
        if user_input is not None:
            if user_input[CONF_LINES]:
                self._page = {"name": sub.title}
                title, data = self._stop_data(user_input)
                return self.async_update_and_abort(self._get_entry(), sub, title=title, data=data)
            errors[CONF_LINES] = "choose_one"
        try:
            self._page = await fetch_stop(self.hass, self._id)
        except Exception:  # noqa: BLE001 - the name can be changed even when the source is down
            self._page = {"name": sub.title, "rows": []}
        return self._lines_form("reconfigure", sub.title, sub.data[CONF_LINES], errors)


class ReminderFlow(ConfigSubentryFlow):
    def _language(self):
        c = self.hass.config
        return "uz" if c.country == "UZ" else pick_language(c.language)

    async def _routes(self, current):
        """ "Moʻynoq mahallasi: 39 → Aviasozlar 1-daha" for every line of every stop."""
        stops = [x for x in self._get_entry().subentries.values() if x.subentry_type == STOP]
        pages = await asyncio.gather(*(fetch_stop(self.hass, x.data[CONF_STOP]) for x in stops), return_exceptions=True)
        out = {}
        for stop, page in zip(stops, pages):
            for r in page["rows"] if isinstance(page, dict) else []:
                if r["r"] in stop.data[CONF_LINES]:
                    out[f"{stop.data[CONF_STOP]}|{r['r']}|{r['t']}|{r['y']}"] = f"{stop.title}: {r['r']} → {r['y']}"
        if current and current not in out:
            stop_id, line, _, dest = current.split("|", 3)
            out[current] = f"{next((x.title for x in stops if x.data[CONF_STOP] == stop_id), stop_id)}: {line} → {dest}"
        return out

    def _targets(self, current):
        hub, reg = self._get_entry().runtime_data, {}
        for i in sorted(hub.screens.known, key=lambda i: (not hub.screens.online(i), hub.screens.label(i))):
            if hub.screens.online(i) or f"{SCREEN}:{i}" in current:
                reg[f"{SCREEN}:{i}"] = f"🖥 {hub.screens.label(i)}"
        reg |= {f"{PHONE}:{i}": f"📱 {n}" for i, n in phones(self.hass).items()}
        reg |= {f"{SPEAKER}:{x.entity_id}": f"🔊 {x.name}" for x in self.hass.states.async_all("media_player")}
        for t in current:
            reg.setdefault(t, hub.target_name(t))
        return reg

    async def _form(self, step, old, user_input, save):
        errors, d = {}, old if user_input is None else user_input
        if user_input is not None:
            if d[CONF_START] >= d[CONF_END]:
                errors[CONF_END] = "end_before_start"
            for k in (CONF_DAYS, CONF_TARGETS):
                if not d[k]:
                    errors[k] = "choose_one"
            if not errors:
                data = {k: v for k, v in user_input.items() if v not in (None, "")} | {CONF_BEFORE: int(d[CONF_BEFORE])}
                stop_id, line, kind, dest = data[CONF_ROUTE].split("|", 3)
                stop = next((x.title for x in self._get_entry().subentries.values() if x.data.get(CONF_STOP) == stop_id), "")
                return save(f"{line} → {short(dest)} · {stop}".rstrip(" ·"), data)
        if self._get_entry().state.value != "loaded":
            return self.async_abort(reason="not_loaded")
        if not hasattr(self, "_r"):
            self._r = await self._routes(old.get(CONF_ROUTE))
        if not self._r:
            return self.async_abort(reason="no_routes")
        targets = self._targets(old.get(CONF_TARGETS, []))
        if not targets:
            return self.async_abort(reason="no_devices")
        ph = phones(self.hass)
        fields = {
            vol.Required(CONF_ROUTE): choice(self._r, mode="dropdown"),
            vol.Required(CONF_DAYS): s.SelectSelector(s.SelectSelectorConfig(options=list(WEEK), multiple=True, mode="list", translation_key="weekday")),
            vol.Required(CONF_START): s.TimeSelector(),
            vol.Required(CONF_END): s.TimeSelector(),
            vol.Required(CONF_BEFORE): s.NumberSelector(s.NumberSelectorConfig(min=1, max=15, step=1, mode="slider")),
            vol.Required(CONF_TARGETS): choice(targets, multiple=True, mode="list" if len(targets) < 9 else "dropdown"),
            vol.Optional(CONF_WAKE): s.EntitySelector(s.EntitySelectorConfig(domain=["switch", "light", "button", "input_boolean", "input_button"])),
        }
        if ph:
            fields[vol.Optional(CONF_FALLBACK)] = choice(ph, mode="dropdown")
        fields[vol.Required(CONF_LANGUAGE)] = choice(LANGUAGES, mode="dropdown")
        return self.async_show_form(step_id=step, errors=errors, data_schema=self.add_suggested_values_to_schema(vol.Schema(fields), d))

    async def async_step_user(self, user_input=None):
        start = {CONF_DAYS: list(WEEK[:5]), CONF_START: "08:00:00", CONF_END: "09:00:00", CONF_BEFORE: 5, CONF_LANGUAGE: self._language()}
        return await self._form("user", start, user_input, lambda title, data: self.async_create_entry(title=title, data=data))

    async def async_step_reconfigure(self, user_input=None):
        sub = self._get_reconfigure_subentry()
        old = dict(sub.data)
        return await self._form(
            "reconfigure", old, user_input, lambda title, data: self.async_update_and_abort(self._get_entry(), sub, title=title, data=data)
        )
