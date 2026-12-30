"""Reads arrival times from the public Yandex Maps stop page. Does not depend on Home Assistant."""

import json
import re
from urllib.parse import parse_qs, urlsplit

URL = "https://yandex.com/maps/?masstransit%5BstopId%5D={}"
HOST = re.compile(r"(?:[\w-]+\.)?yandex\.(?:com|com\.tr|ru|uz|kz|by|az|com\.am|com\.ge|md|tj|tm|kg|ee|lt|lv|fr|eu)")
STOP_ID = re.compile(r"(?:stop__)?\d{5,}")
KINDS = {"bus", "tramway", "trolleybus", "minibus", "suburban", "underground"}


class SourceError(Exception):
    """The source refused the request or returned a page without a timetable."""


class NotAStop(Exception):
    """The text is not a link to a stop."""


def parse_link(text):
    """Return ("id", stop id) or ("url", short link that has to be opened)."""
    text = text.strip()
    if STOP_ID.fullmatch(text):
        return "id", text
    m = re.search(r"https?://\S+", text)
    u = urlsplit(m[0]) if m else None
    if not u or not HOST.fullmatch(u.hostname or ""):
        raise NotAStop
    if m := re.search(r"/stops/((?:stop__)?\d{5,})", u.path):
        return "id", m[1]
    q = parse_qs(u.query)
    for v in q.get("masstransit[stopId]", []) + q.get("poi[uri]", []):
        if m := STOP_ID.search(v):
            return "id", m[0]
    if re.fullmatch(r"/maps/-/[\w~-]+/?", u.path):
        return "url", f"https://{u.hostname}{u.path}"
    raise NotAStop


def parse_page(html):
    """Return {"id", "name", "rows": [{r: line, t: kind, y: destination, v: [time], m: [vehicle], h: interval}]}."""
    for m in re.finditer(r'<script[^>]*type="application/json"[^>]*>(.*?)</script>', html, re.S):
        try:
            data = json.loads(m[1])
        except ValueError:
            continue
        stop = isinstance(data, dict) and (data.get("config") or {}).get("masstransitStop")
        if not stop:
            continue
        rows = []
        for line in stop.get("transports") or []:
            kind = line.get("type") if line.get("type") in KINDS else "bus"
            for thread in line.get("threads") or []:
                if thread.get("noBoarding"):  # last stop, nobody can get on
                    continue
                brief = thread.get("BriefSchedule") or {}
                events = sorted(
                    (int(e["Estimated"]["value"]), str(e.get("vehicleId") or ""))
                    for e in brief.get("Events") or []
                    if (e.get("Estimated") or {}).get("value")
                )[:4]
                interval = re.search(r"\d+", ((brief.get("Frequencies") or [{}])[0] or {}).get("text") or "")
                rows.append(
                    {
                        "r": str(line.get("name") or "?"),
                        "t": kind,
                        "y": ((thread.get("EssentialStops") or [{}])[-1] or {}).get("name") or "",
                        "v": [e[0] for e in events],
                        "m": [e[1] for e in events],
                        "h": int(interval[0]) if interval else None,
                    }
                )
        rows.sort(key=lambda x: (x["v"] or [9e12])[0])
        return {"id": str(stop.get("id") or ""), "name": stop.get("name") or "", "rows": rows}
    raise SourceError("no timetable on the page")


async def fetch(session, target, run):
    """Fetch one stop. target: stop id or short link; run: executes heavy parsing outside the event loop."""
    import aiohttp

    url = target if target.startswith("https://") else URL.format(target)
    async with session.get(url, timeout=aiohttp.ClientTimeout(total=15)) as r:
        if r.status != 200 or "captcha" in str(r.url):
            raise SourceError(f"status {r.status}")
        if not HOST.fullmatch(r.url.host or ""):
            raise SourceError("redirected to another site")
        html = await r.text()
    return await run(parse_page, html)
