"""Voice for the reminder: cached file, freshly generated file, or the generic one shipped with the integration."""

import asyncio
import hashlib
from importlib import import_module
from itertools import chain, repeat
import logging
from pathlib import Path

from homeassistant.components.http import HomeAssistantView

from .const import DOMAIN
from .texts import VOICES, speech

_LOGGER = logging.getLogger(__name__)
SHIPPED = Path(__file__).parent / "audio"
MAX_MINUTES = 15


def _write(file, data):
    """Write through a temporary file: a power cut must not leave a broken voice behind."""
    file.parent.mkdir(parents=True, exist_ok=True)
    tmp = file.with_suffix(".tmp")
    tmp.write_bytes(data)
    tmp.replace(file)


class Voice:
    """MP3 files of one format (24 kHz mono), so the chime and the speech can simply be joined."""

    def __init__(self, hass):
        self.hass = hass
        self.cache = Path(hass.config.path(".cache", DOMAIN))
        self.served = {}

    async def _file(self, lang, text):
        f = self.cache / f"{hashlib.sha256(f'{lang}{text}'.encode()).hexdigest()[:24]}.mp3"
        return f, await self.hass.async_add_executor_job(f.exists)

    async def prepare(self, lang, kind, line, dest, before):
        """Generate all sentences in advance, so the reminder itself does not wait for the internet."""
        texts = [speech(lang, kind, line, dest, n) for n in range(1, before + 1)]
        for pause in chain((5, 30, 300), repeat(3600)):
            texts = [t for t in texts if not await self._make(lang, t)]
            if not texts:
                return
            await asyncio.sleep(pause)

    async def _make(self, lang, text):
        file, ready = await self._file(lang, text)
        if ready:
            return True
        try:
            edge_tts = await self.hass.async_add_import_executor_job(import_module, "edge_tts")
            async with asyncio.timeout(60):
                data = b"".join([c["data"] async for c in edge_tts.Communicate(text, VOICES[lang], rate="-6%").stream() if c["type"] == "audio"])
            if len(data) < 5000:
                raise ValueError("empty audio")
            await self.hass.async_add_executor_job(_write, file, data)
        except Exception as e:  # noqa: BLE001 - until it succeeds the shipped generic voice is used
            _LOGGER.info("Voice was not generated yet, the generic one is used: %r", e)
            return False
        return True

    async def url(self, lang, kind, line, dest, minutes):
        """Address of a ready mp3: chime + sentence."""
        file, ready = await self._file(lang, speech(lang, kind, line, dest, minutes))
        if not ready:
            file = SHIPPED / f"{lang}_{min(minutes, MAX_MINUTES)}.mp3"
        self.served[file.stem] = file
        return f"/api/{DOMAIN}/voice/{file.stem}.mp3"


class VoiceView(HomeAssistantView):
    """Speakers cannot log in, so the file has an unguessable name and contains only a bus number."""

    url = "/api/bus_reminder/voice/{name}.mp3"
    name = "api:bus_reminder:voice"
    requires_auth = False

    def __init__(self, voice):
        self.voice = voice

    async def get(self, request, name):
        from aiohttp import web

        file = self.voice.served.get(name)
        if not file:
            return web.Response(status=404)
        read = self.voice.hass.async_add_executor_job
        try:
            data = await read((SHIPPED / "chime.mp3").read_bytes) + await read(file.read_bytes)
        except OSError:
            return web.Response(status=404)
        return web.Response(body=data, content_type="audio/mpeg", headers={"Cache-Control": "max-age=3600"})
