"""End-to-end check with a fresh database. No authentication bypass in the API."""

import os
import subprocess
import sys
import time
from datetime import timedelta
from zoneinfo import ZoneInfo

import httpx

from rn.apple import issue
from rn.core import now, uid
from rn.db import Account, Session


def main():
    if os.getenv("ALLOW_TEST_DATABASE") != "yes" or os.getenv("PROFILE") != "development":
        sys.exit("Use ops/test")
    api = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "rn.api:app",
            "--host",
            "127.0.0.1",
            "--port",
            "18792",
            "--no-access-log",
        ]
    )
    worker = subprocess.Popen([sys.executable, "-m", "rn.jobs"])
    try:
        with Session.begin() as s:
            a = Account(subject="spec-" + uid())
            s.add(a)
            s.flush()
            key = issue(s, a)["access"]
        with httpx.Client(
            base_url="http://127.0.0.1:18792", headers={"Authorization": "Bearer " + key}
        ) as c:
            for _ in range(50):
                try:
                    if c.get("/ready").is_success:
                        break
                except httpx.TransportError:
                    pass
                time.sleep(0.2)
            else:
                raise RuntimeError("Not ready")
            phone = (
                c.post("/v1/devices", json={"enabled": False, "environment": "Sandbox"})
                .raise_for_status()
                .json()
            )
            at = now().astimezone(ZoneInfo("Europe/Paris")).replace(
                second=0, microsecond=0
            ) + timedelta(minutes=1)
            dep = at + timedelta(minutes=15)
            journey = (
                c.get(
                    "/v1/departures",
                    params={
                        "day": dep.date().isoformat(),
                        "origin": "LAB:A",
                        "destination": "LAB:B",
                        "clock": dep.strftime("%H:%M"),
                    },
                )
                .raise_for_status()
                .json()[0]
            )
            rule = {
                "journey": journey,
                "check": at.strftime("%H:%M"),
                "previous": at.date() != dep.date(),
                "device": phone["id"],
                "wake": (at + timedelta(minutes=5)).strftime("%H:%M"),
            }
            watch = c.post("/v1/watches", json=rule).raise_for_status().json()
            auth = {"Authorization": "Bearer " + phone["scope"]}
            assert not c.get("/v1/alarms", headers=auth).raise_for_status().json()
            time.sleep(max(0, (at - now()).total_seconds()))
            for _ in range(20):
                alarms = c.get("/v1/alarms", headers=auth).raise_for_status().json()
                if alarms and alarms[0]["status"] == "cancelled":
                    break
                time.sleep(0.5)
            else:
                raise RuntimeError("No alarm decision")
            key = alarms[0]["id"]
            assert key == watch["upcoming"][0]["id"]
            c.post("/v1/alarms/" + key, headers=auth, json={"value": "scheduled"}).raise_for_status()
            assert c.get("/v1/occurrences/" + key).json()["billing"] == "free"
            assert c.get("/v1/subscription").json()["used"]
            c.delete("/v1/watches/" + watch["id"]).raise_for_status()
            assert c.get("/v1/alarms", headers=auth).json() == []
            c.delete("/v1/account").raise_for_status()
            print("Isolated HTTP + separate worker + simulated cancellation and device ack passed")
    finally:
        for proc in (api, worker):
            proc.terminate()
        for proc in (api, worker):
            proc.wait(timeout=15)


if __name__ == "__main__":
    main()
