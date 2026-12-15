import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select

from dev.fixture import Simulated
from rn import api, apple, jobs, rail
from rn.core import Rule, dates, gtfs, local, times, uid
from rn.db import Account, Device, Entry, Ledger, Occurrence, Outbox, Session, Watch

T = datetime(2030, 1, 7, 5, tzinfo=UTC)


def journey():
    return Simulated("LAB").departures("LAB:A", "LAB:B", T.date(), "08:00")[0]


def rule():
    return Rule(journey=journey(), check="06:00", weekdays=[1, 2, 3])


@pytest.fixture(autouse=True)
def reset(monkeypatch):
    assert os.getenv("ALLOW_TEST_DATABASE") == "yes", "Use isolated test DB only"
    monkeypatch.setenv("PROFILE", "development")
    with Session.begin() as s:
        s.execute(delete(Account).where(Account.subject.like("spec-%")))
        s.execute(delete(Entry).where(Entry.id.like("rate:%")))


def add(subscribed=False):
    with Session.begin() as s:
        a = Account(subject="spec-" + uid())
        if subscribed:
            a.state = "active"
            a.expires = T + timedelta(days=2)
            a.reconciled = T
        s.add(a)
        s.flush()
        return a.id


def book(key):
    with Session.begin() as s:
        a = s.get(Account, key, with_for_update=True)
        return jobs.activate(s, a, rule(), T - timedelta(hours=1)).id


def test_free_race():
    key = add()

    def race(i):
        try:
            return book(key)
        except HTTPException as e:
            return e.detail

    with ThreadPoolExecutor(4) as pool:
        assert list(pool.map(race, range(4))).count("reserved") == 3
    with ThreadPoolExecutor(4) as pool:
        handles = list(pool.map(lambda i: jobs.claim(Occurrence, T), range(4)))
    assert handles.count(None) == 3
    handle = next(h for h in handles if h)
    for _ in range(2):
        jobs.run(Occurrence, handle, lambda: T)
    with Session() as s:
        assert s.get(Account, key).used == handle[0]
        assert s.scalar(select(func.count()).select_from(Ledger).filter_by(account=key)) == 1
        assert s.scalar(select(Watch).filter_by(account=key)).status == "plus_required"
    with pytest.raises(HTTPException):
        book(key)


@pytest.mark.parametrize("outcome", ["unknown", "missed", "not_scheduled", "paused", "clear"])
def test_settlement(outcome, monkeypatch):
    key = add()
    wid = book(key)
    h = jobs.claim(Occurrence, T)
    monkeypatch.setenv("SIMULATE", outcome)
    if outcome == "paused":
        with Session.begin() as s:
            jobs.suspend(s, s.get(Account, key), s.get(Watch, wid), "paused")
    jobs.run(Occurrence, h, lambda: T + timedelta(minutes=3) if outcome == "missed" else T)
    with Session() as s:
        a = s.get(Account, key)
        assert not a.reserved and bool(a.used) == (outcome == "clear")
        assert s.get(Occurrence, h[0]).status == outcome
        assert not s.scalar(select(Outbox))


def test_retry_lease_and_delivery(monkeypatch):
    key = add(True)
    book(key)
    with Session.begin() as db:
        db.add(Device(account=key, scope=uid(), token=uid(), environment="Sandbox", enabled=True))
    old = jobs.claim(Occurrence, T)
    other = jobs.claim(Occurrence, T + timedelta(seconds=30))
    jobs.run(Occurrence, old, lambda: T)
    jobs.run(Occurrence, other, lambda: T + timedelta(seconds=30))
    h = jobs.claim(Outbox, T + timedelta(seconds=30))
    monkeypatch.setattr(apple, "send", lambda *a: "retry")
    jobs.run(Outbox, h, lambda: T + timedelta(seconds=30))
    late = T + timedelta(hours=3)
    jobs.run(Outbox, jobs.claim(Outbox, late), lambda: late)
    with Session() as db:
        assert db.get(Outbox, h[0]).status == "expired"
        assert not db.get(Account, key).used


def test_isolation_refresh_deletion():
    client = TestClient(api.app)
    key = add()
    wid = book(key)
    other = add()
    with Session.begin() as s:
        tokens = apple.issue(s, s.get(Account, other))
    h = {"Authorization": "Bearer " + tokens["access"]}
    assert client.delete("/v1/watches/" + wid, headers=h).status_code == 404
    assert client.get("/v1/watches", headers=h).json() == []
    assert client.get("/v1/alarms", headers=h).status_code == 401
    reply = client.post("/v1/auth/refresh", json={"value": tokens["refresh"]})
    assert reply.status_code == 200
    assert client.get("/v1/watches", headers=h).status_code == 401
    assert (
        client.delete(
            "/v1/account", headers={"Authorization": "Bearer " + reply.json()["access"]}
        ).status_code
        == 200
    )


def test_calendar():
    r = rule()
    r.previous = True
    r.check = "22:00"
    r.wake = "07:00"
    r.device = uid()
    assert [i.weekday() for i in dates(r, T.date(), 7)] == [0, 1, 2]
    assert times(r, T.date())[0].weekday() == 6
    for d in (date(2026, 3, 29), date(2026, 10, 25)):
        with pytest.raises(HTTPException):
            local(d, "02:30", "Europe/Zurich")
    assert gtfs(T.date(), 25 * 3600, "Europe/Paris").day == 8


def test_lifecycle():
    a = Account(id=uid(), signed=0)
    tx = SimpleNamespace(
        bundleId=apple.BUNDLE,
        environment=apple.Environment.SANDBOX,
        productId=apple.PRODUCT,
        appAccountToken=a.id,
        rawInAppOwnershipType="PURCHASED",
        originalTransactionId=uid(),
        signedDate=10,
        expiresDate=T.timestamp() * 1000,
        revocationDate=None,
        isUpgraded=False,
    )
    for status, state in [
        (1, "active"),
        (3, "retry"),
        (4, "grace"),
        (2, "expired"),
        (5, "revoked"),
        (1, "active"),
    ]:
        tx.signedDate += 1
        apple.apply(a, tx, status, SimpleNamespace(gracePeriodExpiresDate=tx.expiresDate))
        assert a.state == state
        assert apple.paid(a, apple.now()) == (state in ("active", "grace"))
    tx.revocationDate = 1
    tx.signedDate = 20
    apple.apply(a, tx, 1)
    tx.revocationDate = None
    tx.signedDate = 10
    apple.apply(a, tx, 1)
    assert a.state == "revoked"
    tx.appAccountToken = uid()
    with pytest.raises(HTTPException):
        apple.apply(a, tx, 1)


@pytest.mark.parametrize("market", ["CH", "FR"])
def test_segment_and_conflict(market):
    j = journey()
    j.source = market
    f = rail.pb.FeedMessage()
    f.header.gtfs_realtime_version = "2.0"
    f.header.timestamp = int(T.timestamp())

    def observe():
        return rail.assess(j, f, T).status

    assert observe() == "unknown"
    tu = f.entity.add(id="one").trip_update
    tu.trip.trip_id = j.trip
    tu.trip.start_date = j.service
    tu.trip.schedule_relationship = 3
    assert observe() == "cancelled"
    tu.trip.schedule_relationship = 0
    tu.stop_time_update.add(stop_id="a").departure.delay = 120
    end = tu.stop_time_update.add(stop_id="b")
    tu.stop_time_update.add(stop_id="beyond", schedule_relationship=1)
    assert observe() == "clear"
    end.schedule_relationship = 1
    assert observe() == "cancelled"
    j.end = ""
    assert observe() == "clear"
    f.entity.add(id="two").trip_update.CopyFrom(tu)
    f.entity[1].trip_update.trip.schedule_relationship = 3
    assert observe() == "unknown"
    f.header.timestamp -= 500
    assert observe() == "unknown"


def test_other_markets(monkeypatch, tmp_path):
    monkeypatch.setattr(rail, "ROOT", tmp_path)
    assert not rail.provider("IT").search("Roma")
    assert not rail.provider("DE").evidence(journey(), T).status == "cancelled"
    assert rail.fold("Zürich") == rail.fold("ZURICH")
    monkeypatch.setenv("PROFILE", "production")
    assert not rail.provider("LAB").search("test")


def test_device_lifecycle_and_dedicated_token():
    client = TestClient(api.app)
    key = add(True)
    with Session.begin() as s:
        tokens = apple.issue(s, s.get(Account, key))
    h = {"Authorization": "Bearer " + tokens["access"]}
    registration = {"environment": "Sandbox", "enabled": True, "token": os.urandom(32).hex()}
    phone = client.post("/v1/devices", headers=h, json=registration)
    assert phone.status_code == 200
    scope = {"Authorization": "Bearer " + phone.json()["scope"]}
    assert client.get("/v1/alarms", headers=scope).status_code == 200
    assert client.get("/v1/watches", headers=scope).status_code == 401
    registration.update(id=phone.json()["id"], token=os.urandom(32).hex())
    assert client.post("/v1/devices", headers=h, json=registration).status_code == 200
    assert client.get("/v1/alarms", headers=scope).status_code == 401


def test_lapsed_plus_does_not_spend_unused_credit():
    key = add(True)
    wid = book(key)
    with Session.begin() as db:
        db.get(Account, key).expires = T
    jobs.run(Occurrence, jobs.claim(Occurrence, T), lambda: T)
    with Session() as db:
        assert db.get(Watch, wid).status == "plus_required"
        assert not db.get(Account, key).used


def test_one_snapshot_for_multiple_accounts(tmp_path, monkeypatch):
    f = rail.pb.FeedMessage()
    f.header.gtfs_realtime_version = "2.0"
    f.header.timestamp = int(T.timestamp())
    count = []

    def get(*args, **kwargs):
        count.append(1)
        return SimpleNamespace(content=f.SerializeToString(), raise_for_status=lambda: None)

    monkeypatch.setattr(rail, "ROOT", tmp_path)
    monkeypatch.setattr(rail.httpx, "get", get)
    with ThreadPoolExecutor(5) as pool:
        list(pool.map(lambda i: rail.snapshot("FR", T), range(5)))
    assert len(count) == 1


def test_openboards():
    rows = rail.db_rows(
        {
            "departures": [
                {
                    "evaNumber": "1",
                    "timeSchedule": "2030-01-07T06:00:00+01:00",
                    "transport": {
                        "journeyNumber": "1",
                        "category": "Test",
                        "administrationId": "example",
                        "via": [{"evaNumber": "2"}],
                    },
                    "departureId": "d",
                    "journeyId": "t",
                    "cancelled": True,
                }
            ]
        },
        "DE:1",
        "DE:2",
        T.date(),
    )
    assert rows[0].max_lead == 0
    assert rows[0].stops == ["DE:2"]


def test_apns_invalid_cleanup(monkeypatch):
    device = SimpleNamespace(enabled=True, token=os.urandom(32).hex(), environment="Sandbox")
    monkeypatch.setattr(apple, "provider_token", lambda b: "simulation")
    monkeypatch.setattr(
        apple.httpx.Client,
        "post",
        lambda *a, **kw: SimpleNamespace(status_code=410, json=lambda: {"reason": "Unregistered"}),
    )
    assert apple.send(device, SimpleNamespace(departure=T, id=uid())) == "invalid"
    assert device.token is None and not device.enabled


def test_plan_revision_and_nonrunning(tmp_path, monkeypatch):
    import zipfile

    from rn import static

    monkeypatch.setattr(rail, "ROOT", tmp_path)
    monkeypatch.setattr(static, "ROOT", tmp_path)
    files = {
        "agency": "agency_id,agency_name,agency_timezone\n1,Sample,Europe/Paris",
        "calendar_dates": "service_id,date,exception_type\nr,20300106,1\nr,20300107,2",
        "stops": "stop_id,stop_name\na,Étoile\nb,Étoile\nc,See",
        "routes": "route_id,route_type,agency_id\nr,2,1",
        "trips": "route_id,service_id,trip_id,trip_short_name\nr,r,k,55",
        "stop_times": "trip_id,stop_id,stop_sequence,departure_time\nk,a,1,25:10:00\nk,b,2,25:25:00\nk,c,3,26:00:00",
    }

    def load():
        with zipfile.ZipFile(tmp_path / "s.zip", "w") as z:
            for n, data in files.items():
                z.writestr(n + ".txt", data)
        static.build("FR", tmp_path / "s.zip")

    load()
    p = rail.provider("FR")
    assert len(p.search("etoile")) == 2
    j = p.departures("FR:a", "FR:c", T.date(), "01:10")[0]
    assert j.service == "20300106"
    assert p.resolve(j, T.date() + timedelta(days=1))[1] == "not_scheduled"
    files["trips"] = files["trips"].replace(",k,", ",new,")
    files["stop_times"] = files["stop_times"].replace("k,", "new,")
    load()
    assert p.resolve(j, T.date())[0].trip == "new"
    files["stop_times"] = files["stop_times"].replace("25:10", "25:20")
    load()
    assert p.resolve(j, T.date())[1] == "changed"
    files["stop_times"] = files["stop_times"].replace("25:20", "25:00")
    load()
    assert p.departures("FR:a", "FR:c", T.date(), "01:10") == []
    assert p.resolve(j, T.date())[1] == "changed"


def test_open_station_and_italian_limit():
    rows = rail.db_stations(
        b'<ns:root xmlns:ns="urn:test"><StopPlace><keyList><KeyValue><Key>EVA</Key><Value>1</Value></KeyValue></keyList><Name>Sample</Name></StopPlace></ns:root>'
    )
    assert rows[0].id == "DE:1"
    j = journey()
    j.source = "IT"
    j.max_lead = 0
    assert rail.provider("IT").evidence(j, T).reason == "unsupported"


def test_notification_replay(monkeypatch):
    key = add()
    tx = SimpleNamespace(
        bundleId=apple.BUNDLE,
        environment=apple.Environment.SANDBOX,
        productId=apple.PRODUCT,
        appAccountToken=key,
        rawInAppOwnershipType="PURCHASED",
        originalTransactionId=uid(),
        signedDate=10,
        expiresDate=T.timestamp() * 1000,
        revocationDate=None,
        isUpgraded=False,
    )
    event = SimpleNamespace(
        notificationUUID=uid(),
        signedDate=11,
        data=SimpleNamespace(
            signedTransactionInfo="test", signedRenewalInfo=None, status=SimpleNamespace(value=1)
        ),
    )
    mock = SimpleNamespace(
        verify_and_decode_notification=lambda x: event,
        verify_and_decode_signed_transaction=lambda x: tx,
    )
    monkeypatch.setattr(apple, "verifier", lambda: mock)
    with Session.begin() as s:
        apple.hook(s, "mock")
        event.data.status.value = 5
        apple.hook(s, "mock")
        assert s.get(Account, key).state == "active"
        event.notificationUUID = uid()
        event.signedDate = 9
        apple.hook(s, "old")
        assert s.get(Account, key).state == "active"
        event.notificationUUID = uid()
        event.signedDate = 12
        apple.hook(s, "new")
        assert s.get(Account, key).state == "revoked"


def test_reinstatement_and_deleted():
    j = journey()
    j.source = "FR"
    f = rail.pb.FeedMessage()
    f.header.gtfs_realtime_version = "2.0"
    f.header.timestamp = int(T.timestamp())
    en = f.entity.add(id="one")
    tu = en.trip_update
    tu.trip.trip_id = j.trip
    tu.trip.start_date = j.service
    tu.trip.schedule_relationship = 3
    assert rail.assess(j, f, T).status == "cancelled"
    f.header.incrementality = 1
    assert rail.assess(j, f, T).status == "unknown"
    f.header.incrementality = 0
    en.is_deleted = True
    assert rail.assess(j, f, T).status == "unknown"
    en.is_deleted = False
    tu.trip.schedule_relationship = 0
    tu.stop_time_update.add(stop_id="a", schedule_relationship=0)
    tu.stop_time_update.add(stop_id="b", schedule_relationship=0)
    assert rail.assess(j, f, T).status == "clear"


def test_provider_failure_never_charges(monkeypatch):
    key = add()
    book(key)

    def outage(*args):
        raise TimeoutError()

    monkeypatch.setattr(jobs, "read", outage)
    for n in range(5):
        stamp = T + timedelta(seconds=n * 18)
        handle = jobs.claim(Occurrence, stamp)
        jobs.run(Occurrence, handle, lambda: stamp)
    with Session() as db:
        assert db.get(Occurrence, handle[0]).status == "unknown"
        assert not db.get(Account, key).reserved
        assert not db.get(Account, key).used


def test_apple_nonce_replay_and_account_lifetime(monkeypatch):
    from cryptography.fernet import Fernet

    from rn.db import Challenge

    nonce = apple.random()
    monkeypatch.setenv("VAULT_KEY", Fernet.generate_key().decode())
    subject = "spec-" + uid()
    monkeypatch.setattr(apple, "decode", lambda token: {"nonce": apple.digest(nonce), "sub": subject})
    monkeypatch.setattr(
        apple,
        "auth_call",
        lambda *a, **kw: SimpleNamespace(json=lambda: {"id_token": "mock", "refresh_token": uid()}),
    )
    with Session.begin() as s:
        s.add(Challenge(id=apple.digest(nonce), expires=apple.now() + timedelta(minutes=1)))
    with Session.begin() as s:
        auth = apple.login(s, "mock", "code", nonce)
        a = s.get(Account, auth["account"])
        a.used = uid()
    with pytest.raises(HTTPException):
        with Session.begin() as s:
            apple.login(s, "mock", "code", nonce)
    nonce = apple.random()
    with Session.begin() as s:
        s.add(Challenge(id=apple.digest(nonce), expires=apple.now() + timedelta(minutes=1)))
    with Session.begin() as s:
        again = apple.login(s, "mock", "next", nonce)
        assert again["account"] == auth["account"]
        a = s.get(Account, again["account"])
        assert a.used
        assert apple.remove(s, a)["revoked"]
    with Session() as s:
        assert not s.get(Account, auth["account"])


def test_apns_expiration_and_privacy(monkeypatch):
    import json

    sent = []

    def capture(self, url, **kw):
        sent.append(kw)
        return SimpleNamespace(status_code=200)

    device = SimpleNamespace(enabled=True, token=os.urandom(32).hex(), environment="Sandbox")
    monkeypatch.setattr(apple, "provider_token", lambda b: "simulation")
    monkeypatch.setattr(apple.httpx.Client, "post", capture)
    o = SimpleNamespace(departure=T, id=uid())
    assert apple.send(device, o) == "accepted"
    payload = sent[0]
    assert payload["headers"]["apns-expiration"] == str(int(T.timestamp()))
    assert payload["headers"]["apns-collapse-id"] == o.id
    assert payload["json"]["aps"]["alert"] == {
        "title-loc-key": "Peachline",
        "loc-key": "Your train is cancelled. Open Peachline for details.",
    }
    assert device.token not in json.dumps(payload["json"])
