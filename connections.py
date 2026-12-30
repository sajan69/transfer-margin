"""Compare one interchange across two service dates."""

import argparse
import csv
import json
import sqlite3
import zipfile
import zlib
from contextlib import closing
from datetime import date
from pathlib import Path

from margin import compare, seconds
from services import active, load
from timetable import arrivals, departures
from transfers import rule


def analyse(db, dates, inbound, outbound, walk, after):
    origin, route, src = inbound
    dst, next_route, end = outbound
    threshold = seconds(after)
    if walk < 0 or len(set(dates)) != 2:
        raise ValueError("use two distinct dates and non-negative walking seconds")
    for stop in (origin, src, dst, end):
        if not db.execute("SELECT 1 FROM stops WHERE id=?", (stop,)).fetchone():
            raise ValueError("unknown stop ID")
    for rid in (route, next_route):
        if not db.execute("SELECT 1 FROM routes WHERE id=?", (rid,)).fetchone():
            raise ValueError("unknown route ID")
    kind, minimum = rule(db, src, dst)
    days = {}
    for day in dates:
        running = active(db, day)
        incoming = arrivals(db, running, src, route, origin=origin)
        first = next((a for a in incoming if seconds(a["time"]) >= threshold), None)
        result = {"arrival": first, "comparison": None}
        if first and kind != "prohibited":
            outgoing = departures(db, running, dst, next_route, destination=end)
            times = [d["time"] for d in outgoing if d["trip"] != first["trip"]]
            result["comparison"] = compare(first["time"], times, walk, minimum or 0)
        days[day.isoformat()] = result
    return dict(
        sha256=db.execute("SELECT sha256 FROM snapshot").fetchone()[0],
        inbound=inbound,
        outbound=outbound,
        walk_seconds=walk,
        arrival_from=after,
        rule=kind,
        minimum_seconds=minimum,
        days=days,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("dates", nargs=2, type=date.fromisoformat)
    parser.add_argument(
        "--inbound", nargs=3, required=True, metavar=("ORIGIN", "ROUTE", "ALIGHT")
    )
    parser.add_argument(
        "--outbound", nargs=3, required=True, metavar=("BOARD", "ROUTE", "END")
    )
    parser.add_argument("--walk", type=int, required=True)
    parser.add_argument("--arrival-from", required=True)
    args = parser.parse_args()
    try:
        with closing(sqlite3.connect(":memory:")) as db:
            load(db, args.archive, include_rules=True)
            print(
                json.dumps(
                    analyse(
                        db,
                        args.dates,
                        args.inbound,
                        args.outbound,
                        args.walk,
                        args.arrival_from,
                    ),
                    indent=2,
                )
            )
    except (
        OSError,
        ValueError,
        sqlite3.Error,
        csv.Error,
        zipfile.BadZipFile,
        zlib.error,
        EOFError,
        NotImplementedError,
    ) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
