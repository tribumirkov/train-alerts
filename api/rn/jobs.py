import logging
import random
import signal
import time
from datetime import date, timedelta
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import delete, or_, select, update
from sqlalchemy.dialects.postgresql import insert

from . import apple
from .core import Evidence, Rule, dates, fail, now, times, uid
from .db import (
    Account,
    Challenge,
    Credential,
    Device,
    Entry,
    Ledger,
    Occurrence,
    Outbox,
    Session,
    Watch,
)
from .rail import provider


def touch(db, key, at):
    db.execute(
        insert(Entry)
        .values(id=key, at=at)
        .on_conflict_do_update(index_elements=["id"], set_={"at": at, "count": Entry.count + 1})
    )


def suspend(db, a, w, status):
    w.status = status
    if a.reserved == w.id:
        a.reserved = ""
    db.execute(
        update(Occurrence)
        .where(Occurrence.watch == w.id, Occurrence.status == "pending")
        .values(status="paused", finished=now())
    )
    db.execute(
        update(Outbox)
        .where(
            Outbox.occurrence.in_(select(Occurrence.id).filter_by(watch=w.id)),
            Outbox.status == "pending",
        )
        .values(status="paused")
    )


def load_rule(w):
    return Rule.model_validate({k: v for k, v in w.rule.items() if k in Rule.model_fields})


def populate(db, w, t, initial=False):
    r = load_rule(w)
    today = t.astimezone(ZoneInfo(r.journey.zone)).date()
    first = True
    for d in dates(r, today):
        try:
            check, dep, wake = times(r, d)
        except HTTPException as e:
            if e.detail != "clock_change" or (initial and first):
                raise
            # Mark for attention when an upcoming check falls in a clock change.
            db.execute(
                insert(Occurrence)
                .values(
                    account=w.account,
                    watch=w.id,
                    revision=w.revision,
                    day=d.isoformat(),
                    due=t,
                    available=t,
                    departure=t,
                    deadline=t,
                    finished=t,
                    status="unknown",
                    evidence=Evidence(source="clock", reason="clock_change").model_dump(),
                )
                .on_conflict_do_nothing()
            )
            continue
        if check <= t:
            if not r.weekdays and initial:
                fail("invalid_time")
            if not initial:
                db.execute(
                    insert(Occurrence)
                    .values(
                        account=w.account,
                        watch=w.id,
                        revision=w.revision,
                        day=d.isoformat(),
                        due=check,
                        available=check,
                        departure=dep,
                        deadline=dep,
                        finished=t,
                        status="missed",
                    )
                    .on_conflict_do_nothing()
                )
            continue
        first = False
        db.execute(
            insert(Occurrence)
            .values(
                account=w.account,
                watch=w.id,
                revision=w.revision,
                day=d.isoformat(),
                due=check,
                available=check,
                departure=dep,
                wake=wake,
                deadline=min(dep, check + timedelta(seconds=120)),
            )
            .on_conflict_do_nothing()
        )
    if initial and first:
        fail("invalid_time")
    w.materialized = t


def activate(db, a, r, t, w=None):
    j = r.journey
    try:
        d = date.fromisoformat(j.day)
    except ValueError:
        fail("invalid_time")
    matched, _ = provider(j.source).resolve(j, d)
    if not matched or matched.signature != j.signature:
        fail("changed")
    if not matched.max_lead:
        fail("unsupported")
    r.journey = matched
    if r.wake and not db.scalar(select(Device.id).filter_by(account=a.id, id=r.device)):
        fail("alarm_setup")
    if not w:
        w = Watch(account=a.id, rule=r.model_dump())
        db.add(w)
        db.flush()
    else:
        suspend(db, a, w, "paused")
        w.revision += 1
        w.rule = r.model_dump()
    if not apple.paid(a, t):
        if a.used:
            fail("plus_required", 402)
        if a.reserved and a.reserved != w.id:
            fail("reserved", 409)
        a.reserved = w.id
    if apple.paid(a, t):
        w.rule = {**w.rule, "subscription_required": True}
    w.status = "active"
    populate(db, w, t, True)
    return w


def claim(kind, t):
    with Session.begin() as db:
        j = db.scalar(
            select(kind)
            .filter_by(status="pending")
            .where(kind.available <= t)
            .order_by(kind.available)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if not j:
            return None
        j.lease = uid()
        j.attempt += 1
        j.available = t + timedelta(seconds=25)
        return j.id, j.lease, j.account


def retry(j, t):
    wait = timedelta(seconds=random.uniform(1, 2 ** min(5, j.attempt)))
    if j.attempt >= 5 or t + wait >= j.deadline:
        return False
    j.available = t + wait
    j.lease = ""
    return True


def read(rule, day, t):
    p = provider(rule.journey.source)
    fresh, reason = p.resolve(rule.journey, date.fromisoformat(day))
    if not fresh:
        return Evidence(
            source=rule.journey.source,
            reason=reason,
            status="not_scheduled" if reason == "not_scheduled" else "unknown",
        )
    if fresh.max_lead * 60 < (times(rule, date.fromisoformat(day))[1] - t).total_seconds():
        return Evidence(source=fresh.source, reason="unsupported")
    return p.evidence(fresh, t)


def run(kind, handle, clock=now):
    # Network reads outside the settlement transaction. Check revision and lease again under account lock.
    key, lease, account = handle
    evidence = None
    if kind == Occurrence:
        with Session() as db:
            job = db.get(Occurrence, key)
            if not job:
                return
            w = db.get(Watch, job.watch)
            if not w:
                return
            rule = load_rule(w)
            if clock() < job.deadline:
                try:
                    evidence = read(rule, job.day, clock())
                except Exception:
                    evidence = Evidence(source=rule.journey.source, reason="outage")
    with Session.begin() as db:
        a = db.get(Account, account, with_for_update=True)
        j = db.get(kind, key, with_for_update=True)
        if not a or not j or j.status != "pending" or j.lease != lease:
            return
        t = clock()
        if kind == Outbox:
            occ = db.get(Occurrence, j.occurrence)
            device = db.get(Device, j.device, with_for_update=True)
            watch = db.get(Watch, occ.watch) if occ else None
            if (
                not device
                or not occ
                or not watch
                or watch.status == "paused"
                or watch.revision != occ.revision
                or t >= j.deadline
            ):
                j.status = "expired"
                return
            try:
                result = apple.send(device, occ)
            except Exception:
                result = "retry"
            if result == "retry" and retry(j, t):
                return
            j.status = "failed" if result == "retry" else result
            touch(db, "push:" + j.status, t)
            return
        w = db.get(Watch, j.watch)
        if not w or w.revision != j.revision or w.status != "active":
            j.status = "paused"
            return
        if not evidence or t >= j.deadline:
            evidence = Evidence(source="worker", reason="deadline", status="missed")
        if evidence.reason in {
            "outage",
            "static_unavailable",
            "stale",
            "missing",
            "missing_stop",
        } and retry(j, t):
            return
        plus = apple.paid(a, t)
        if not plus and (
            a.used or w.rule.get("subscription_required") or (a.reserved and a.reserved != w.id)
        ):
            suspend(db, a, w, "plus_required")
            return
        if a.reserved == w.id:
            a.reserved = ""
        j.status = evidence.status
        j.evidence = evidence.model_dump()
        j.finished = t
        touch(db, "result:" + j.status, t)
        if j.status in ("clear", "cancelled"):
            j.billing = "plus" if plus else "free"
            db.add(Ledger(account=a.id, occurrence=j.id, decision=j.billing))
            if not plus:
                a.used = j.id
            if j.status == "cancelled":
                for device in db.scalars(
                    select(Device)
                    .filter_by(account=a.id, enabled=True)
                    .where(Device.token.is_not(None))
                ):
                    db.add(
                        Outbox(
                            account=a.id,
                            device=device.id,
                            occurrence=j.id,
                            available=t,
                            deadline=j.departure,
                        )
                    )
        if evidence.reason in ("changed", "unsupported"):
            suspend(db, a, w, "attention")
        elif not w.rule["weekdays"]:
            w.status = "complete"
        elif not plus and a.used:
            w.status = "plus_required"
            db.execute(
                update(Occurrence)
                .where(Occurrence.watch == w.id, Occurrence.status == "pending", Occurrence.id != j.id)
                .values(status="paused")
            )
        elif not plus:
            # Release failed reservation. Acquire atomically again at the next execution if still available.
            a.reserved = ""


def maintain(t):
    with Session.begin() as db:
        touch(db, "worker", t)
        for k in (Credential, Challenge):
            db.execute(delete(k).where(k.expires < t))
        db.execute(delete(Entry).where(Entry.at < t - timedelta(days=35)))
        db.execute(delete(Entry).where(Entry.id.like("rate:%"), Entry.at < t - timedelta(minutes=2)))
        db.execute(delete(Device).where(Device.touched < t - timedelta(days=90)))
        db.execute(delete(Occurrence).where(Occurrence.departure < t - timedelta(days=30)))
        ids = list(
            db.scalars(
                select(Watch.id)
                .filter_by(status="active")
                .where(or_(Watch.materialized.is_(None), Watch.materialized < t - timedelta(hours=6)))
                .limit(100)
            )
        )
    for key in ids:
        with Session.begin() as db:
            watch = db.get(Watch, key, with_for_update=True)
            if watch and watch.status == "active":
                populate(db, watch, t)
    with Session.begin() as db:
        a = db.scalar(
            select(Account)
            .where(
                Account.original.is_not(None),
                or_(Account.reconciled.is_(None), Account.reconciled < t - timedelta(hours=1)),
            )
            .order_by(Account.reconciled.asc().nulls_first())
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if a:
            try:
                apple.reconcile(a)
            except Exception:
                touch(db, "store_failure", t)


def main():
    stopping = False

    def stop(*args):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    last = 0.0
    while not stopping:
        try:
            if time.monotonic() - last >= 15 or last == 0:
                maintain(now())
                last = time.monotonic()
            busy = False
            for kind in (Outbox, Occurrence):
                handle = claim(kind, now())
                if handle:
                    run(kind, handle)
                    busy = True
            if not busy:
                time.sleep(0.5)
        except Exception as e:
            logging.error("cycle failed %s", type(e).__name__)
            time.sleep(2)


if __name__ == "__main__":
    main()
