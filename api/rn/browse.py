"""Public read-only process. No database sessions, account or worker endpoints."""

import os
import sqlite3
from contextlib import asynccontextmanager, closing
from datetime import date
from pathlib import Path
from threading import Event, Thread
from time import monotonic

from fastapi import FastAPI, Query
from fastapi.responses import FileResponse, JSONResponse

from . import catalog, static
from .core import Coverage, Journey, Station, fail, now

WEB = Path(__file__).with_name("web")
REVISION = os.environ.get("REVISION", "local")


@asynccontextmanager
async def lifespan(app):
    stop = Event()
    worker = Thread(target=catalog.update, args=(stop,), daemon=True)
    worker.start()
    try:
        yield
    finally:
        stop.set()


app = FastAPI(
    title="Peachline timetables", version="1.0.0", lifespan=lifespan, docs_url=None, redoc_url=None
)
bucket = 90.0
last = monotonic()


@app.middleware("http")
async def protect(request, call_next):
    # Single event loop, global budget independent of spoofable forwarding headers.
    global bucket, last
    if request.url.path.startswith("/v1/"):
        t = monotonic()
        bucket = min(90, bucket + 10 * (t - last))
        last = t
        if bucket < 1:
            return JSONResponse({"detail": "rate_limit"}, 429, headers={"Retry-After": "1"})
        bucket -= 1
    response = await call_next(request)
    response.headers.update(
        {
            "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
            "Referrer-Policy": "no-referrer",
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        }
    )
    return response


def active():
    stamp = now()
    return {s: w for s in catalog.FEEDS if (w := catalog.available(s, stamp))}


@app.get("/health")
@app.get("/ready")
def health():
    windows = active()
    return JSONResponse(
        {
            "status": "ok" if windows else "loading",
            "revision": REVISION,
            "mode": "timetable_only",
            "timetables": windows,
        },
        200 if windows else 503,
    )


@app.get("/v1/coverage", operation_id="coverage")
def coverage() -> list[Coverage]:
    feeds = active()
    return [
        Coverage(source=m, minutes=0, status="timetable_only" if m in feeds else "unavailable")
        for m in catalog.FEEDS
    ]


def read(source: str):
    return closing(sqlite3.connect(f"file:{static.ROOT / source}.db?mode=ro&immutable=1", uri=True))


@app.get("/v1/stations", operation_id="stations")
def stations(q: str = Query(min_length=2, max_length=100)) -> list[Station]:
    feeds = active()
    if not feeds:
        fail("unavailable", 503)
    query = static.fold(q)
    if len(query) < 2:
        return []
    found = []
    for source in feeds:
        with read(source) as db:
            found.extend(static.station_list(db, q))
    return sorted(found, key=lambda s: (static.fold(s.name) != query, len(s.name), s.id))


@app.get("/v1/departures", operation_id="departures")
def departures(
    origin: str,
    day: date,
    clock: str = Query(pattern=r"^([01]\d|2[0-3]):[0-5]\d$"),
    destination: str = "",
) -> list[Journey]:
    source = origin.partition(":")[0]
    if source not in catalog.FEEDS or (destination and not destination.startswith(source + ":")):
        fail("unavailable", 422)
    span = active().get(source)
    if not span:
        fail("unavailable", 503)
    if not span[0] <= day.strftime("%Y%m%d") <= span[1]:
        return []
    with read(source) as db:
        rows = static.board(db, source, origin, destination, day, clock)
    return [j.model_copy(update={"coverage": "timetable_only", "max_lead": 0}) for j in rows]


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(WEB / "index.html")


@app.get("/search.js", include_in_schema=False)
def javascript():
    return FileResponse(WEB / "search.js", media_type="application/javascript")


@app.get("/style.css", include_in_schema=False)
def style():
    return FileResponse(WEB / "style.css")


@app.get("/icon.png", include_in_schema=False)
def icon():
    return FileResponse(WEB / "icon.png")
