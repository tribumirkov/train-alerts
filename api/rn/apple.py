import hashlib
import hmac
import os
import secrets
import time
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path

import httpx
import jwt
from appstoreserverlibrary.api_client import AppStoreServerAPIClient
from appstoreserverlibrary.models.Environment import Environment
from appstoreserverlibrary.signed_data_verifier import SignedDataVerifier
from cryptography.fernet import Fernet
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from .core import fail, now, secret, uid
from .db import Account, Challenge, Credential, Entry

BUNDLE = os.getenv("BUNDLE", "com.railnudge.ios")
ENV = os.getenv("APPLE_ENV", "Sandbox")
PUSH_ENV = os.getenv("PUSH_ENV") or ENV
if ENV not in ("Sandbox", "Production") or PUSH_ENV not in ("Sandbox", "Production"):
    raise ValueError("Invalid Apple environment")
PRODUCT = os.getenv("PRODUCT", "com.railnudge.plus.monthly")
ISS = "https://appleid.apple.com"
keys = jwt.PyJWKClient(ISS + "/auth/keys", timeout=6)


def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()


def random():
    return secrets.token_urlsafe(40)


def issue(db, a):
    family = uid()
    out = {"account": a.id}
    for kind, ttl in [("access", 900), ("refresh", 2592000)]:
        token = random()
        db.add(
            Credential(
                id=digest(token),
                account=a.id,
                kind=kind,
                family=family,
                expires=now() + timedelta(seconds=ttl),
            )
        )
        out[kind] = token
    return out


def identify(db, token, kind="access"):
    c = db.get(Credential, digest(token), with_for_update=kind == "refresh")
    if not c or c.kind != kind or c.expires <= now():
        fail("sign_in", 401)
    return c


def client_secret():
    t = int(time.time())
    return jwt.encode(
        dict(iss=secret("TEAM"), sub=BUNDLE, aud=ISS, iat=t, exp=t + 300),
        secret("SIGNIN_KEY"),
        algorithm="ES256",
        headers={"kid": secret("SIGNIN_ID")},
    )


def auth_call(action, **fields):
    response = httpx.post(
        ISS + "/auth/" + action,
        data={"client_id": BUNDLE, "client_secret": client_secret(), **fields},
        timeout=6,
    )
    response.raise_for_status()
    return response


def decode(token):
    return jwt.decode(
        token,
        keys.get_signing_key_from_jwt(token).key,
        algorithms=["RS256"],
        audience=BUNDLE,
        issuer=ISS,
        options={"require": ["exp", "iat", "sub"]},
    )


def login(db, token, code, nonce):
    c = db.get(Challenge, digest(nonce), with_for_update=True)
    if not c or c.expires < now():
        fail("sign_in", 401)
    db.delete(c)
    try:
        info = decode(token)
        if not hmac.compare_digest(info.get("nonce", ""), digest(nonce)):
            fail("sign_in", 401)
        reply = auth_call("token", grant_type="authorization_code", code=code).json()
        if decode(reply["id_token"])["sub"] != info["sub"]:
            fail("sign_in", 401)
        enc = Fernet(secret("VAULT_KEY").encode()).encrypt(reply["refresh_token"].encode()).decode()
    except Exception:
        fail("sign_in", 401)
    sub = digest(info["sub"])
    db.execute(
        insert(Account)
        .values(subject=sub, apple=enc)
        .on_conflict_do_update(index_elements=["subject"], set_={"apple": enc})
    )
    return issue(db, db.scalar(select(Account).filter_by(subject=sub)))


def remove(db, a):
    revoked = False
    if a.apple:
        try:
            token = Fernet(secret("VAULT_KEY").encode()).decrypt(a.apple.encode()).decode()
            auth_call("revoke", token=token, token_type_hint="refresh_token")
            revoked = True
        except Exception:
            pass
    db.delete(a)
    return {"revoked": revoked}


@lru_cache
def verifier():
    roots = [p.read_bytes() for p in Path(secret("ROOTS", "secrets/roots")).glob("*.cer")]
    if not roots:
        fail("store_unavailable", 503)
    return SignedDataVerifier(
        roots, True, Environment(ENV), BUNDLE, int(secret("APPLE_ID", "0")) or None
    )


def validate(tx, a):
    if (
        tx.bundleId != BUNDLE
        or tx.environment != Environment(ENV)
        or tx.productId != PRODUCT
        or str(tx.appAccountToken).lower() != a.id
        or tx.rawInAppOwnershipType != "PURCHASED"
        or not tx.originalTransactionId
        or (a.original and a.original != tx.originalTransactionId)
    ):
        fail("ownership", 403)


def apply(a, tx, status, renewal=None, stamp=0):
    validate(tx, a)
    signed = max(stamp, tx.signedDate or 0, getattr(renewal, "signedDate", 0) or 0)
    if signed < a.signed:
        return
    state = {1: "active", 2: "expired", 3: "retry", 4: "grace", 5: "revoked"}.get(status, "unknown")
    if tx.revocationDate or tx.isUpgraded:
        state = "revoked"
    if signed == a.signed and a.state == "revoked":
        return
    until = (
        tx.expiresDate
        if state == "active"
        else getattr(renewal, "gracePeriodExpiresDate", None)
        if state == "grace"
        else None
    )
    a.original = tx.originalTransactionId
    a.state = state
    a.signed = signed
    a.expires = datetime.fromtimestamp(until / 1000, UTC) if until else None
    a.reconciled = now()


def reconcile(a, original=None):
    client = AppStoreServerAPIClient(
        secret("STORE_KEY").encode(),
        secret("STORE_ID"),
        secret("STORE_ISSUER"),
        BUNDLE,
        Environment(ENV),
    )
    rows = client.get_all_subscription_statuses(original or a.original)
    found = []
    v = verifier()
    for group in rows.data or []:
        for record in group.lastTransactions or []:
            if record.originalTransactionId != (original or a.original):
                continue
            tx = v.verify_and_decode_signed_transaction(record.signedTransactionInfo)
            renew = (
                v.verify_and_decode_renewal_info(record.signedRenewalInfo)
                if record.signedRenewalInfo
                else None
            )
            if renew and renew.originalTransactionId != tx.originalTransactionId:
                fail("ownership", 403)
            if record.status is None:
                fail("store_unavailable", 503)
            found.append((tx, record.status.value, renew))
    if not found:
        fail("store_unavailable", 503)
    apply(a, *max(found, key=lambda r: r[0].signedDate))


def purchase(a, jws):
    tx = verifier().verify_and_decode_signed_transaction(jws)
    validate(tx, a)
    reconcile(a, tx.originalTransactionId)


def hook(db, payload):
    v = verifier()
    event = v.verify_and_decode_notification(payload)
    if not event.notificationUUID:
        fail("invalid_event")
    if not db.scalar(
        insert(Entry)
        .values(id="apple:" + event.notificationUUID)
        .on_conflict_do_nothing()
        .returning(Entry.id)
    ):
        return
    data = event.data
    if not data or not data.signedTransactionInfo:
        return
    tx = v.verify_and_decode_signed_transaction(data.signedTransactionInfo)
    a = db.get(Account, str(tx.appAccountToken).lower(), with_for_update=True)
    if not a:
        return
    validate(tx, a)
    if event.signedDate < a.signed:
        return
    renewal = (
        v.verify_and_decode_renewal_info(data.signedRenewalInfo) if data.signedRenewalInfo else None
    )
    if renewal and renewal.originalTransactionId != tx.originalTransactionId:
        fail("ownership", 403)
    if data.status:
        apply(a, tx, data.status.value, renewal, event.signedDate)
    else:
        reconcile(a, tx.originalTransactionId)


def paid(a, t):
    return bool(
        a.state in ("active", "grace")
        and a.expires
        and a.expires > t
        and a.reconciled
        and a.reconciled > t - timedelta(hours=6)
    )


@lru_cache(maxsize=2)
def provider_token(bucket):
    return jwt.encode(
        {"iss": secret("TEAM"), "iat": int(time.time())},
        secret("APNS_KEY"),
        algorithm="ES256",
        headers={"kid": secret("APNS_ID")},
    )


def send(device, occ):
    if not device.enabled or not device.token or device.environment != PUSH_ENV:
        return "disabled"
    domain = "api.sandbox.push.apple.com" if PUSH_ENV == "Sandbox" else "api.push.apple.com"
    headers = {
        "authorization": "bearer " + provider_token(int(time.time()) // 2400),
        "apns-topic": BUNDLE,
        "apns-push-type": "alert",
        "apns-priority": "10",
        "apns-expiration": str(int(occ.departure.timestamp())),
        "apns-collapse-id": occ.id,
        "apns-id": occ.id,
    }
    with httpx.Client(http2=True, timeout=5) as client:
        response = client.post(
            "https://" + domain + "/3/device/" + device.token,
            headers=headers,
            json={
                "aps": {
                    "alert": {
                        "title-loc-key": "Peachline",
                        "loc-key": "Your train is cancelled. Open Peachline for details.",
                    },
                    "sound": "default",
                }
            },
        )
    if response.status_code == 200:
        return "accepted"
    reason = response.json().get("reason", "")
    if response.status_code == 410 or reason in ("BadDeviceToken", "DeviceTokenNotForTopic"):
        device.token = None
        device.enabled = False
        return "invalid"
    return "retry" if response.status_code >= 500 or response.status_code in (403, 429) else "rejected"
