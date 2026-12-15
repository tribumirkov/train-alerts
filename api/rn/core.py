import os
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import NoReturn
from uuid import uuid4
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field


def secret(name, default=""):
    path = os.getenv(name + "_FILE")
    mounted = Path("/run/rail") / name.lower()
    if not path and mounted.is_file():
        return mounted.read_text().strip()
    return Path(path).read_text().strip() if path else os.getenv(name, default)


def now():
    return datetime.now(UTC)


def uid():
    return str(uuid4())


def fail(code, status=422) -> NoReturn:
    raise HTTPException(status, code)


def local(day: date, clock: str, zone: str):
    # Reject gaps and ambiguous wall times. Never silently move a check.
    wall = datetime.combine(day, time.fromisoformat(clock))
    tz = ZoneInfo(zone)
    a = wall.replace(tzinfo=tz)
    if a.utcoffset() != a.replace(fold=1).utcoffset() or a.astimezone(UTC).astimezone(tz) != a:
        fail("clock_change")
    return a.astimezone(UTC)


def gtfs(day, seconds, zone):
    # GTFS defines zero as local noon minus 12 elapsed hours.
    return local(day, "12:00", zone) + timedelta(seconds=seconds - 43200)


class Station(BaseModel):
    id: str
    name: str
    locality: str
    country: str
    zone: str


class Journey(BaseModel):
    origin: str
    destination: str = ""
    title: str
    operator: str
    number: str
    route: str
    direction: str
    day: str
    time: str
    zone: str
    stops: list[str]
    signature: str
    source: str
    trip: str
    service: str
    boarding: str
    end: str
    max_lead: int
    coverage: str


class Rule(BaseModel):
    model_config = ConfigDict(extra="forbid")
    journey: Journey
    weekdays: list[int] = Field(default_factory=list, max_length=7)
    check: str = Field(pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    previous: bool = False
    wake: str = ""
    tone: str = Field(default="default", pattern="^(default|harbor|chime)$")
    device: str = ""


def times(rule: Rule, d: date):
    j = rule.journey
    dep = local(d, j.time, j.zone)
    check = local(d - timedelta(days=int(rule.previous)), rule.check, j.zone)
    wake = None
    if rule.wake:
        if len(rule.wake) != 5 or not rule.device:
            fail("alarm_setup")
        try:
            wake = local(d, rule.wake, j.zone)
        except ValueError:
            fail("invalid_time")
        if rule.previous and wake >= dep:
            wake = local(d - timedelta(days=1), rule.wake, j.zone)
        if not check + timedelta(minutes=3) <= wake < dep:
            fail("alarm_lead")
    if check >= dep:
        fail("invalid_time")
    if (dep - check).total_seconds() > j.max_lead * 60:
        fail("outside_coverage")
    return check, dep, wake


def dates(rule: Rule, begin: date, limit=21):
    start = date.fromisoformat(rule.journey.day)
    if not rule.weekdays:
        yield start
        return
    if not set(rule.weekdays) <= set(range(1, 8)):
        fail("invalid_days")
    for offset in range(limit):
        d = max(start, begin) + timedelta(days=offset)
        if d.isoweekday() in rule.weekdays:
            yield d


class Evidence(BaseModel):
    status: str = "unknown"
    reason: str
    source: str
    observed: str = ""
    age: int | None = None


class Coverage(BaseModel):
    source: str
    status: str
    minutes: int
