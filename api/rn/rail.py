import fcntl
import os
import sqlite3
from contextlib import closing
from datetime import UTC, date, datetime, timedelta
from functools import lru_cache
from typing import Protocol

import httpx
from google.transit import gtfs_realtime_pb2 as pb

from .core import Evidence, Journey, Station, local, now, secret
from .static import ROOT, board, fold, station_list

RT = {
    "IT": "https://gtfs.api.opendatahub.com/v1/realtime/sta-time-tables/trip-updates",
    "FR": "https://proxy.transport.data.gouv.fr/resource/sncf-gtfs-rt-trip-updates",
    "CH": "https://api.opentransportdata.swiss/la/gtfs-rt",
}


class Provider(Protocol):
    def search(self, q: str) -> list[Station]: ...
    def departures(self, origin: str, dest: str, d: date, clock: str) -> list[Journey]: ...
    def resolve(self, j: Journey, d: date) -> tuple[Journey | None, str]: ...
    def evidence(self, j: Journey, at: datetime) -> Evidence: ...


def assess(j, feed, at):
    stamp = feed.header.timestamp

    def result(reason, status="unknown"):
        return Evidence(
            reason=reason,
            status=status,
            source=j.source,
            observed=datetime.fromtimestamp(stamp, UTC).isoformat() if stamp else "",
            age=int(at.timestamp() - stamp) if stamp else None,
        )

    if feed.header.incrementality != 0:
        return result("differential")
    if not stamp or not -10 <= at.timestamp() - stamp <= {"FR": 180, "CH": 90, "IT": 90}[j.source]:
        return result("stale")
    matches = []
    for entity in feed.entity:
        tu = entity.trip_update
        if tu.trip.trip_id != j.trip or tu.trip.start_date != j.service:
            continue
        if entity.is_deleted:
            return result("deleted")
        if tu.timestamp and (tu.timestamp > stamp + 10 or at.timestamp() - tu.timestamp > 180):
            return result("stale_update")
        rel = tu.trip.schedule_relationship
        if rel == 3:
            matches.append(("full", "cancelled"))
            continue
        if rel != 0:
            return result("unresolved_relationship")
        verdict = []
        for target in filter(None, [j.boarding, j.end]):
            seq, stop = target.split("|", 1)
            rows = [
                s
                for s in tu.stop_time_update
                if (s.stop_id == stop or (s.HasField("stop_sequence") and s.stop_sequence == int(seq)))
                and (not s.stop_id or s.stop_id == stop)
                and (not s.HasField("stop_sequence") or s.stop_sequence == int(seq))
            ]
            if len(rows) > 1:
                return result("ambiguous")
            verdict.append(rows[0].schedule_relationship if rows else None)
        if 1 in verdict:
            matches.append(("skipped", "cancelled"))
        elif all(v == 0 for v in verdict):
            matches.append(("explicit_stops", "clear"))
        else:
            return result("missing_stop")
    if not matches:
        return result("missing")
    if len(set(matches)) != 1:
        return result("conflict")
    return result(*matches[0])


@lru_cache(maxsize=3)
def parse(path, version):
    return pb.FeedMessage.FromString(path.read_bytes())


def snapshot(market, at):
    ROOT.mkdir(exist_ok=True)
    file = ROOT / (market + ".pb")
    with (ROOT / (market + ".lock")).open("a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        lock.seek(0)
        if at.timestamp() - float(lock.read() or 0) >= {"CH": 30, "FR": 120, "IT": 120}[market]:
            lock.seek(0)
            lock.truncate()
            lock.write(str(at.timestamp()))
            lock.flush()
            headers = {"Authorization": "Bearer " + secret("CH_TOKEN")} if market == "CH" else {}
            if market == "IT":
                headers["Accept"] = "application/x-protobuf"
            res = httpx.get(RT[market], headers=headers, timeout=6)
            res.raise_for_status()
            pb.FeedMessage.FromString(res.content)
            tmp = file.with_suffix(".tmp")
            tmp.write_bytes(res.content)
            tmp.replace(file)
        return parse(file, file.stat().st_mtime_ns)


class Timetable:
    def __init__(self, market):
        self.market = market
        self.db = ROOT / (market + ".db")

    def connect(self):
        return closing(sqlite3.connect(f"file:{self.db}?mode=ro", uri=True))

    def search(self, q):
        if not self.db.exists():
            return []
        with self.connect() as db:
            return station_list(db, q)

    def departures(self, origin, dest, d, clock):
        if not self.db.exists():
            return []
        with self.connect() as db:
            return board(db, self.market, origin, dest, d, clock)

    def resolve(self, j, d):
        if not self.db.exists() or now().timestamp() - self.db.stat().st_mtime > 86400:
            return None, "static_unavailable"
        with self.connect() as db:
            options = board(db, self.market, j.origin, j.destination, d, j.time, resolving=True)
        matches = [a for a in options if a.signature == j.signature]
        if len(matches) == 1:
            return matches[0], "ok"
        if matches or any(a.number == j.number and a.operator == j.operator for a in options):
            return None, "changed"
        # A newly missing row is not a negative calendar exception.
        with self.connect() as db:
            if j.trip and (
                date.fromisoformat(j.day) - datetime.strptime(j.service, "%Y%m%d").date()
            ).days in range(-1, 3):
                key = (
                    d - (date.fromisoformat(j.day) - datetime.strptime(j.service, "%Y%m%d").date())
                ).strftime("%Y%m%d")
                row = db.execute(
                    "select 1 from trips join exceptions using(sid) where id=? and day=? and kind='2'",
                    (j.trip, key),
                ).fetchone()
                if row:
                    return None, "not_scheduled"
        return None, "unresolved"

    def evidence(self, j, at):
        if not j.max_lead:
            return Evidence(source=self.market, reason="unsupported")
        return assess(j, snapshot(self.market, at), at)


def db_stations(xml):
    from xml.etree import ElementTree

    if len(xml) > 10_000_000 or b"<!DOCTYPE" in xml.upper():
        return []
    result = {}
    for place in ElementTree.fromstring(xml).iterfind(".//{*}StopPlace"):
        name = place.findtext("{*}Name")
        for entry in place.findall("{*}keyList/{*}KeyValue"):
            if entry.findtext("{*}Key") != "EVA":
                continue
            eva = entry.findtext("{*}Value", "")
            if name and eva.isdigit():
                result[eva] = Station(
                    id="DE:" + eva,
                    name=name,
                    locality=place.findtext(".//{*}Town") or name,
                    country="DE",
                    zone="Europe/Berlin",
                )
    return list(result.values())


class OpenBoards(Timetable):
    def search(self, q):
        if (
            len(q) < 3
            or not secret("DB_CLIENT")
            or not secret("DB_KEY")
            or secret("OPEN_STATION") != "yes"
        ):
            return []
        ROOT.mkdir(exist_ok=True)
        with (ROOT / "station.lock").open("a+") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            lock.seek(0)
            if now().timestamp() - float(lock.read() or 0) < 1:
                return []
            lock.seek(0)
            lock.truncate()
            lock.write(str(now().timestamp()))
            lock.flush()
            try:
                res = httpx.get(
                    "https://apis.deutschebahn.com/db-api-marketplace/apis/open-station/v1/netex",
                    params={"stopPlaceName": q, "limit": 20},
                    headers={
                        "DB-Client-ID": secret("DB_CLIENT"),
                        "DB-Api-Key": secret("DB_KEY"),
                        "Accept": "application/xml",
                    },
                    timeout=5,
                )
                res.raise_for_status()
                return db_stations(res.content)
            except httpx.HTTPError:
                return []

    def departures(self, origin, dest, d, clock):
        if not secret("DB_CLIENT") or not secret("DB_KEY") or not origin.startswith("DE:"):
            return []
        center = local(d, clock, "Europe/Berlin")
        eva = origin[3:]
        body = {
            "stopPlaceOrStation": {"evaNumbers": [eva], "boardConfigurations": ["NONE"]},
            "timeWindow": {
                "timeStart": (center - timedelta(hours=1)).isoformat(),
                "timeEnd": (center + timedelta(hours=1)).isoformat(),
            },
            "sortBy": "TIME_SCHEDULE",
            "noCancellations": False,
            "maxViaStops": 100,
        }
        headers = {
            "DB-Client-ID": secret("DB_CLIENT"),
            "DB-Api-Key": secret("DB_KEY"),
            "Accept": "application/vnd.de.db.ris+json",
        }
        ROOT.mkdir(exist_ok=True)
        with (ROOT / "de.lock").open("a+") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            lock.seek(0)
            if now().timestamp() - float(lock.read() or 0) < 0.12:
                return []
            lock.seek(0)
            lock.truncate()
            lock.write(str(now().timestamp()))
            lock.flush()
            res = httpx.post(
                "https://apis.deutschebahn.com/db-api-marketplace/apis/open-boards/v1/departures",
                json=body,
                headers=headers,
                timeout=6,
            )
            res.raise_for_status()
        return db_rows(res.json(), origin, dest, d)

    def evidence(self, j, at):
        return Evidence(source="DE", reason="freshness_unverified")


def db_rows(response, origin, dest, d):
    from zoneinfo import ZoneInfo

    results = []
    for row in response.get("departures", []):
        stamp = datetime.fromisoformat(row["timeSchedule"]).astimezone(ZoneInfo("Europe/Berlin"))
        if stamp.date() != d or str(row["evaNumber"]) != origin[3:] or row.get("additional"):
            continue
        t = row["transport"]
        stops = ["DE:" + str(v["evaNumber"]) for v in t.get("via", [])]
        direction = " ".join(t.get("direction", {}).get("texts", []))
        if dest and dest not in stops:
            continue
        results.append(
            Journey(
                origin=origin,
                destination=dest,
                title=origin + " → " + direction,
                operator=t["administrationId"],
                number=str(t["journeyNumber"]),
                route=t["category"],
                direction=direction,
                day=d.isoformat(),
                time=stamp.strftime("%H:%M"),
                zone="Europe/Berlin",
                stops=stops,
                signature=row["departureId"],
                source="DE",
                trip=row["journeyId"],
                service=d.strftime("%Y%m%d"),
                boarding=origin,
                end=dest,
                max_lead=0,
                coverage="boarding_cancelled_unverified"
                if row.get("cancelled")
                else "segment_cancelled_unverified"
                if any(
                    v.get("cancelled") and "DE:" + str(v["evaNumber"]) == dest for v in t.get("via", [])
                )
                else "timetable_only",
            )
        )
    return results


class Disabled(Timetable):
    def search(self, q):
        return []

    def departures(self, *a):
        return []

    def evidence(self, j, at):
        return Evidence(source=self.market, reason="unsupported")


def provider(market) -> Provider:
    if market in RT:
        return Timetable(market)
    if market == "DE":
        return OpenBoards(market)
    if market == "LAB" and os.getenv("PROFILE") == "development":
        from dev.fixture import Simulated

        return Simulated(market)
    return Disabled(market if market == "IT" else "OFF")


def search(q):
    markets = ["CH", "FR", "DE", "IT"]
    if os.getenv("PROFILE") == "development":
        markets.insert(0, "LAB")
    matches = [s for m in markets for s in provider(m).search(q)]
    if q.startswith("DE:") and q[3:].isdigit():
        matches.append(Station(id=q, name=q, locality="EVA", country="DE", zone="Europe/Berlin"))
    return sorted(matches, key=lambda s: fold(s.name) != fold(q))
