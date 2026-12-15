import argparse
import sqlite3
from contextlib import closing
from datetime import date

from .core import now, secret
from .rail import assess, provider, snapshot
from .static import FR, ROOT, build, fetch


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("market", choices=["DE", "FR", "CH", "IT"])
    parser.add_argument("--date", type=date.fromisoformat, default=now().date())
    parser.add_argument("--station")
    parser.add_argument("--destination", default="")
    parser.add_argument("--time", default="12:00")
    parser.add_argument("--import-zip")
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--live", action="store_true")
    a = parser.parse_args()
    m = a.market
    if m == "DE" and not secret("DB_KEY"):
        print("DB OpenBoards credentials needed")
        return
    if a.download:
        url = (
            "https://gtfs.api.opendatahub.com/v1/dataset/sta-time-tables/raw"
            if m == "IT"
            else FR
            if m == "FR"
            else secret("CH_STATIC_URL")
            if m == "CH"
            else ""
        )
        ROOT.mkdir(parents=True, exist_ok=True)
        a.import_zip = ROOT / (m + ".zip")
        fetch(url, a.import_zip)
    if a.import_zip and m in ("FR", "CH", "IT"):
        build(m, a.import_zip)
    p = provider(m)
    feed = None
    if a.live and m in ("FR", "CH", "IT"):
        if m == "CH" and not secret("CH_TOKEN"):
            print("CH_TOKEN needed")
        else:
            feed = snapshot(m, now())
            print(
                "Trip Updates",
                len(feed.entity),
                "age seconds",
                int(now().timestamp()) - feed.header.timestamp,
            )
    index = ROOT / (m + ".db")
    if feed and index.exists():
        with closing(sqlite3.connect(f"file:{index}?mode=ro", uri=True)) as db:
            hits = sum(
                bool(
                    db.execute(
                        "select 1 from trips where id=?", (e.trip_update.trip.trip_id,)
                    ).fetchone()
                )
                for e in feed.entity
                if e.HasField("trip_update")
            )
            print("Trip IDs in rail index", hits, "(identity diagnostic only)")
    if not a.station:
        return
    if not a.station.startswith(m + ":"):
        for s in p.search(a.station):
            print(s.model_dump_json())
        return
    rows = p.departures(a.station, a.destination, a.date, a.time)
    print("Matching departures", len(rows))
    for j in rows:
        print(j.model_dump_json())
        if feed:
            print("raw observation only", assess(j, feed, now()).model_dump_json())


if __name__ == "__main__":
    main()
