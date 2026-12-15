"""Excluded from production image and gated again at runtime."""

import os

from rn.core import Evidence, Journey, Station
from rn.rail import Timetable, fold


class Simulated(Timetable):
    def search(self, q):
        return [
            Station(id="LAB:" + i, name=n, locality="Simulation", country="LAB", zone="Europe/Paris")
            for i, n in [("A", "Test Central"), ("B", "Test North")]
            if fold(q) in fold(n)
        ]

    def departures(self, origin, dest, d, clock):
        if origin != "LAB:A" or dest not in ("", "LAB:B"):
            return []
        return [
            Journey(
                origin=origin,
                destination=dest,
                title="Test Central → Test North",
                operator="Simulation",
                number="42",
                route="lab",
                direction="Test North",
                day=d.isoformat(),
                time=clock,
                zone="Europe/Paris",
                stops=["Test North"],
                signature="fixture",
                source="LAB",
                trip="fixture",
                service=d.strftime("%Y%m%d"),
                boarding="1|a",
                end="2|b" if dest else "",
                max_lead=1800,
                coverage="supported",
            )
        ]

    def resolve(self, j, d):
        return self.departures(j.origin, j.destination, d, j.time)[0], "ok"

    def evidence(self, j, at):
        return Evidence(
            source="LAB",
            reason="simulation",
            status=os.getenv("SIMULATE", "cancelled"),
            observed=at.isoformat(),
            age=0,
        )
