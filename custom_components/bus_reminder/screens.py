"""Browsers, tablets and phones on which Home Assistant is open right now."""

import asyncio
from itertools import count
import re
import time

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.core import callback

from .const import DOMAIN, PHONE, SCREEN

ACK_SECONDS = 8
KEEP = 90 * 86400


class Screens:
    """One screen = one browser profile. It may have several tabs, only one of them shows the reminder."""

    def __init__(self, hass, known, save):
        self.hass, self.save = hass, save
        now = time.time()
        self.known = {i: s for i, s in known.items() if now - s.get("seen", now) < KEEP}
        self.tabs = {}  # {screen: {number: {"send", "visible", "since"}}}
        self.active = {}  # {screen: {"key", "payload", "answer": Future, "ack": Event, "spoken"}}
        self.notice = {}
        self._n = count()

    # --- who is here ---
    def label(self, i):
        s = self.known.get(i) or {}
        return " · ".join(x for x in (s.get("name"), s.get("user")) if x) or i[:8]

    def online(self, i):
        return bool(self.tabs.get(i))

    def connect(self, i, name, agent, user, visible, send):
        old = self.known.get(i, {})
        self.known[i] = {"name": old.get("name") if old.get("renamed") else name, "renamed": old.get("renamed", False),
                         "user": user.name, "user_id": user.id, "agent": agent, "seen": int(time.time())}
        n = next(self._n)
        self.tabs.setdefault(i, {})[n] = {"send": send, "visible": visible, "since": time.monotonic()}
        self.save()
        send({"name": self.known[i]["name"]})
        if self.notice.get(i):
            send({"notice": self.notice[i]})
        if i in self.active:  # the page was reloaded in the middle of a reminder
            self._deliver(i)
        return n

    def disconnect(self, i, n):
        tabs = self.tabs.get(i, {})
        tabs.pop(n, None)
        if not tabs:
            self.tabs.pop(i, None)
        elif i in self.active and self.active[i].get("tab") == n:
            self._deliver(i)

    def rename(self, i, name):
        if i in self.known and name:
            self.known[i] |= {"name": name[:40], "renamed": True}
            self.save()
            for tab in self.tabs.get(i, {}).values():
                tab["send"]({"name": name[:40]})

    # --- reminder ---
    def _deliver(self, i):
        a, tabs = self.active[i], self.tabs.get(i)
        if not tabs:
            return
        n = max(tabs, key=lambda k: (tabs[k]["visible"], tabs[k]["since"]))
        a["tab"] = n
        tabs[n]["send"]({"show": a["payload"] | {"key": a["key"], "speak": not a["spoken"]}})

    async def show(self, i, payload, until):
        """Returns "ok", "next", "" (nobody pressed) or None (the screen is not connected)."""
        self.hide(i)
        a = self.active[i] = {"key": f"{time.time():.3f}", "payload": payload, "spoken": False,
                              "answer": self.hass.loop.create_future(), "ack": asyncio.Event()}
        try:
            self._deliver(i)
            try:
                async with asyncio.timeout(ACK_SECONDS):
                    await a["ack"].wait()
            except TimeoutError:
                return None
            a["spoken"] = True
            try:
                async with asyncio.timeout(max(1, until - time.time())):
                    return await a["answer"]
            except TimeoutError:
                return ""
        finally:
            if self.active.get(i) is a:
                del self.active[i]
                self._all(i, {"hide": True})

    def hide(self, i):
        a = self.active.pop(i, None)
        if a and not a["answer"].done():
            a["answer"].set_result("")
            a["ack"].set()
            self._all(i, {"hide": True})

    def _all(self, i, message):
        for tab in list(self.tabs.get(i, {}).values()):
            tab["send"](message)

    def set_notice(self, i, text):
        if self.notice.get(i, "") != text:
            self.notice[i] = text
            self._all(i, {"notice": text})

    # --- the same device as a phone app ---
    def app_entry(self, i):
        """Android app whose window is this screen; it can turn its own display on."""
        s = self.known.get(i) or {}
        agent = s.get("agent", "")
        if "Home Assistant/" not in agent or "Android" not in agent:
            return None
        for e in self.hass.config_entries.async_entries("mobile_app"):
            model = e.data.get("model")
            if model and e.data.get("user_id") == s.get("user_id") and re.search(rf"\b{re.escape(model)}\b", agent):
                return e
        return None


def _hub(hass):
    entries = hass.config_entries.async_loaded_entries(DOMAIN)
    return entries[0].runtime_data if entries else None


@callback
def register(hass):
    """WebSocket commands used by the frontend part."""
    owner = {}  # {connection: (screen, number)}, a connection speaks only for its own screen

    @websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/screen", vol.Required("screen"): vol.All(str, vol.Length(8, 64)),
                                      vol.Required("name"): vol.All(str, vol.Length(max=60)), vol.Required("agent"): vol.All(str, vol.Length(max=400)),
                                      vol.Required("visible"): bool})
    @callback
    def screen(hass, connection, msg):
        hub = _hub(hass)
        if not hub:
            connection.send_error(msg["id"], "not_ready", "Bus Reminder is not loaded")
            return
        i, screens = msg["screen"], hub.screens
        connection.send_result(msg["id"])
        n = screens.connect(i, msg["name"], msg["agent"], connection.user, msg["visible"],
                            lambda m: connection.send_message(websocket_api.event_message(msg["id"], m)))
        owner[connection] = i, n
        hub.bye.setdefault((i, n), lambda: connection.send_message(websocket_api.event_message(msg["id"], {"bye": True})))

        @callback
        def close():
            owner.pop(connection, None)
            hub.bye.pop((i, n), None)
            screens.disconnect(i, n)

        connection.subscriptions[msg["id"]] = close

    @websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/state", vol.Optional("visible"): bool, vol.Optional("shown"): str,
                                      vol.Optional("answer"): vol.In(["ok", "next"]), vol.Optional("key"): str, vol.Optional("name"): str})
    @callback
    def state(hass, connection, msg):
        hub, (i, n) = _hub(hass), owner.get(connection, (None, None))
        if hub and i:
            s, tab, a = hub.screens, hub.screens.tabs.get(i, {}).get(n), hub.screens.active.get(i)
            if "visible" in msg and tab:
                tab |= {"visible": msg["visible"], "since": time.monotonic()}
            if a and msg.get("shown") == a["key"]:
                a["ack"].set()
            if a and "answer" in msg and msg.get("key") == a["key"] and not a["answer"].done():
                a["ack"].set()
                a["answer"].set_result(msg["answer"])
            if "name" in msg:
                s.rename(i, msg["name"].strip())
        connection.send_result(msg["id"])

    @websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/refresh"})
    @websocket_api.async_response
    async def refresh(hass, connection, msg):
        if hub := _hub(hass):
            await hub.stops.refresh_if_old()
        connection.send_result(msg["id"])

    for command in (screen, state, refresh):
        websocket_api.async_register_command(hass, command)


def phones(hass):
    """{entry id: name} of phones and tablets with the Home Assistant app that accept notifications."""
    out = {}
    for e in hass.config_entries.async_entries("mobile_app"):
        app = e.data.get("app_data") or {}
        if app.get("push_url") or app.get("push_websocket_channel"):
            out[e.entry_id] = e.title
    return out


def split(target):
    kind, _, ref = target.partition(":")
    return kind, ref


__all__ = ["PHONE", "SCREEN", "Screens", "phones", "register", "split"]
