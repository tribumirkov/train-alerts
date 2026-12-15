import os
from datetime import date, timedelta

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert

from . import apple, jobs, rail
from .core import Coverage, Journey, Rule, Station, fail, now
from .db import Account, Challenge, Credential, Device, Entry, Occurrence, Outbox, Session, Watch

app = FastAPI(title="Peachline", version="1.0.0", docs_url=None, redoc_url=None)


def session():
    with Session.begin() as db:
        yield db


DB = Depends(session)


def bearer(authorization: str = Header(default="")):
    if not authorization.startswith("Bearer "):
        fail("sign_in", 401)
    return authorization[7:]


TOKEN = Depends(bearer)


def owner(db=DB, token=TOKEN):
    c = apple.identify(db, token)
    account = db.get(Account, c.account, with_for_update=True)
    if not account:
        fail("sign_in", 401)
    return account


AUTH = Depends(owner)


def phone(db=DB, token=TOKEN):
    device = db.scalar(select(Device).filter_by(scope=apple.digest(token)))
    if not device or device.touched < now() - timedelta(days=90):
        fail("sign_in", 401)
    return device


PHONE = Depends(phone)


def proxy_addresses():
    import socket

    if not os.getenv("TRUST_COMPOSE_PROXY"):
        return set()
    try:
        return set(socket.gethostbyname_ex("proxy")[2])
    except OSError:
        return set()


def rate(ip, bucket, auth):
    with Session.begin() as db:
        return db.scalar(
            insert(Entry)
            .values(id=f"rate:{bucket}:{int(auth)}:" + apple.digest(ip))
            .on_conflict_do_update(index_elements=["id"], set_={"count": Entry.count + 1})
            .returning(Entry.count)
        )


@app.middleware("http")
async def limit(request: Request, call_next):
    if request.url.path.startswith("/v1/"):
        ip = request.client.host if request.client else "local"
        if ip in await run_in_threadpool(proxy_addresses):
            ip = request.headers.get("x-forwarded-for", ip).split(",")[-1].strip()
        bucket = int(now().timestamp()) // 60
        auth = request.url.path.startswith("/v1/auth/")
        count = await run_in_threadpool(rate, ip, bucket, auth)
        if not count or count > (20 if auth else 180):
            return JSONResponse({"detail": "rate_limit"}, 429)
    return await call_next(request)


@app.get("/health")
def health():
    return {"ok": True}


@app.get("/ready")
def ready(db=DB):
    worker = db.get(Entry, "worker")
    if not worker or worker.at < now() - timedelta(seconds=90):
        fail("worker", 503)
    return {"ok": True}


@app.get("/metrics", response_class=PlainTextResponse)
def metrics(db=DB):
    result = []
    for e in db.scalars(select(Entry).where(~Entry.id.like("rate:%"), ~Entry.id.like("apple:%"))):
        result.append(f'rail_events_total{{event="{e.id}"}} {e.count}')
        if e.id == "worker":
            result.append(f"rail_worker_age {(now() - e.at).total_seconds()}")
    for kind in (Occurrence, Outbox):
        due = db.scalar(select(func.min(kind.available)).filter_by(status="pending"))
        result.append(
            f'rail_lag{{queue="{kind.__tablename__}"}} {max(0, (now() - due).total_seconds()) if due else 0}'
        )
    for market in rail.RT:
        file = rail.ROOT / (market + ".pb")
        if file.exists():
            result.append(
                f'rail_source_age{{market="{market}"}} {int(now().timestamp()) - rail.parse(file, file.stat().st_mtime_ns).header.timestamp}'
            )
    return "\n".join(result) + "\n"


class Credentials(BaseModel):
    account: str
    access: str
    refresh: str


class Login(BaseModel):
    token: str
    code: str
    nonce: str


class Value(BaseModel):
    value: str


class Ok(BaseModel):
    ok: bool = True


class Removal(BaseModel):
    revoked: bool


class Registration(BaseModel):
    id: str = ""
    token: str = Field(default="", pattern=r"^(?:[0-9a-f]{32,512})?$")
    enabled: bool
    environment: str


class Registered(BaseModel):
    id: str
    scope: str


class Plan(BaseModel):
    account: str
    used: bool
    reserved: str
    paid: bool
    state: str
    expires: str


class Notice(BaseModel):
    signedPayload: str


class Action(BaseModel):
    action: str


class Alarm(BaseModel):
    id: str
    watch: str
    wake: str
    tone: str
    due: str
    status: str


class Result(BaseModel):
    id: str
    day: str
    due: str
    status: str
    finished: str
    reason: str
    source: str
    observed: str
    age: int
    billing: str
    push: str
    alarm: str


class Board(BaseModel):
    id: str
    rule: Rule
    status: str
    upcoming: list[Result]
    history: list[Result]


@app.get("/v1/stations", response_model=list[Station], operation_id="stations")
def stations(q: str = Query(min_length=2, max_length=100)):
    return rail.search(q)


@app.get("/v1/departures", response_model=list[Journey], operation_id="departures")
def departures(
    origin: str,
    day: date,
    clock: str = Query(pattern=r"^([01]\d|2[0-3]):[0-5]\d$"),
    destination: str = "",
):
    return rail.provider(origin.split(":")[0]).departures(origin, destination, day, clock)


@app.get("/v1/coverage", response_model=list[Coverage], operation_id="coverage")
def coverage():
    return [
        Coverage(
            source=m,
            status=("route_specific" if (rail.ROOT / "approved.json").exists() else "timetable_only")
            if (rail.ROOT / (m + ".db")).exists() and m in rail.RT
            else "unavailable",
            minutes=n,
        )
        for m, n in (("DE", 0), ("CH", 180), ("FR", 60), ("IT", 0))
    ]


@app.post("/v1/auth/challenge", response_model=Value, operation_id="challenge")
def challenge(db=DB):
    nonce = apple.random()
    db.add(Challenge(id=apple.digest(nonce), expires=now() + timedelta(minutes=5)))
    return Value(value=nonce)


@app.post("/v1/auth/apple", response_model=Credentials, operation_id="login")
def login(body: Login, db=DB):
    return apple.login(db, body.token, body.code, body.nonce)


@app.post("/v1/auth/refresh", response_model=Credentials, operation_id="rotate")
def rotate(body: Value, db=DB):
    c = apple.identify(db, body.value, "refresh")
    db.execute(delete(Credential).filter_by(family=c.family))
    return apple.issue(db, db.get(Account, c.account))


@app.post("/v1/auth/revoke", response_model=Ok, operation_id="logout")
def logout(a=AUTH, db=DB):
    db.execute(delete(Credential).filter_by(account=a.id))
    db.execute(delete(Device).filter_by(account=a.id))
    return Ok()


@app.delete("/v1/account", response_model=Removal, operation_id="removeAccount")
def remove(a=AUTH, db=DB):
    return apple.remove(db, a)


@app.post("/v1/devices", response_model=Registered, operation_id="register")
def register(body: Registration, a=AUTH, db=DB):
    if body.environment != apple.PUSH_ENV:
        fail("environment")
    device = db.scalar(select(Device).filter_by(account=a.id, id=body.id))
    if not device:
        device = Device(account=a.id)
    if body.token:
        prev = db.scalar(select(Device).filter_by(token=body.token))
        if prev and prev != device:
            prev.token = None
            prev.enabled = False
            db.flush()
    db.add(device)
    scope = apple.random()
    device.token = body.token or None
    device.scope = apple.digest(scope)
    device.environment = body.environment
    device.enabled = body.enabled
    device.touched = now()
    db.flush()
    return Registered(id=device.id, scope=scope)


def iso(v):
    return v.isoformat(timespec="seconds") if v else ""


def view(db, o):
    e = o.evidence or {}
    return Result(
        id=o.id,
        day=o.day,
        due=iso(o.due),
        status=o.status,
        finished=iso(o.finished),
        reason=e.get("reason", ""),
        source=e.get("source", ""),
        observed=e.get("observed", ""),
        age=e.get("age") or 0,
        billing=o.billing,
        push=",".join(db.scalars(select(Outbox.status).filter_by(occurrence=o.id))),
        alarm=o.alarm,
    )


def board(db, w):
    db.flush()
    q = select(Occurrence).filter_by(watch=w.id)
    return Board(
        id=w.id,
        status=w.status,
        rule=jobs.load_rule(w),
        upcoming=[
            view(db, o)
            for o in db.scalars(q.filter_by(status="pending").order_by(Occurrence.due).limit(5))
        ],
        history=[
            view(db, o)
            for o in db.scalars(
                q.where(Occurrence.status.notin_(["paused", "pending"]))
                .order_by(Occurrence.due.desc())
                .limit(10)
            )
        ],
    )


def owned(db, a, key):
    w = db.scalar(select(Watch).filter_by(id=key, account=a.id))
    if not w:
        fail("missing", 404)
    return w


@app.get("/v1/watches", response_model=list[Board], operation_id="watches")
def watches(db=DB, a=AUTH):
    return [
        board(db, w)
        for w in db.scalars(select(Watch).filter_by(account=a.id).order_by(Watch.created.desc()))
    ]


@app.post("/v1/watches", response_model=Board, operation_id="createWatch")
def create(body: Rule, a=AUTH, db=DB):
    return board(db, jobs.activate(db, a, body, now()))


@app.put("/v1/watches/{key}", response_model=Board, operation_id="editWatch")
def edit(key: str, body: Rule, a=AUTH, db=DB):
    return board(db, jobs.activate(db, a, body, now(), owned(db, a, key)))


@app.post("/v1/watches/{key}", response_model=Board, operation_id="changeWatch")
def change(key: str, body: Action, a=AUTH, db=DB):
    w = owned(db, a, key)
    if body.action == "pause":
        jobs.suspend(db, a, w, "paused")
    elif body.action == "resume":
        jobs.activate(db, a, jobs.load_rule(w), now(), w)
    else:
        fail("invalid")
    return board(db, w)


@app.delete("/v1/watches/{key}", response_model=Ok, operation_id="deleteWatch")
def discard(key: str, a=AUTH, db=DB):
    w = owned(db, a, key)
    jobs.suspend(db, a, w, "paused")
    db.delete(w)
    return Ok()


@app.get("/v1/occurrences/{key}", response_model=Result, operation_id="result")
def result(key: str, a=AUTH, db=DB):
    o = db.scalar(select(Occurrence).filter_by(id=key, account=a.id))
    if not o:
        fail("missing", 404)
    return view(db, o)


def due_query(device):
    t = now()
    return (
        select(Occurrence, Watch)
        .join(Watch, Watch.id == Occurrence.watch)
        .where(
            Occurrence.account == device.account,
            Occurrence.wake > t,
            Occurrence.due <= t,
            Occurrence.revision == Watch.revision,
            Watch.status != "paused",
            Occurrence.status.in_(["pending", "cancelled"]),
        )
    )


@app.get("/v1/alarms", response_model=list[Alarm], operation_id="alarms")
def alarms(device=PHONE, db=DB):
    return [
        Alarm(
            id=o.id, watch=w.id, wake=iso(o.wake), tone=w.rule["tone"], due=iso(o.due), status=o.status
        )
        for o, w in db.execute(due_query(device))
        if w.rule["device"] == device.id
    ]


@app.post("/v1/alarms/{key}", response_model=Ok, operation_id="ack")
def ack(key: str, body: Value, device=PHONE, db=DB):
    for o, w in db.execute(due_query(device).where(Occurrence.id == key)):
        if (
            w.rule["device"] == device.id
            and o.status == "cancelled"
            and body.value in ("scheduled", "failed")
        ):
            o.alarm = body.value
            return Ok()
    fail("missing", 404)


@app.get("/v1/subscription", response_model=Plan, operation_id="plan")
def plan(a=AUTH):
    return Plan(
        account=a.id,
        used=bool(a.used),
        reserved=a.reserved,
        paid=apple.paid(a, now()),
        state=a.state,
        expires=iso(a.expires),
    )


@app.post("/v1/subscription", response_model=Plan, operation_id="purchase")
def purchase(body: Value, a=AUTH):
    try:
        apple.purchase(a, body.value)
    except HTTPException:
        raise
    except Exception:
        fail("store_unavailable", 503)
    return plan(a)


@app.post("/v1/apple/notifications", response_model=Ok, operation_id="notification")
def notification(body: Notice, db=DB):
    try:
        apple.hook(db, body.signedPayload)
    except HTTPException:
        raise
    except Exception:
        fail("invalid_event", 400)
    return Ok()
