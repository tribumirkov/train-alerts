"""One immutable timetable per source. Build separately, then atomically replace."""

import csv
import io
import json
import os
import re
import sqlite3
import unicodedata
import zipfile
from contextlib import closing
from datetime import datetime, timedelta
from hashlib import sha256
from heapq import merge
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx

from .core import Journey, Station, gtfs, local, now

FR = "https://eu.ftp.opendatasoft.com/sncf/plandata/Export_OpenData_SNCF_GTFS_NewTripId.zip"
ROOT = Path(os.getenv("RAIL_DIR", "data"))
ZONES = {
    "CH": "Europe/Zurich",
    "DE": "Europe/Berlin",
    "DE-FV": "Europe/Berlin",
    "IT": "Europe/Rome",
    "FR": "Europe/Paris",
    "AT": "Europe/Vienna",
}


def fold(s):
    return "".join(c for c in unicodedata.normalize("NFKD", s.casefold()) if c.isalnum())


def seconds(s):
    h, m, v = map(int, s.split(":"))
    return 3600 * h + 60 * m + v


def terms(name):
    plain = name.casefold()
    expanded = plain.replace("ä", "ae").replace("ö", "oe").replace("ü", "ue")
    for text in {plain, expanded}:
        yield fold(text.replace("hauptbahnhof", "hbf").replace("bahnhof", ""))
        yield fold(text.replace("hbf", "hauptbahnhof"))


def fetch(url, target):
    if not url.startswith("https://"):
        raise ValueError("https required")
    with httpx.stream("GET", url, timeout=90, follow_redirects=True) as response:
        response.raise_for_status()
        with target.open("wb") as file:
            for chunk in response.iter_bytes():
                file.write(chunk)


WEEKDAYS = "monday tuesday wednesday thursday friday saturday sunday".split()


def load_calendar(db, rows):
    db.executemany(
        "insert into service values(?,?,?,?)",
        (
            (r["service_id"], r["start_date"], r["end_date"], "".join(r[k] for k in WEEKDAYS))
            for r in rows("calendar")
        ),
    )
    db.executemany(
        "insert into exceptions values(?,?,?)",
        ((r["service_id"], r["date"], r["exception_type"]) for r in rows("calendar_dates")),
    )


def build(market, path):
    ROOT.mkdir(exist_ok=True, parents=True)
    target = ROOT / (market + ".new")
    target.unlink(missing_ok=True)
    mapping = ROOT / "stations.json"
    overrides = json.loads(mapping.read_text()) if mapping.exists() else {}
    with zipfile.ZipFile(path) as z, closing(sqlite3.connect(target)) as db:

        def rows(n):
            if n + ".txt" in z.namelist():
                with z.open(n + ".txt") as raw:
                    yield from csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8-sig"))

        freq = {r["trip_id"] for r in rows("frequencies")}
        db.executescript("""
        pragma journal_mode=off;
        pragma temp_store=file;
        pragma cache_size=-8192;
        create table station(id text primary key,name,locality,country,zone,term);
        create table service(sid,first,last,days);
        create table exceptions(sid,day,kind);
        create table trips(id text primary key,sid,operator,number,route,zone);
        create table calls(trip text,station,raw,seq integer,sec integer,board,exit);
        """)
        stops = {r["stop_id"]: r for r in rows("stops")}
        aliases: dict[str, list[str]] = {}
        for translation in rows("translations"):
            if (
                translation.get("table_name") == "stops"
                and translation.get("field_name") == "stop_name"
            ):
                raw = translation.get("record_id", "")
                if raw in stops:
                    canonical = stops[raw].get("parent_station") or raw
                    aliases.setdefault(canonical, []).append(translation["translation"])
        # Some Swiss parent records omit the national station code carried by the platforms.
        codes = {
            row["parent_station"]: row["didok"]
            for row in stops.values()
            if row.get("parent_station") and row.get("didok")
        }
        parents = {}
        for key, r in stops.items():
            parent = r.get("parent_station") or key
            if parent not in stops:
                continue
            sp = stops[parent]
            sid = market + ":" + parent
            parents[key] = sid
            ext = overrides.get(sid, {})
            name = sp["stop_name"]
            # SNCF OCE areas carry UIC codes. Do not assign French nationality to foreign stops.
            uic = re.search(r"(\d{8})$", parent)
            country = "?" if market == "DE-FV" else market
            if market == "FR":
                country = {
                    "87": "FR",
                    "85": "CH",
                    "80": "DE",
                    "83": "IT",
                    "71": "ES",
                    "88": "BE",
                    "82": "LU",
                }.get(uic[1][:2] if uic else "", "?")
            if market == "CH":
                country = {"80": "DE", "85": "CH", "81": "AT", "83": "IT", "87": "FR"}.get(
                    (sp.get("didok") or codes.get(parent) or parent.removeprefix("Parent"))[:2], "?"
                )
            if market == "IT":
                iso = parent.removeprefix("Parent").split(":")[0].upper()
                if iso in ZONES:
                    country = iso
            country = ext.get("country", country)
            zone = ext.get("zone") or sp.get("stop_timezone") or ZONES.get(country, ZONES[market])
            locality = ext.get("locality", name.split(",")[0])
            labels = [name, sid, locality, *sorted(terms(name))]
            labels.extend(aliases.get(parent, []))
            labels.extend(ext.get("aliases", []))
            term = " ".join(map(fold, labels))
            db.execute(
                "insert or ignore into station values(?,?,?,?,?,?)",
                (sid, name, locality, country, zone, term),
            )
        del stops, codes, aliases
        agency = {r.get("agency_id", ""): r for r in rows("agency")}
        routes = {
            r["route_id"]: r
            for r in rows("routes")
            if r["route_type"] == "2" or 100 <= int(r["route_type"]) < 118
        }
        load_calendar(db, rows)
        included = set()

        def trains():
            for r in rows("trips"):
                route = routes.get(r["route_id"])
                if not route or r["trip_id"] in freq:
                    continue
                included.add(r["trip_id"])
                a = (
                    agency[route.get("agency_id", "")]
                    if len(agency) > 1
                    else next(iter(agency.values()))
                )
                number = (
                    r.get("trip_short_name") or (r.get("trip_headsign") if market == "FR" else "") or ""
                )
                yield (
                    r["trip_id"],
                    r["service_id"],
                    a["agency_name"],
                    number,
                    " ".join(dict.fromkeys((route.get("route_short_name") or r["route_id"]).split()))
                    if market == "DE-FV"
                    else r["route_id"],
                    a["agency_timezone"],
                )

        db.executemany("insert into trips values(?,?,?,?,?,?)", trains())
        db.executemany(
            "insert into calls values(?,?,?,?,?,?,?)",
            (
                (
                    r["trip_id"],
                    parents[r["stop_id"]],
                    r["stop_id"],
                    int(r["stop_sequence"]),
                    seconds(r["departure_time"] or r["arrival_time"]),
                    r.get("pickup_type") != "1",
                    r.get("drop_off_type") != "1",
                )
                for r in rows("stop_times")
                if r["trip_id"] in included
                and r["stop_id"] in parents
                and (r["departure_time"] or r["arrival_time"])
            ),
        )
        db.executescript("""
        create index ix_board on calls(station,sec);
        create index ix_trip on calls(trip,seq);
        create index ix_ex on exceptions(sid,day);
        create index ix_sid on service(sid);
        create index ix_zone on trips(zone);
        """)
        if not db.execute("select 1 from calls limit 1").fetchone():
            raise ValueError("Empty rail timetable")
        db.executescript("""
        create table validity as
        select min(lo) as start, max(hi) as end from (
          select min(first) lo, max(last) hi from service
          union all select min(day),max(day) from exceptions where kind='1'
        );
        """)
        db.commit()
    target.replace(ROOT / (market + ".db"))


def station_list(db, q):
    return [
        Station(id=i, name=n, locality=town, country=c, zone=z)
        for i, n, town, c, z in db.execute(
            "select id,name,locality,country,zone from station s where instr(term,?) and exists (select 1 from calls c where c.station=s.id) order by name=? collate nocase desc,length(name),id limit 30",
            (fold(q), q),
        )
    ]


def scope(market, operator, route, number, origin, dest, day):
    # Explicit approved corridors only. Commercial and pairing controls are operator obligations.
    from .core import secret

    file = ROOT / "approved.json"
    static = ROOT / (market + ".db")
    if (
        not static.exists()
        or now().timestamp() - static.stat().st_mtime > 86400
        or not file.exists()
        or not number
    ):
        return 0
    for v in json.loads(file.read_text()):
        if [market, operator, route, origin, dest] == [
            v[k] for k in ("source", "operator", "route", "origin", "destination")
        ] and datetime.fromisoformat(v["until"]) > max(now(), local(day, "23:59", ZONES[market])):
            if market == "FR" and v["class"] in ("TGV", "IC"):
                return 60
            if market == "CH" and secret("CH_TOKEN"):
                return 180
    return 0


BOARD_SIZE = 10


def _runs(db, origin, day, zone, start, end):
    """One ordered service day, with GTFS elapsed seconds measured from local noon minus 12h."""
    key = day.strftime("%Y%m%d")
    zero = gtfs(day, 0, zone)
    lo, hi = (int((bound - zero).total_seconds()) for bound in (start, end))
    sql = """select c.sec,c.trip,c.seq,t.operator,t.number,t.route,c.raw
        from calls c join trips t on c.trip=t.id
        where station=? and sec>=? and sec<? and board and t.zone=?
        and coalesce((select kind from exceptions where sid=t.sid and day=?),
        (select substr(days,?,1) from service where sid=t.sid and ? between first and last))='1'
        order by c.sec,c.trip,c.seq"""
    for sec, *train in db.execute(sql, (origin, lo, hi, zone, key, day.isoweekday(), key)):
        yield zero + timedelta(seconds=sec), *train, key


def board(db, market, origin, dest, d, clock, *, resolving=False):
    r = db.execute("select zone,name from station where id=?", (origin,)).fetchone()
    if not r:
        return []
    zone, name = r
    center = local(d, clock, zone)
    start, end = center, local(d + timedelta(days=1), "00:00", zone)
    if resolving:
        # Watch identity checks must still see earlier revisions and all same-time candidates.
        start = max(local(d, "00:00", zone), center - timedelta(hours=1))
        end = min(end, center + timedelta(hours=1, seconds=1))
    streams = [
        _runs(db, origin, d + timedelta(days=offset), tz, start, end)
        for (tz,) in db.execute("select distinct zone from trips")
        for offset in (-2, -1, 0, 1)
    ]
    results: list[Journey] = []
    for at, trip, seq, op, num, route, raw, key in merge(*streams):
        stamp = at.astimezone(ZoneInfo(zone))
        departure = stamp.strftime("%H:%M")
        if not resolving and len(results) >= BOARD_SIZE and departure != results[-1].time:
            break
        stops = db.execute(
            "select station,name,raw,seq,exit from calls join station on station.id=calls.station where trip=? order by seq",
            (trip,),
        ).fetchall()
        tail = [s for s in stops if s[3] > seq]
        ends = [s for s in tail if s[0] == dest and s[4]]
        if not tail or (dest and len(ends) != 1):
            continue
        out = ends[0] if dest else tail[-1]
        identity = [market, op, num, route, departure, seq, [s[0] for s in stops], dest]
        sig = sha256(json.dumps(identity).encode()).hexdigest()
        lead = scope(market, op, route, num, origin, dest, d)
        results.append(
            Journey(
                origin=origin,
                destination=dest,
                title=name + " → " + out[1],
                operator=op,
                number=num,
                route=route,
                direction=tail[-1][1],
                day=d.isoformat(),
                time=departure,
                zone=zone,
                stops=[s[1] for s in tail if s[3] <= out[3]],
                signature=sig,
                source=market,
                trip=trip,
                service=key,
                boarding=f"{seq}|{raw}",
                end=f"{out[3]}|{out[2]}" if dest else "",
                max_lead=lead,
                coverage="supported" if lead else "timetable_only",
            )
        )
    return results
