from datetime import datetime

from sqlalchemy import JSON, BigInteger, DateTime, ForeignKey, String, UniqueConstraint, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, sessionmaker
from sqlalchemy.orm import mapped_column as col

from .core import now, secret, uid

url = secret("DATABASE_URL", "postgresql+psycopg://postgres@127.0.0.1:55438/railnudge")
engine = create_engine(url, pool_pre_ping=True, hide_parameters=True)
Session = sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    type_annotation_map = {datetime: DateTime(timezone=True), dict: JSON}


class Account(Base):
    __tablename__ = "accounts"
    id: Mapped[str] = col(primary_key=True, default=uid)
    subject: Mapped[str] = col(unique=True)
    apple: Mapped[str] = col(default="")
    used: Mapped[str] = col(default="")
    reserved: Mapped[str] = col(default="")
    original: Mapped[str | None] = col(unique=True)
    expires: Mapped[datetime | None]
    reconciled: Mapped[datetime | None]
    state: Mapped[str] = col(default="none")
    signed: Mapped[int] = col(default=0, type_=BigInteger)


class Owned:
    account: Mapped[str] = col(ForeignKey("accounts.id", ondelete="CASCADE"), index=True)


class Credential(Owned, Base):
    __tablename__ = "credentials"
    id: Mapped[str] = col(primary_key=True)
    kind: Mapped[str]
    family: Mapped[str] = col(index=True)
    expires: Mapped[datetime]


class Challenge(Base):
    __tablename__ = "challenges"
    id: Mapped[str] = col(primary_key=True)
    expires: Mapped[datetime]


class Device(Owned, Base):
    __tablename__ = "devices"
    id: Mapped[str] = col(primary_key=True, default=uid)
    token: Mapped[str | None] = col(unique=True)
    scope: Mapped[str] = col(unique=True)
    environment: Mapped[str]
    touched: Mapped[datetime] = col(default=now)
    enabled: Mapped[bool]


class Watch(Owned, Base):
    __tablename__ = "watches"
    id: Mapped[str] = col(primary_key=True, default=uid)
    rule: Mapped[dict]
    status: Mapped[str] = col(default="active")
    revision: Mapped[int] = col(default=1)
    materialized: Mapped[datetime | None]
    created: Mapped[datetime] = col(default=now)


class Job:
    id: Mapped[str] = col(primary_key=True, default=uid)
    status: Mapped[str] = col(default="pending", index=True)
    attempt: Mapped[int] = col(default=0)
    lease: Mapped[str] = col(default="")
    available: Mapped[datetime] = col(index=True)
    deadline: Mapped[datetime]


class Occurrence(Owned, Job, Base):
    __tablename__ = "occurrences"
    __table_args__ = (UniqueConstraint("watch", "day", "revision"),)
    watch: Mapped[str] = col(ForeignKey("watches.id", ondelete="CASCADE"), index=True)
    revision: Mapped[int]
    day: Mapped[str]
    due: Mapped[datetime] = col(index=True)
    departure: Mapped[datetime]
    wake: Mapped[datetime | None]
    finished: Mapped[datetime | None]
    evidence: Mapped[dict | None]
    billing: Mapped[str] = col(default="none")
    alarm: Mapped[str] = col(default="")


class Ledger(Owned, Base):
    __tablename__ = "ledger"
    occurrence: Mapped[str] = col(primary_key=True)
    decision: Mapped[str]
    recorded: Mapped[datetime] = col(default=now)


class Outbox(Owned, Job, Base):
    __tablename__ = "outbox"
    __table_args__ = (UniqueConstraint("occurrence", "device"),)
    occurrence: Mapped[str] = col(ForeignKey("occurrences.id", ondelete="CASCADE"))
    device: Mapped[str] = col(ForeignKey("devices.id", ondelete="CASCADE"))
    reason: Mapped[str] = col(default="")


class Entry(Base):
    __tablename__ = "events"
    id: Mapped[str] = col(String(180), primary_key=True)
    at: Mapped[datetime] = col(default=now)
    count: Mapped[int] = col(default=1)
