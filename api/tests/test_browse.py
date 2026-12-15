import io
import os
import zipfile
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
