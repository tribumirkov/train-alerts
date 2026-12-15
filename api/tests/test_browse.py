import io
import os
import sqlite3
import zipfile
from contextlib import closing, contextmanager
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient

from rn import api, browse, catalog, static

AT = datetime(2030, 1, 7, 5, tzinfo=UTC)


def dataset():
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        for name, table in {
            "agency": "agency_id,agency_name,agency_timezone\n1,Sample,Europe/Paris",
            "calendar_dates": "service_id,date,exception_type\ns,20300107,1",
            "stops": "stop_id,stop_name\na,Hauptbahnhof\nb,Étoile",
            "routes": "route_id,route_type,agency_id,route_short_name\nr,2,1,EC EC",
            "trips": "route_id,service_id,trip_id\nr,s,k",
            "stop_times": "trip_id,stop_id,stop_sequence,departure_time\nk,a,1,08:00:00\nk,b,2,09:00:00",
        }.items():
            z.writestr(name + ".txt", table)
    return data.getvalue()


@pytest.fixture
def site(tmp_path, monkeypatch):
    monkeypatch.setattr(static, "ROOT", tmp_path)
    monkeypatch.setattr(browse, "now", lambda: AT)
    monkeypatch.setattr(catalog, "update", lambda stop: None)
    monkeypatch.setattr(browse, "bucket", 90)
    with TestClient(browse.app) as client:
        assert client.get("/health").status_code == 503
        archive = tmp_path / "schedule.zip"
        archive.write_bytes(dataset())
        static.build("DE-FV", archive)
        stamp = AT.timestamp()
        os.utime(tmp_path / "DE-FV.db", (stamp, stamp))
        yield client


def test_public_contract(site, monkeypatch):
    paths = site.get("/openapi.json").json()["paths"]
    assert set(paths) == {"/health", "/ready", "/v1/coverage", "/v1/stations", "/v1/departures"}
    for path in paths:
        assert set(paths[path]) == {"get"}
        if path.startswith("/v1/"):
            original = api.app.openapi()["paths"][path]["get"]
            actual = paths[path]["get"]
            for key in ("operationId", "parameters", "responses"):
                assert actual.get(key) == original.get(key)
    assert site.post("/v1/watches", json={}).status_code == 404
    assert site.get("/health").json()["mode"] == "timetable_only"
    assert site.get("/v1/stations?q=etoile").json()[0]["name"] == "Étoile"
    assert site.get("/v1/stations?q=hbf").json()[0]["id"] == "DE-FV:a"
    assert site.get("/v1/coverage").json()[0]["minutes"] == 0
    monkeypatch.setattr(static, "scope", lambda *a: 60)
    params = dict(origin="DE-FV:a", destination="DE-FV:b", day="2030-01-07", clock="08:00")
    path = "/v1/departures"
    (trip,) = site.get(path, params=params).json()
    assert (trip["route"], trip["number"], trip["coverage"], trip["max_lead"]) == (
        "EC",
        "",
        "timetable_only",
        0,
    )
    for arg in [dict(destination="CH:b"), dict(origin="../secrets:x"), dict(clock="25:90")]:
        assert site.get(path, params=params | arg).status_code == 422
    assert site.get(path, params=params | dict(day="2030-01-08")).json() == []
    assert site.get("/").headers["referrer-policy"] == "no-referrer"
    monkeypatch.setattr(browse, "now", lambda: AT + timedelta(days=1))
    assert site.get("/health").status_code == 503


def test_refresh_retains_good_cache(site, tmp_path):
    cache = {}

    def fetch(request):
        return httpx.Response(200, content=dataset(), headers={"etag": "v1"})

    with httpx.Client(transport=httpx.MockTransport(fetch)) as client:
        catalog.refresh("FR", cache, client)
    good = (tmp_path / "FR.db").read_bytes()

    def unchanged(request):
        assert request.headers["If-None-Match"] == "v1"
        return httpx.Response(304)

    with httpx.Client(transport=httpx.MockTransport(unchanged)) as client:
        catalog.refresh("FR", cache, client)
    with httpx.Client(
        transport=httpx.MockTransport(lambda r: httpx.Response(200, content=b"broken"))
    ) as client:
        with pytest.raises(zipfile.BadZipFile):
            catalog.refresh("FR", cache, client)
    assert (tmp_path / "FR.db").read_bytes() == good
    assert not list(tmp_path.glob("*.part")) and not list(tmp_path.glob("*.new"))
    assert catalog.available("FR", AT) is None


def test_publication_selection():
    base = "https://data.opentransportdata.swiss/dataset/abc/resource/123/download/gtfs_fp2027_"
    link = base + "20261210.zip"
    page = f'<a href="{link}"><a href="{base}20261201.zip">'
    assert catalog.swiss_link(page) == link
    with pytest.raises(ValueError):
        catalog.swiss_link(page.replace(".swiss/", ".swiss.example/"))


@contextmanager
def edit_schedule(tmp_path):
    path = tmp_path / "DE-FV.db"
    with closing(sqlite3.connect(path)) as db, db:
        yield db
    os.utime(path, (AT.timestamp(), AT.timestamp()))


def add_train(db, trip, departure, *, sid="s", board=True, exit=True, dest="b"):
    db.execute(
        "insert into trips values (?,?,?,?,?,?)", (trip, sid, "Sample", trip, "EC", "Europe/Paris")
    )
    sec = static.seconds(departure + ":00")
    db.execute("insert into calls values (?,?,?,?,?,?,?)", (trip, "DE-FV:a", "a", 1, sec, board, 1))
    if dest:
        db.execute(
            "insert into calls values (?,?,?,?,?,?,?)",
            (trip, "DE-FV:" + dest, dest, 2, sec + 60, 0, exit),
        )


def test_next_direct_departures(site, tmp_path):
    with edit_schedule(tmp_path) as db:
        db.execute(
            "insert into station select 'DE-FV:c','Other',locality,country,zone,'other' from station limit 1"
        )
        db.execute("insert into service values ('daily','20300101','20300131','1111111')")
        db.execute("insert into exceptions values ('daily','20300107','2')")
        add_train(db, "removed", "08:01", sid="daily")
        add_train(db, "before", "07:59")
        add_train(db, "terminal", "08:02", dest="")
        add_train(db, "setdown", "08:03", board=False)
        add_train(db, "pickup", "08:04", exit=False)
        add_train(db, "other", "08:05", dest="c")
        for hour in reversed(range(9, 20)):
            add_train(db, str(hour), f"{hour:02}:00")
        add_train(db, "same-minute", "17:00")
    params = dict(origin="DE-FV:a", day="2030-01-07", clock="08:00")
    direct = site.get("/v1/departures", params=params | dict(destination="DE-FV:b")).json()
    assert [j["trip"] for j in direct] == ["k", *map(str, range(9, 18)), "same-minute"]
    board = site.get("/v1/departures", params=params).json()
    assert [j["trip"] for j in board] == ["k", "pickup", "other", *map(str, range(9, 16))]


def test_departures_stop_at_boarding_midnight(site, tmp_path):
    with edit_schedule(tmp_path) as db:
        db.execute("insert into exceptions values ('overnight','20300106','1')")
        add_train(db, "overnight", "24:10", sid="overnight")
        add_train(db, "last", "23:59")
        add_train(db, "tomorrow", "24:00")
    params = dict(origin="DE-FV:a", day="2030-01-07")
    rows = site.get("/v1/departures", params=params | dict(clock="00:00")).json()
    assert [(j["trip"], j["time"]) for j in rows] == [
        ("overnight", "00:10"),
        ("k", "08:00"),
        ("last", "23:59"),
    ]
    rows = site.get("/v1/departures", params=params | dict(clock="23:59")).json()
    assert [j["trip"] for j in rows] == ["last"]


def test_departures_across_spring_clock_change(site, tmp_path):
    with edit_schedule(tmp_path) as db:
        db.execute("update validity set end='20300331'")
        db.execute("insert into service values ('sun','20300301','20300331','0000001')")
        add_train(db, "early", "02:55", sid="sun")  # 01:55 CET from local noon minus 12h
        add_train(db, "late", "03:10", sid="sun")
        add_train(db, "tomorrow", "24:00", sid="sun")
    params = dict(origin="DE-FV:a", day="2030-03-31", clock="01:55")
    rows = site.get("/v1/departures", params=params).json()
    assert [j["time"] for j in rows] == ["01:55", "03:10"]
