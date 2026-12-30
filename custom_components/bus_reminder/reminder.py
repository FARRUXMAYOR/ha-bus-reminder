"""One reminder: watches its line and announces it on the chosen devices."""

import asyncio
from datetime import datetime
import logging
import time

from homeassistant.components import persistent_notification
from homeassistant.util import dt as dt_util, slugify

from .const import (
    CONF_BEFORE, CONF_DAYS, CONF_END, CONF_FALLBACK, CONF_LANGUAGE, CONF_ROUTE, CONF_START, CONF_TARGETS, CONF_WAKE, DOMAIN, PHONE, SCREEN, SPEAKER,
)
from .logic import RETRY, in_window, mark, pick, problem
from .screens import phones, split
from .texts import KIND, TEXT, short, speech
from .yandex import SourceError

_LOGGER = logging.getLogger(__name__)


def hm(t):
    return dt_util.as_local(dt_util.utc_from_timestamp(t)).strftime("%H:%M")


class Reminder:
    def __init__(self, hub, subentry):
        self.hub, self.hass, self.id, self.title = hub, hub.hass, subentry.subentry_id, subentry.title
        d = subentry.data
        self.stop_id, self.line, self.kind, self.dest = d[CONF_ROUTE].split("|", 3)
        stop = hub.stops.stops.get(self.stop_id)
        self.stop_name = stop.title if stop else self.stop_id
        self.days, self.start, self.end, self.before = d[CONF_DAYS], d[CONF_START], d[CONF_END], int(d[CONF_BEFORE])
        self.targets, self.wake, self.fallback = d[CONF_TARGETS], d.get(CONF_WAKE), d.get(CONF_FALLBACK)
        self.lang = d[CONF_LANGUAGE]
        self.state = hub.state["reminders"].setdefault(self.id, {"on": True, "done": {}})
        self.job = None
        self.listeners = []

    # --- state ---
    def today(self):
        return str(dt_util.now().date())

    def waiting(self):
        """Devices on which "Got it" was not pressed today."""
        return [t for t in self.targets if self.state["done"].get(t) != self.today()]

    def active(self, t=None):
        local = dt_util.as_local(dt_util.utc_from_timestamp(t or time.time()))
        return self.state["on"] and in_window(local, self.days, self.start, self.end) and bool(self.waiting())

    async def switch(self, on):
        """Turning it on again also cancels today's "Got it"."""
        self.state |= {"on": on} | ({"done": {}} if on else {})
        self.hub.save()
        if not on:
            await self.stop()

    def arrivals(self, rows):
        """The name of the last stop may change a little (1-daha, 2-daha), it is still the same direction."""
        dest = short(self.dest)
        return [z for r in rows if r["r"] == self.line and r["y"].startswith(dest) for z in zip(r["v"], r["m"])]

    def fire(self, kind, data=None):
        for f in list(self.listeners):
            f(kind, data or {})

    def text(self, name, **k):
        return TEXT[self.lang][name].format(line=self.line, kind=KIND[self.lang][self.kind], dest=self.dest, stop=self.stop_name, **k)

    # --- devices ---
    async def turn_on_screen(self):
        """Optional: whatever the user chose as the display of the tablet. Always called: a polled "on" may be outdated."""
        if not self.wake:
            return
        domain = self.wake.split(".")[0]
        service = (domain, "press") if domain in ("button", "input_button") else ("homeassistant", "turn_on")
        try:
            async with asyncio.timeout(10):
                await self.hass.services.async_call(*service, {"entity_id": self.wake}, blocking=True)
        except Exception as e:  # noqa: BLE001 - the voice is still useful with a dark screen
            _LOGGER.warning("%s: screen was not turned on: %r", self.title, e)

    async def notify(self, entry, message, title=None, **data):
        from homeassistant.components.mobile_app.util import get_notify_service

        service = get_notify_service(self.hass, entry.data["webhook_id"]) or f"mobile_app_{slugify(entry.data['device_name'])}"
        await self.hass.services.async_call(
            "notify", service, {"message": message, "data": data} | ({"title": title} if title else {}), blocking=True
        )

    async def on_phone(self, entry_id, payload, until, spoken):
        """Notification with the same two buttons. Works when the app is closed."""
        entry = self.hass.config_entries.async_get_entry(entry_id)
        if not entry or entry_id not in phones(self.hass):
            return None
        tag, answer = f"{DOMAIN}_{self.id}", self.hass.loop.create_future()
        actions = {f"{tag}_{entry_id}_ok": "ok", f"{tag}_{entry_id}_next": "next"}  # every phone answers for itself

        def pressed(event):
            if (a := actions.get(event.data.get("action"))) and not answer.done():
                answer.set_result(a)

        unsub = self.hass.bus.async_listen("mobile_app_notification_action", lambda e: self.hass.loop.call_soon_threadsafe(pressed, e))
        urgent = {"ttl": 0, "priority": "high"}
        try:
            async with asyncio.timeout(20):
                await self.notify(
                    entry, payload["at"], payload["title"], tag=tag, channel="Bus Reminder", importance="high", **urgent,
                    timeout=max(30, int(until - time.time())), push={"interruption-level": "time-sensitive", "sound": "default"},
                    actions=[{"action": k, "title": payload[v]} for k, v in actions.items()],
                )
                if entry.data.get("os_name") == "Android":  # iOS cannot read a text aloud
                    await self.notify(entry, "TTS", tts_text=spoken, media_stream="alarm_stream", **urgent)
            async with asyncio.timeout(max(1, until - time.time())):
                return await answer
        except TimeoutError:
            return ""
        except Exception as e:  # noqa: BLE001 - one broken phone must not stop the others
            _LOGGER.warning("%s: notification to %s failed: %r", self.title, entry.title, e)
            return None
        finally:
            unsub()
            self.hass.async_create_background_task(self._clear(entry, tag), f"{DOMAIN} clear")

    async def _clear(self, entry, tag):
        try:
            await self.notify(entry, "clear_notification", tag=tag)
        except Exception:  # noqa: BLE001 - it disappears by its own timeout
            _LOGGER.debug("Notification was not cleared")

    async def on_speaker(self, entity_id, url):
        """Speakers only talk, nobody can answer them."""
        from homeassistant.components.media_player import async_process_play_media_url

        state = self.hass.states.get(entity_id)
        if not state or state.state == "unavailable":
            return None
        try:
            async with asyncio.timeout(20):
                await self.hass.services.async_call(
                    "media_player", "play_media",
                    {"entity_id": entity_id, "media_content_id": async_process_play_media_url(self.hass, url), "media_content_type": "music", "announce": True},
                    blocking=True,
                )
        except Exception as e:  # noqa: BLE001
            _LOGGER.warning("%s: %s did not play: %r", self.title, entity_id, e)
            return None
        return ""

    async def on_target(self, target, payload, until, spoken):
        kind, ref = split(target)
        if kind == PHONE:
            return await self.on_phone(ref, payload, until, spoken)
        if kind == SPEAKER:
            return await self.on_speaker(ref, payload["voice"])
        if (app := self.hub.screens.app_entry(ref)) and app.entry_id in phones(self.hass):
            try:
                await self.notify(app, "command_screen_on", ttl=0, priority="high")
            except Exception:  # noqa: BLE001
                _LOGGER.debug("The app did not turn its screen on")
        return await self.hub.screens.show(ref, payload, until)

    # --- announcement ---
    async def announce(self, arrival, minutes, following=0, test=False):
        targets = self.targets if test else self.waiting()
        if following and self.active(following - self.before * 60):
            hint = self.text("next_at", time=hm(following))
        else:
            hint = self.text("next_late", time=self.end[:5]) if following else self.text("next_unknown")
        payload = {
            "line": self.line, "title": self.text("title"), "at": self.text("at", time=hm(arrival)), "arrival": arrival, "now": time.time(),
            "min": TEXT[self.lang]["min"], "soon": self.text("now"), "ok": self.text("ok"), "next": self.text("next"), "sound": self.text("sound"),
            "ok_hint": self.text("test") if test else self.text("ok_hint"), "next_hint": self.text("test") if test else hint,
            "voice": await self.hub.voice.url(self.lang, self.kind, self.line, self.dest, minutes), "lang": self.lang,
        }
        spoken = speech(self.lang, self.kind, self.line, self.dest, minutes)
        info = {"line": self.line, "stop": self.stop_name, "minutes": minutes, "arrival": datetime.fromtimestamp(arrival, dt_util.UTC).isoformat()}
        if not test:
            self.fire("announced", info)
        if any(split(t)[0] == SCREEN for t in targets):
            await self.turn_on_screen()
        until = arrival + 30
        offline, note = [], f"{DOMAIN}_{self.id}"
        persistent_notification.async_dismiss(self.hass, note)

        async def one(target):
            answer = await self.on_target(target, payload, until, spoken)
            if answer is None:
                spare = f"{PHONE}:{self.fallback}" if self.fallback else None
                if spare and spare not in self.targets and target not in spares_used:
                    spares_used.add(target)
                    if len(spares_used) == 1:  # several closed screens still mean one notification
                        answer = await self.on_phone(self.fallback, payload, until, spoken)
                    else:
                        answer = ""
                if answer is None:
                    offline.append(self.hub.target_name(target))
                    persistent_notification.async_create(self.hass, self.text("offline", names=", ".join(offline)), self.title, note)
            if answer == "ok" and not test:
                speakers = [t for t in self.targets if split(t)[0] == SPEAKER]  # nobody can answer them, so any answer counts
                self.state["done"] |= dict.fromkeys([target, *speakers], self.today())
                self.hub.save()
            return answer

        spares_used = set()
        answers = await asyncio.gather(*(one(t) for t in targets))
        if not test:
            self.fire("dismissed" if "ok" in answers else "wait_next" if "next" in answers else "no_answer", info)

    async def stop(self):
        if self.job and not self.job.done():
            self.job.cancel()
            await asyncio.gather(self.job, return_exceptions=True)

    async def launch(self, *args, **kwargs):
        """A newer announcement replaces the previous one."""
        await self.stop()
        self.job = self.hass.async_create_background_task(self._safe(self.announce(*args, **kwargs)), f"{DOMAIN} announce")

    async def _safe(self, coro):
        try:
            await coro
        except Exception:
            _LOGGER.exception("%s: announcement failed", self.title)

    async def test(self):
        await self.launch(int(time.time()) + self.before * 60, self.before, test=True)

    # --- main loop ---
    def warn(self, kind):
        for t in self.targets:
            if split(t)[0] == SCREEN:
                self.hub.screens.set_notice(split(t)[1], self.text(kind) if kind else "")

    async def run(self):
        """Never ends: after an unexpected error it continues in 10 seconds."""
        voice = self.hass.async_create_background_task(self.hub.voice.prepare(self.lang, self.kind, self.line, self.dest, self.before), f"{DOMAIN} voice")
        try:
            while True:
                try:
                    await self._watch()
                except Exception:
                    _LOGGER.exception("%s: unexpected error, continuing", self.title)
                await asyncio.sleep(10)
        finally:
            voice.cancel()
            self.warn("")
            await self.stop()

    async def _watch(self):
        items, announced, ask_at, refused, last, was = [], [], 0, 0, None, False
        updated = seen = time.time()
        while True:
            now = time.time()
            if not self.active(now):
                if was:
                    self.warn("")
                items, ask_at, refused, was = [], 0, 0, False
                await asyncio.sleep(5)
                continue
            if not was:
                updated, seen, was = now, now, True
            if now >= ask_at:
                try:
                    items = mark(self.arrivals(await self.hub.stops.rows(self.stop_id, max_age=10)), announced, now)
                    self.hub.stops.async_update_listeners()
                    nearest = min((x[0] - now for x in items if not x[2]), default=9e9)
                    ask_at, refused, updated, status = now + (15 if nearest < self.before * 60 + 120 else 40), 0, now, "ok"
                    if items:
                        seen = now
                except Exception as e:  # noqa: BLE001 - continue with the last known times
                    ask_at, status = now + (RETRY[min(refused, 2)] if isinstance(e, SourceError) else 20), repr(e)
                    refused += isinstance(e, SourceError)
                if status != last:
                    _LOGGER.info("%s: source: %s", self.title, status)
                    last = status
            self.warn(problem(now, updated, seen))
            if found := pick(items, time.time(), self.before):
                x, minutes = found
                x[2] = True
                announced.append([x[0], x[1], time.time()])
                await self.launch(x[0], minutes, min((y[0] for y in items if y[0] > x[0] and not y[2]), default=0))
            await asyncio.sleep(1)
