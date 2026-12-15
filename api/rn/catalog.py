"""Serial refresh of public rail timetables. One writer per ephemeral container."""

import logging
import re
from contextlib import closing
from datetime import datetime
from pathlib import Path
from sqlite3 import connect
from threading import Event
from zoneinfo import ZoneInfo

import httpx

from . import static
from .core import now

SWISS = "https://data.opentransportdata.swiss/en/dataset/timetable-2027-gtfs2020"
FEEDS = {
    "DE-FV": "https://download.gtfs.de/germany/fv_free/latest.zip",
    "FR": static.FR,
    "CH": SWISS,
    "IT": "https://gtfs.api.opendatahub.com/v1/dataset/sta-time-tables/raw",
}
LOG = logging.getLogger("uvicorn.error")


def swiss_link(page: str) -> str:
    links = re.findall(
        r'href="(https://data\.opentransportdata\.swiss/dataset/[0-9a-f-]+/resource/'
        r'[0-9a-f-]+/download/gtfs_fp2027_(\d{8})\.zip)"',
        page,
        re.I,
    )
    if not links:
        raise ValueError("No official Swiss GTFS publication")
    return max(links, key=lambda item: item[1])[0]


def window(file: Path):
    with closing(connect(f"file:{file}?mode=ro&immutable=1", uri=True)) as db:
        return db.execute("select start,end from validity").fetchone()


def available(source: str, at: datetime):
    path = static.ROOT / f"{source}.db"
    if not path.is_file() or at.timestamp() - path.stat().st_mtime > 48 * 3600:
        return None
    start, end = window(path)
    if (
        start
        and end
        and start <= at.astimezone(ZoneInfo(static.ZONES[source])).strftime("%Y%m%d") <= end
    ):
        return start, end
    return None


def refresh(source: str, cache: dict, client: httpx.Client):
    url = FEEDS[source]
    if source == "CH":
        url = swiss_link(client.get(url).raise_for_status().text)
    target = static.ROOT / f"{source}.db"
    headers = cache.get(url, {}) if target.is_file() else {}
    temp = target.with_suffix(".part")
    try:
        with client.stream("GET", url, headers=headers) as response:
            if response.status_code == 304 and headers:
                target.touch()
                return
            response.raise_for_status()
            with temp.open("wb") as out:
                for chunk in response.iter_bytes(65536):
                    if out.tell() + len(chunk) > 400 * 1024**2:
                        raise ValueError("Dataset exceeds limit")
                    out.write(chunk)
        static.build(source, temp)
        cache[url] = {
            key: response.headers[field]
            for key, field in [("If-None-Match", "etag"), ("If-Modified-Since", "last-modified")]
            if field in response.headers
        }
        LOG.info("Indexed %s, date bounds %s", source, window(target))
    finally:
        temp.unlink(missing_ok=True)
        target.with_suffix(".new").unlink(missing_ok=True)


def update(stop: Event):
    static.ROOT.mkdir(parents=True, exist_ok=True)
    cache: dict = {}
    due = dict.fromkeys(FEEDS, 0.0)
    with httpx.Client(timeout=60, follow_redirects=True) as client:
        while not stop.is_set():
            for source in FEEDS:
                if stop.is_set():
                    return
                if due[source] > now().timestamp():
                    continue
                try:
                    refresh(source, cache, client)
                    delay = 6 * 3600
                except Exception as exc:
                    LOG.warning("Timetable refresh %s failed (%s)", source, type(exc).__name__)
                    delay = 300
                due[source] = now().timestamp() + delay
            stop.wait(60)
